"""Sotuv — service layer (CLAUDE.md 5, 7, 4.4).

Biznes qoidalari:
  7.1  narx < min_price → rad (yoki can_sell_below_price bo'lsa flag)
  7.2  VanStock yetarliligi
  7.3  qarz limiti (online — rad/override; offline — flag bilan qabul)
  7.4  bloklangan mijoz → faqat naqd
  7.8  transaction.atomic() + select_for_update(), manfiy qoldiq yo'q
  7.9  client_uuid idempotent
  7.10 har SaleItem'da cost_price snapshot
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.clients.models import Client
from apps.core.business_day import business_date
from apps.core.exceptions import BusinessError, InsufficientStock
from apps.core.models import AuditLog, DocumentSequence
from apps.wallet.constants import TransactionType
from apps.wallet.services import reverse_reference, wallet_apply
from apps.warehouse.models import VanStock
from apps.warehouse.services.van import van_apply
from realtime.broadcast import broadcast_admin

from ..constants import PaymentType, SaleStatus
from ..models import Debt, Sale, SaleItem

_CASH_PAYMENTS = {PaymentType.CASH, PaymentType.MIXED}

logger = logging.getLogger("apps.sales")

SALE_PREFIX = "SOT"
_ZERO = Decimal("0")
_CREDIT_TYPES = {PaymentType.DEBT, PaymentType.MIXED}


@dataclass
class SaleLine:
    product: object
    quantity: Decimal
    price: Decimal
    discount_percent: Decimal = _ZERO
    is_bonus: bool = False


@dataclass
class SaleResult:
    sale: Sale
    created: bool = True
    duplicate: bool = False
    flags: list[str] = field(default_factory=list)


_HUNDRED = Decimal("100")


def _validate_amounts(
    lines: list[SaleLine], discount_amount: Decimal, paid_amount: Decimal | None
) -> None:
    """Sotuv qatorlari chegaralari — bulk-sync payload'i (JSON) serializer'dan
    o'tmaydi, shuning uchun servisda tekshiriladi (audit SEC-101/102).

    Manfiy miqdor `van_apply(-qty)` orqali mashinaga tovar qo'shib yuborardi;
    100% dan katta yoki manfiy chegirma manfiy summa va hamyon krediti berardi.
    """
    for line in lines:
        if line.quantity is None or line.quantity <= _ZERO:
            raise BusinessError(
                message=f"«{line.product.name}» miqdori noldan katta bo'lishi kerak.",
                code="INVALID_QUANTITY",
            )
        if line.price is None or line.price < _ZERO:
            raise BusinessError(
                message=f"«{line.product.name}» narxi manfiy bo'lishi mumkin emas.",
                code="INVALID_PRICE",
            )
        if not (_ZERO <= (line.discount_percent or _ZERO) <= _HUNDRED):
            raise BusinessError(
                message="Chegirma 0% dan 100% gacha bo'lishi kerak.",
                code="INVALID_DISCOUNT",
            )
    subtotal = sum((ln.quantity * _net_unit_price(ln) for ln in lines), _ZERO)
    if discount_amount < _ZERO or discount_amount > subtotal:
        raise BusinessError(
            message="Umumiy chegirma sotuv summasidan oshmasligi kerak.",
            code="INVALID_DISCOUNT",
        )
    if paid_amount is not None and paid_amount < _ZERO:
        raise BusinessError(
            message="To'langan summa manfiy bo'lishi mumkin emas.",
            code="INVALID_AMOUNT",
        )


def _net_unit_price(line: SaleLine) -> Decimal:
    return line.price * (1 - (line.discount_percent or _ZERO) / _HUNDRED)


def _next_number(date) -> str:
    return DocumentSequence.next_number(SALE_PREFIX, year=date.year)


def _off_route(distributor, client) -> bool:
    """Xodim shu mijozga sotish/undirish huquqiga ega emasmi?"""
    from apps.clients.models import is_client_off_route

    return is_client_off_route(distributor, client, require_owner_if_unassigned=False)


def ensure_client_in_scope(user, client) -> None:
    """Xodim faqat o'z filiali mijozi bilan ishlaydi (audit SEC-108/109).

    Filial xodimi (rahbar, buxgalter) — `branch_scope`; tarqatuvchi — o'z
    filiali (markaz tarqatuvchisi — markaz mijozlari). Superuser cheklanmaydi.
    """
    from apps.core.branch import NO_BRANCH, branch_scope, staff_branch
    from apps.users.constants import Role

    if getattr(user, "is_superuser", False):
        return
    if getattr(user, "role", None) == Role.DISTRIBUTOR:
        branch = staff_branch(user)
        allowed = client.branch_id == (branch.pk if branch else None)
    else:
        scope = branch_scope(user)
        allowed = scope is None or (scope is not NO_BRANCH and client.branch_id == scope)
    if not allowed:
        raise BusinessError(
            message=f"«{client.name}» boshqa filial mijozi.",
            code="BRANCH_MISMATCH",
            details={"client_id": str(client.id)},
        )


@transaction.atomic
def create_sale(
    *,
    distributor,
    client,
    payment_type: str,
    lines: list[SaleLine],
    date=None,
    paid_amount: Decimal | None = None,
    due_date=None,
    discount_amount: Decimal = _ZERO,
    latitude=None,
    longitude=None,
    note: str = "",
    client_uuid: str | None = None,
    device_time=None,
    strict: bool = True,
    debt_override: bool = False,
    order=None,
) -> SaleResult:
    date = date or business_date()

    # 7.9 — idempotentlik
    if client_uuid:
        existing = Sale.objects.filter(client_uuid=client_uuid).first()
        if existing:
            return SaleResult(sale=existing, created=False, duplicate=True)

    if not lines:
        raise BusinessError(message="Sotuvda kamida bitta qator bo'lishi kerak.",
                            code="EMPTY_SALE")
    discount_amount = discount_amount or _ZERO
    _validate_amounts(lines, discount_amount, paid_amount)

    if hasattr(distributor, "has_app_permission") and not distributor.has_app_permission("can_make_sales"):
        raise BusinessError(
            message="Sizda sotuv / tarqatish huquqi yo'q.",
            code="SALES_FORBIDDEN",
            status_code=403,
        )

    if payment_type in (PaymentType.DEBT, PaymentType.MIXED) and hasattr(distributor, "has_app_permission"):
        if not distributor.has_app_permission("can_sell_on_debt"):
            raise BusinessError(
                message="Sizda qarzga (nasiyaga) tovar sotish huquqi yo'q. Faqat naqd yoki karta bilan sotish mumkin.",
                code="DEBT_SALE_FORBIDDEN",
                status_code=403,
            )

    ensure_client_in_scope(distributor, client)
    flags: list[str] = []
    # 7.7 — yopilgan kunga yozilmaydi (offline — bugunga ko'chiriladi, BE-101)
    from apps.dayclose.services.lock import resolve_operation_date

    date, late = resolve_operation_date(
        distributor, date, offline=not strict, kind="Sale"
    )
    if late:
        flags.append("DAY_CLOSED")
    profile = getattr(distributor, "distributor_profile", None)
    can_below = bool(profile and profile.can_sell_below_price)

    # Marshrut egaligini tekshirish — tarqatuvchi faqat o'z marshrutidagi
    # mijozga sotadi (marshrutsiz mijoz — ruxsat, aniqlab bo'lmaydi).
    if _off_route(distributor, client):
        if strict:
            raise BusinessError(
                message=f"«{client.name}» sizning marshrutingizda emas.",
                code="CLIENT_NOT_ON_ROUTE",
                details={"client_id": str(client.id)},
            )
        flags.append("CLIENT_NOT_ON_ROUTE")

    # 7.4 — bloklangan mijoz faqat naqd
    if client.is_blocked and payment_type != PaymentType.CASH:
        if strict:
            raise BusinessError(
                message=f"«{client.name}» bloklangan — faqat naqd sotuv mumkin.",
                code="CLIENT_BLOCKED",
            )
        flags.append("CLIENT_BLOCKED")

    # --- qatorlarni tayyorlash ---
    # Filial narxi bo'lsa — minimal narx filialniki (v5: A7)
    from apps.catalog.pricing import branch_price_map, price_for
    from apps.core.branch import staff_branch

    branch = staff_branch(distributor)
    price_map = branch_price_map(branch, [ln.product.pk for ln in lines])
    prepared: list[tuple[SaleLine, Decimal, bool]] = []
    min_total = _ZERO
    for line in lines:
        product = line.product
        min_price = price_for(product, branch, price_map).min_price
        if not line.is_bonus:
            min_total += min_price * line.quantity
        # chegirma bilan min narxni aylanib o'tmaslik uchun — sof birlik narxi
        below_min = (not line.is_bonus) and _net_unit_price(line) < min_price and min_price > _ZERO
        if below_min:
            if strict and not can_below:
                raise BusinessError(
                    message=(
                        f"«{product.name}» narxi {line.price} — minimal narx "
                        f"{min_price} dan past."
                    ),
                    code="PRICE_BELOW_MINIMUM",
                    details={"product_id": str(product.id),
                             "min_price": str(min_price)},
                )
            flags.append("PRICE_BELOW_MINIMUM")
        prepared.append((line, product.cost_price, below_min))

    # Umumiy (sotuv darajasidagi) chegirma ham min narx qoidasini aylanib o'tmasin
    net_total = sum((ln.quantity * _net_unit_price(ln) for ln in lines), _ZERO)
    if discount_amount > _ZERO and net_total - discount_amount < min_total:
        if strict and not can_below:
            raise BusinessError(
                message="Chegirma bilan sotuv summasi minimal narxlardan past.",
                code="PRICE_BELOW_MINIMUM",
                details={"min_total": str(min_total)},
            )
        flags.append("PRICE_BELOW_MINIMUM")

    # 7.2 — VanStock yetarliligi (select_for_update); bir mahsulot bir necha
    # qatorda bo'lsa — jami miqdor bo'yicha (audit BE-115)
    van_rows = {
        vs.product_id: vs
        for vs in VanStock.objects.select_for_update().filter(
            distributor=distributor,
            product__in=[ln.product for ln in lines],
        ).order_by("product_id")
    }
    requested: dict = {}
    for line in lines:
        requested[line.product.id] = requested.get(line.product.id, _ZERO) + line.quantity
    checked: set = set()
    for line in lines:
        if line.product.id in checked:
            continue
        checked.add(line.product.id)
        have = van_rows.get(line.product.id)
        have_qty = have.quantity if have else _ZERO
        if have_qty < requested[line.product.id]:
            if strict:
                raise InsufficientStock(
                    message=(
                        f"Mashinada «{line.product.name}» faqat {have_qty} "
                        f"{line.product.unit.short_name} bor"
                    ),
                    details={"product_id": str(line.product.id),
                             "available": str(have_qty),
                             "requested": str(requested[line.product.id])},
                )
            flags.append("INSUFFICIENT_VAN_STOCK")

    conflict = "INSUFFICIENT_VAN_STOCK" in flags

    # --- Sale yozuvi ---
    sale = Sale(
        number=_next_number(date),
        date=date,
        distributor=distributor,
        client=client,
        order=order,
        payment_type=payment_type,
        discount_amount=discount_amount,
        due_date=due_date,
        latitude=latitude,
        longitude=longitude,
        note=note,
        client_uuid=client_uuid or None,
        is_synced=True,
        device_time=device_time,
        created_by=distributor,
        status=SaleStatus.CONFLICT if conflict else SaleStatus.COMPLETED,
    )
    sale.save()

    items: list[SaleItem] = []
    for (line, cost, below_min) in prepared:
        item = SaleItem(
            sale=sale, product=line.product, quantity=line.quantity,
            price=line.price, cost_price=cost,
            discount_percent=line.discount_percent, below_min_price=below_min,
            is_bonus=line.is_bonus,
            created_by=distributor,
        )
        item.compute()
        items.append(item)
    SaleItem.objects.bulk_create(items)

    sale.recalc()

    # to'lov / qarz taqsimoti (avval mijozning oldindan bergan avansidan yechildi)
    total = sale.total_amount
    client = Client.objects.select_for_update().get(pk=client.pk)
    advance_used = min(max(_ZERO, client.advance_balance), total) if not conflict else _ZERO
    sale.advance_used = advance_used
    sale.paid_amount, sale.debt_amount = _split_payment(
        payment_type, total, advance_used, paid_amount
    )

    # 7.3 — qarz limiti
    if sale.debt_amount > _ZERO:
        projected = client.current_debt + sale.debt_amount
        if projected > client.debt_limit and client.debt_limit > _ZERO:
            if strict and not debt_override:
                raise BusinessError(
                    message=(
                        f"«{client.name}» qarz limiti oshib ketadi "
                        f"({projected} > {client.debt_limit})."
                    ),
                    code="DEBT_LIMIT_EXCEEDED",
                    details={"current": str(client.current_debt),
                             "limit": str(client.debt_limit),
                             "requested": str(sale.debt_amount)},
                )
            flags.append("DEBT_LIMIT_EXCEEDED")

    if flags and not conflict:
        sale.status = SaleStatus.FLAGGED
    sale.flagged = bool(flags)
    sale.flag_reason = ", ".join(sorted(set(flags)))
    sale.save(update_fields=[
        "total_amount", "paid_amount", "advance_used", "debt_amount", "status",
        "flagged", "flag_reason", "updated_at",
    ])

    if not conflict:
        _apply_stock_and_debt(sale, lines, distributor, client)

    broadcast_admin(sale.branch_id, "sale.created", {
        "sale_id": str(sale.id), "number": sale.number,
        "client": client.name, "distributor": distributor.full_name,
        "total": str(sale.total_amount), "status": sale.status,
    })
    if sale.flagged or conflict:
        _notify_flagged(sale)

    return SaleResult(sale=sale, created=True, flags=sorted(set(flags)))


def _split_payment(
    payment_type: str, total: Decimal, advance_used: Decimal, paid_amount: Decimal | None
) -> tuple[Decimal, Decimal]:
    remaining_total = max(_ZERO, total - advance_used)
    if payment_type == PaymentType.DEBT:
        paid = _ZERO
    elif payment_type == PaymentType.MIXED:
        paid = min(paid_amount or _ZERO, remaining_total)
    else:
        paid = remaining_total
    return paid, max(_ZERO, remaining_total - paid)


def _apply_stock_and_debt(sale: Sale, lines: list[SaleLine], distributor, client) -> None:
    for line in sorted(lines, key=lambda ln: str(ln.product.id)):
        van_apply(distributor=distributor, product=line.product,
                  quantity=-line.quantity)

    if sale.advance_used > _ZERO:
        Client.objects.filter(pk=client.pk).update(
            advance_balance=F("advance_balance") - sale.advance_used
        )

    if sale.debt_amount > _ZERO:
        debt = Debt.objects.create(
            client=client, sale=sale, amount=sale.debt_amount,
            due_date=sale.due_date, created_by=distributor,
        )
        debt.recalc()
        debt.save(update_fields=["remaining", "status", "updated_at"])

        Client.objects.filter(pk=client.pk).update(
            current_debt=F("current_debt") + sale.debt_amount
        )

    # Jonli hamyon (CLAUDE.md 4.4) — faqat naqd tushum
    if sale.payment_type in _CASH_PAYMENTS and sale.paid_amount > _ZERO:
        wallet_apply(
            distributor=distributor,
            transaction_type=TransactionType.SALE_CASH,
            amount=sale.paid_amount,
            date=sale.date,
            reference_type="sale",
            reference_id=sale.id,
            note=f"Sotuv {sale.number}",
            user=distributor,
        )


def _guard_sale_has_no_returns(sale: Sale) -> None:
    from ..models import SaleReturn, SaleReturnItem

    if SaleReturn.objects.filter(sale=sale).exists():
        raise BusinessError(
            message="Bu sotuv bo'yicha tovar qaytarilgan — bekor qilib bo'lmaydi.",
            code="SALE_HAS_RETURNS",
        )
    sold_pids = list(sale.items.values_list("product_id", flat=True).distinct())
    if not sold_pids:
        return
    ret_by_prod = {
        r["product_id"]: r["s"]
        for r in SaleReturnItem.objects.filter(
            sale_return__client_id=sale.client_id,
            product_id__in=sold_pids,
        )
        .filter(
            Q(sale_return__sale__isnull=True)
            | Q(
                sale_return__sale__status__in=(
                    SaleStatus.COMPLETED,
                    SaleStatus.FLAGGED,
                )
            )
        )
        .values("product_id")
        .annotate(s=Sum("quantity"))
    }
    if not ret_by_prod:
        return
    other_sold = {
        r["product_id"]: r["s"]
        for r in SaleItem.objects.filter(
            sale__client_id=sale.client_id,
            sale__status__in=(SaleStatus.COMPLETED, SaleStatus.FLAGGED),
            product_id__in=sold_pids,
        )
        .exclude(sale_id=sale.id)
        .values("product_id")
        .annotate(s=Sum("quantity"))
    }
    for pid, ret_qty in ret_by_prod.items():
        if (other_sold.get(pid) or _ZERO) < (ret_qty or _ZERO):
            raise BusinessError(
                message="Bu sotuv bo'yicha tovar qaytarilgan — bekor qilib bo'lmaydi.",
                code="SALE_HAS_RETURNS",
            )


def _revert_order_delivery(sale: Sale) -> None:
    if not sale.order_id:
        return
    from apps.orders.constants import OrderStatus
    from apps.orders.models import Order

    order = Order.objects.select_for_update().get(pk=sale.order_id)
    order_items = list(order.items.order_by("created_at"))
    touched: set = set()
    for s_item in sale.items.all():
        rem = s_item.quantity or _ZERO
        candidates = [
            oi
            for oi in reversed(order_items)
            if oi.product_id == s_item.product_id
            and oi.is_bonus == s_item.is_bonus
            and (oi.delivered_quantity or _ZERO) > _ZERO
        ]
        if not candidates:
            candidates = [
                oi
                for oi in reversed(order_items)
                if oi.product_id == s_item.product_id
                and (oi.delivered_quantity or _ZERO) > _ZERO
            ]
        for oi in candidates:
            if rem <= _ZERO:
                break
            take = min(oi.delivered_quantity or _ZERO, rem)
            oi.delivered_quantity = (oi.delivered_quantity or _ZERO) - take
            rem -= take
            touched.add(oi)
    for oi in touched:
        oi.save(update_fields=["delivered_quantity", "updated_at"])
    has_partial = any((oi.delivered_quantity or _ZERO) > _ZERO for oi in order_items)
    order.status = (
        OrderStatus.PARTIALLY_DELIVERED
        if has_partial
        else (OrderStatus.LOADED if order.loading_id else OrderStatus.APPROVED)
    )
    order.save(update_fields=["status", "updated_at"])


def _apply_order_delivery(sale: Sale) -> None:
    if not sale.order_id:
        return
    from apps.orders.constants import OrderStatus
    from apps.orders.models import Order

    order = Order.objects.select_for_update().get(pk=sale.order_id)
    order_items = list(order.items.order_by("created_at"))
    touched: set = set()
    for s_item in sale.items.all():
        rem = s_item.quantity or _ZERO
        exact = [
            oi
            for oi in order_items
            if oi.product_id == s_item.product_id and oi.is_bonus == s_item.is_bonus
        ]
        matches = exact or [oi for oi in order_items if oi.product_id == s_item.product_id]
        for oi in matches:
            if rem <= _ZERO:
                break
            room = (oi.quantity or _ZERO) - (oi.delivered_quantity or _ZERO)
            if room <= _ZERO:
                continue
            take = min(room, rem)
            oi.delivered_quantity = (oi.delivered_quantity or _ZERO) + take
            rem -= take
            touched.add(oi)
        if rem > _ZERO and matches:
            matches[-1].delivered_quantity = (
                (matches[-1].delivered_quantity or _ZERO) + rem
            )
            touched.add(matches[-1])
    for oi in touched:
        oi.save(update_fields=["delivered_quantity", "updated_at"])
    if order.assigned_to_id is None:
        order.assigned_to = sale.distributor
    fully = all((oi.delivered_quantity or _ZERO) >= oi.quantity for oi in order_items)
    order.status = OrderStatus.DELIVERED if fully else OrderStatus.PARTIALLY_DELIVERED
    order.save(update_fields=["status", "assigned_to", "updated_at"])


@transaction.atomic
def cancel_sale(sale: Sale, user=None, reason: str = "") -> Sale:
    """Sotuvni bekor qiladi: mashina qoldig'ini va qarzni qaytaradi."""
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    from apps.dayclose.services.lock import assert_day_open

    assert_day_open(sale.distributor, sale.date, user=user, reason=reason, kind="Sale")
    if sale.status == SaleStatus.CANCELLED:
        raise BusinessError(message="Sotuv allaqachon bekor qilingan.",
                            code="ALREADY_CANCELLED")

    prev_status = sale.status
    if prev_status in (SaleStatus.COMPLETED, SaleStatus.FLAGGED):
        _guard_sale_has_no_returns(sale)
        debt = getattr(sale, "debt", None)
        if debt is not None and debt.paid_amount > _ZERO:
            raise BusinessError(
                message="Qarzga to'lov qilingan — avval to'lovni bekor qiling.",
                code="DEBT_HAS_PAYMENTS",
            )
        from apps.warehouse.constants import MovementType
        from apps.warehouse.models import StockMovement
        from apps.warehouse.services.stock import apply_movement

        order_mv = (
            StockMovement.objects.filter(
                reference_type="order",
                reference_id=str(sale.order_id),
                movement_type=MovementType.OUT_SALE,
            )
            .select_related("warehouse")
            .first()
            if sale.order_id and sale.order.loading_id is None
            else None
        )
        for item in sale.items.select_related("product").order_by("product_id"):
            if order_mv is not None:
                apply_movement(
                    warehouse=order_mv.warehouse,
                    product=item.product,
                    quantity=item.quantity,
                    movement_type=MovementType.IN_RETURN,
                    user=user,
                    reference_type="sale_cancel",
                    reference_id=str(sale.id),
                    to_location=order_mv.warehouse.name,
                    note=f"Sotuv {sale.number} bekor qilindi",
                )
            else:
                van_apply(distributor=sale.distributor, product=item.product,
                          quantity=item.quantity)
        if debt is not None:
            Client.objects.filter(pk=sale.client_id).update(
                current_debt=F("current_debt") - debt.remaining
            )
            debt.delete()
        if sale.advance_used > _ZERO:
            Client.objects.filter(pk=sale.client_id).update(
                advance_balance=F("advance_balance") + sale.advance_used
            )

        # hamyondagi naqd tushumni teskari yozuv bilan qaytaramiz
        reverse_reference(
            distributor=sale.distributor, reference_type="sale",
            reference_id=sale.id, user=user, note=f"Sotuv {sale.number} bekor qilindi",
        )
        _revert_order_delivery(sale)

    sale.status = SaleStatus.CANCELLED
    sale.cancelled_at = timezone.now()
    sale.save(update_fields=["status", "cancelled_at", "updated_at"])
    AuditLog.objects.create(
        user=user, action="sale.cancelled", model_name="Sale",
        object_id=str(sale.id), changes={"reason": reason, "number": sale.number},
    )
    return sale


@transaction.atomic
def resolve_conflict(sale: Sale, *, accept: bool, user=None) -> Sale:
    """CONFLICT holatidagi sotuvni admin hal qiladi (CLAUDE.md 4.4)."""
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status != SaleStatus.CONFLICT:
        raise BusinessError(message="Bu sotuv ziddiyatli emas.", code="NOT_CONFLICT")

    # admin qarori — qoldiq, qarz va hamyonga ta'sir qiladi (audit BE-111)
    AuditLog.objects.create(
        user=user, action="sale.conflict_accepted" if accept else "sale.conflict_rejected",
        model_name="sales.Sale", object_id=str(sale.id),
        changes={"number": sale.number, "total": str(sale.total_amount)},
    )
    if not accept:
        sale.status = SaleStatus.CANCELLED
        sale.cancelled_at = timezone.now()
        sale.save(update_fields=["status", "cancelled_at", "updated_at"])
        return sale

    lines = [
        SaleLine(
            product=i.product,
            quantity=i.quantity,
            price=i.price,
            discount_percent=i.discount_percent,
            is_bonus=i.is_bonus,
        )
        for i in sale.items.select_related("product")
    ]
    for line in lines:
        # Ziddiyatni qabul qilish — qoldiq manfiy bo'lishiga yo'l qo'yamiz emas,
        # avval ADJUSTMENT bilan mashinaga tovar kiritish kerak. Shu sababli
        # bu yerda faqat mavjud bo'lsa yechamiz.
        van_apply(distributor=sale.distributor, product=line.product,
                  quantity=-line.quantity)
    sale.status = SaleStatus.FLAGGED if sale.flag_reason else SaleStatus.COMPLETED
    update_fields = ["status", "updated_at"]
    client = Client.objects.select_for_update().get(pk=sale.client_id)
    advance_used = min(max(_ZERO, client.advance_balance), sale.total_amount)
    if advance_used > _ZERO and sale.advance_used == _ZERO:
        sale.advance_used = advance_used
        sale.paid_amount, sale.debt_amount = _split_payment(
            sale.payment_type, sale.total_amount, advance_used, sale.paid_amount
        )
        update_fields.extend(["advance_used", "paid_amount", "debt_amount"])
        Client.objects.filter(pk=client.pk).update(
            advance_balance=F("advance_balance") - advance_used
        )
    sale.save(update_fields=update_fields)
    _apply_debt_only(sale)
    _apply_order_delivery(sale)
    return sale


def _apply_debt_only(sale: Sale) -> None:
    if sale.payment_type in _CASH_PAYMENTS and sale.paid_amount > _ZERO:
        wallet_apply(
            distributor=sale.distributor,
            transaction_type=TransactionType.SALE_CASH,
            amount=sale.paid_amount, date=sale.date,
            reference_type="sale", reference_id=sale.id,
            note=f"Sotuv {sale.number} (ziddiyat hal qilindi)",
            user=sale.distributor,
        )
    if sale.debt_amount > _ZERO and not hasattr(sale, "debt"):
        debt = Debt.objects.create(
            client=sale.client, sale=sale, amount=sale.debt_amount,
            due_date=sale.due_date, created_by=sale.distributor,
        )
        debt.recalc()
        debt.save(update_fields=["remaining", "status", "updated_at"])
        Client.objects.filter(pk=sale.client_id).update(
            current_debt=F("current_debt") + sale.debt_amount
        )


def _notify_flagged(sale: Sale) -> None:
    AuditLog.objects.create(
        user=sale.distributor,
        action="sale.flagged" if sale.flagged else "sale.conflict",
        model_name="Sale",
        object_id=str(sale.id),
        changes={"reason": sale.flag_reason, "status": sale.status,
                 "number": sale.number},
    )
    broadcast_admin(
        sale.branch_id,
        "sale.flagged",
        {"sale_id": str(sale.id), "number": sale.number,
         "reason": sale.flag_reason, "status": sale.status},
    )
    from apps.core.branch import staff_branch
    from apps.notifications.services import notify_admins

    notify_admins(
        type="sale.flagged",
        title="Belgilangan sotuv" if sale.flagged else "Ziddiyatli sotuv",
        body=(f"{sale.number} · {sale.client.name} · {sale.distributor.full_name} "
              f"· {sale.flag_reason or sale.status}"),
        data={"sale_id": str(sale.id)},
        branch=staff_branch(sale.distributor),
    )
