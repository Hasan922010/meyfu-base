"""Qarz undirish — service layer (CLAUDE.md 6, 4.2 offline)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.clients.models import Client
from apps.core.business_day import business_date
from apps.core.exceptions import BusinessError
from apps.core.models import AuditLog
from apps.core.services.opening import audit_bulk, bulk_result, plan_deltas, sheet_row
from apps.wallet.constants import TransactionType
from apps.wallet.services import reverse_reference, wallet_apply

from ..constants import DEBT_PAYMENT_TYPES, PaymentType
from ..models import Debt, DebtPayment, Sale
from .sale import _off_route, ensure_client_in_scope

_ZERO = Decimal("0")


@dataclass
class DebtPaymentResult:
    payment: DebtPayment
    created: bool = True
    duplicate: bool = False
    total_amount: Decimal | None = None


@transaction.atomic
def collect_debt_payment(
    *,
    debt: Debt,
    amount: Decimal,
    collected_by,
    payment_type: str = PaymentType.CASH,
    date=None,
    client_uuid: str | None = None,
    collection_id: uuid.UUID | str | None = None,
    device_time=None,
    note: str = "",
    strict: bool = True,
) -> DebtPaymentResult:
    date = date or business_date()

    if client_uuid:
        existing = DebtPayment.objects.filter(client_uuid=client_uuid).first()
        if existing:
            return DebtPaymentResult(
                payment=existing, created=False, duplicate=True,
                total_amount=_collection_total(existing),
            )

    from apps.dayclose.services.lock import resolve_operation_date

    date, _late = resolve_operation_date(
        collected_by, date, offline=not strict, kind="DebtPayment"
    )

    if payment_type not in DEBT_PAYMENT_TYPES:
        raise BusinessError(
            message="Qarz to'lovi naqd, plastik yoki o'tkazma bo'lishi mumkin.",
            code="INVALID_PAYMENT_TYPE",
        )

    if hasattr(collected_by, "has_app_permission") and not collected_by.has_app_permission("can_collect_debts"):
        raise BusinessError(
            message="Sizda qarz / pul undirish huquqi yo'q.",
            code="DEBT_COLLECTION_FORBIDDEN",
            status_code=403,
        )

    ensure_client_in_scope(collected_by, debt.client)
    # PostgreSQL `FOR UPDATE` nullable FK (sale / sale__order) outer join bilan
    # birga ishlatsa NotSupportedError beradi — avval faqat Debt ni qulflaymiz.
    debt = Debt.objects.select_for_update().get(pk=debt.pk)
    if _off_route(collected_by, debt.client):
        sale = (
            Sale.objects.select_related("order").filter(pk=debt.sale_id).first()
            if debt.sale_id is not None
            else None
        )
        own_sale_debt = (
            sale is not None
            and (
                sale.distributor_id == collected_by.id
                or (
                    sale.order_id is not None
                    and (
                        sale.order.assigned_to_id == collected_by.id
                        or sale.order.taken_by_id == collected_by.id
                    )
                )
            )
        )
        if not own_sale_debt:
            if strict:
                raise BusinessError(
                    message="Bu qarz sizning marshrutingizda emas.",
                    code="DEBT_NOT_ON_ROUTE",
                )
            note = f"{note} · offline: marshrutdan tashqari".strip(" ·")
            AuditLog.objects.create(
                user=collected_by,
                action="debt_payment.off_route_sync",
                model_name="Debt",
                object_id=str(debt.id),
                changes={"client": str(debt.client_id), "collector": str(collected_by.id)},
            )
    if amount <= _ZERO:
        raise BusinessError(message="To'lov summasi musbat bo'lishi kerak.",
                            code="INVALID_AMOUNT")
    if amount > debt.remaining:
        # Offline (strict=False): qarz boshqa qurilmada qisman/to'liq to'langan
        # bo'lishi mumkin — mavjud qoldiqqa moslashtiramiz, yo'qolgan pul bo'lmasin.
        if strict or debt.remaining <= _ZERO:
            raise BusinessError(
                message=(
                    "Bu qarz allaqachon to'langan."
                    if debt.remaining <= _ZERO
                    else f"To'lov ({amount}) qarz qoldig'idan "
                    f"({debt.remaining}) katta."
                ),
                code="DEBT_ALREADY_PAID" if debt.remaining <= _ZERO else "OVERPAYMENT",
                details={"remaining": str(debt.remaining)},
            )
        note = (f"{note} · offline: qoldiqqa moslashtirildi ({amount}→"
                f"{debt.remaining})").strip(" ·")
        amount = debt.remaining

    payment = DebtPayment.objects.create(
        debt=debt, amount=amount, payment_type=payment_type,
        collected_by=collected_by, date=date,
        client_uuid=client_uuid or None,
        collection_id=collection_id or None,
        device_time=device_time, note=note,
        created_by=collected_by,
    )

    debt.paid_amount += amount
    debt.recalc()
    debt.save(update_fields=["paid_amount", "remaining", "status", "updated_at"])

    Client.objects.filter(pk=debt.client_id).update(
        current_debt=F("current_debt") - amount
    )

    # Jonli hamyon — faqat naqd undirilgan qarz (CLAUDE.md 4.4)
    if payment_type == PaymentType.CASH:
        wallet_apply(
            distributor=collected_by,
            transaction_type=TransactionType.DEBT_COLLECTED,
            amount=amount, date=date,
            reference_type="debt_payment", reference_id=payment.id,
            note=f"Qarz undirildi: {debt.client.name}",
            user=collected_by,
        )

    return DebtPaymentResult(payment=payment, created=True, total_amount=amount)


def _collection_total(payment: DebtPayment) -> Decimal:
    if not payment.collection_id:
        return payment.amount
    return (
        DebtPayment.objects.filter(collection_id=payment.collection_id, is_deleted=False)
        .aggregate(s=Sum("amount"))["s"]
        or payment.amount
    )


@transaction.atomic
def collect_client_debt_payment(
    *,
    client: Client,
    amount: Decimal,
    collected_by,
    payment_type: str = PaymentType.CASH,
    date=None,
    client_uuid: str | None = None,
    device_time=None,
    note: str = "",
    strict: bool = True,
) -> DebtPaymentResult:
    """Mijozning barcha ochiq qarzlariga FIFO tartibida to'lov taqsimlaydi."""
    if client_uuid:
        existing = DebtPayment.objects.filter(client_uuid=client_uuid).first()
        if existing:
            return DebtPaymentResult(
                payment=existing, created=False, duplicate=True,
                total_amount=_collection_total(existing),
            )

    open_debts = list(
        Debt.objects.select_for_update()
        .filter(client=client, remaining__gt=_ZERO)
        .order_by(F("due_date").asc(nulls_last=True), "created_at", "pk")
    )
    total_remaining = sum((d.remaining for d in open_debts), _ZERO)
    if total_remaining <= _ZERO:
        raise BusinessError(
            message="Ushbu mijozda ochiq qarz topilmadi.",
            code="DEBT_ALREADY_PAID",
        )
    if amount <= _ZERO:
        raise BusinessError(
            message="To'lov summasi musbat bo'lishi kerak.",
            code="INVALID_AMOUNT",
        )
    if amount > total_remaining:
        if strict:
            raise BusinessError(
                message=(
                    f"To'lov ({amount}) mijozning jami qarz qoldig'idan "
                    f"({total_remaining}) katta."
                ),
                code="OVERPAYMENT",
                details={"remaining": str(total_remaining)},
            )
        note = (
            f"{note} · offline: qoldiqqa moslashtirildi ({amount}→{total_remaining})"
        ).strip(" ·")
        amount = total_remaining

    left = amount
    group_id = uuid.uuid4()
    first_result: DebtPaymentResult | None = None
    paid_total = _ZERO
    for idx, debt in enumerate(open_debts):
        if left <= _ZERO:
            break
        part = min(left, debt.remaining)
        res = collect_debt_payment(
            debt=debt,
            amount=part,
            collected_by=collected_by,
            payment_type=payment_type,
            date=date,
            client_uuid=client_uuid if idx == 0 else None,
            collection_id=group_id,
            device_time=device_time,
            note=note,
            strict=strict,
        )
        if first_result is None:
            first_result = res
        paid_total += res.payment.amount
        left -= part
    assert first_result is not None
    return DebtPaymentResult(
        payment=first_result.payment,
        created=first_result.created,
        duplicate=first_result.duplicate,
        total_amount=paid_total,
    )


@transaction.atomic
def recalc_debt_and_client(debt: Debt) -> None:
    """Qarz va mijozning joriy qarzini faol DebtPayment/Debt yozuvlaridan qayta hisoblaydi."""
    from django.db.models import Sum

    paid = (
        DebtPayment.objects.filter(debt=debt, is_deleted=False).aggregate(s=Sum("amount"))["s"]
        or _ZERO
    )
    debt.paid_amount = paid
    debt.recalc()
    debt.save(update_fields=["paid_amount", "remaining", "status", "updated_at"])

    total_remaining = (
        Debt.objects.filter(client_id=debt.client_id, is_deleted=False).aggregate(
            s=Sum("remaining")
        )["s"]
        or _ZERO
    )
    Client.objects.filter(pk=debt.client_id).update(current_debt=total_remaining)


@transaction.atomic
def cancel_debt_payment(payment: DebtPayment, *, user, reason: str = "") -> DebtPayment:
    """SuperAdmin uchun 24 soat ichida qarz to'lovini bekor qilish va qarzni tiklash."""
    from apps.users.constants import Role

    if not (
        getattr(user, "is_superuser", False)
        or getattr(user, "role", None) == Role.SUPER_ADMIN
    ):
        raise BusinessError(
            message="Qarz to'lovini faqat SuperAdmin bekor qila oladi.",
            code="CANCEL_FORBIDDEN",
            status_code=403,
        )

    payment = (
        DebtPayment.all_objects.select_for_update()
        .select_related("debt", "debt__client", "collected_by")
        .get(pk=payment.pk)
    )
    if payment.is_deleted:
        raise BusinessError(
            message="Bu to'lov allaqachon bekor qilingan.",
            code="ALREADY_CANCELLED",
        )
    if timezone.now() - payment.created_at > timedelta(hours=24):
        raise BusinessError(
            message="To'lovni faqat 24 soat ichida bekor qilish mumkin.",
            code="CANCEL_WINDOW_EXPIRED",
        )

    if payment.collection_id:
        siblings = list(
            DebtPayment.all_objects.select_for_update()
            .select_related("debt", "debt__client", "collected_by")
            .filter(collection_id=payment.collection_id, is_deleted=False)
            .order_by("created_at", "pk")
        )
    else:
        siblings = [payment]

    debt_ids = sorted({s.debt_id for s in siblings})
    debts = {
        d.pk: d
        for d in Debt.objects.select_for_update().filter(pk__in=debt_ids).order_by("pk")
    }
    first_debt = debts[payment.debt_id]
    Client.objects.select_for_update().get(pk=first_debt.client_id)

    total_cancelled = _ZERO
    for s in siblings:
        d = debts[s.debt_id]
        if s.payment_type == PaymentType.CASH:
            reverse_reference(
                distributor=s.collected_by,
                reference_type="debt_payment",
                reference_id=str(s.id),
                user=user,
                note=(
                    f"Qarz to'lovi bekor qilindi ({d.client.name}): {reason}"
                    if reason
                    else f"Qarz to'lovi bekor qilindi ({d.client.name})"
                ),
            )
        s.is_deleted = True
        s.save(update_fields=["is_deleted", "updated_at"])
        total_cancelled += s.amount

    for d_id in debt_ids:
        recalc_debt_and_client(debts[d_id])
    payment.refresh_from_db()

    AuditLog.objects.create(
        user=user,
        action="debt_payment.cancelled",
        model_name="DebtPayment",
        object_id=str(payment.id),
        changes={
            "amount": str(total_cancelled),
            "client": str(first_debt.client_id),
            "debt": str(first_debt.id),
            "payment_ids": [str(s.id) for s in siblings],
            "reason": reason,
        },
    )
    return payment


@transaction.atomic
def create_opening_debt(
    *, client: Client, amount: Decimal, note: str = "", user=None
) -> Debt:
    """Mijozning boshlang'ich qarzi — sotuvsiz (CLAUDE.md 6 — Boshlang'ich
    qoldiqlar). `Debt.sale` shu holat uchun ataylab nullable qilingan."""
    if amount <= _ZERO:
        raise BusinessError(
            message="Boshlang'ich qarz summasi musbat bo'lishi kerak.",
            code="INVALID_AMOUNT",
        )

    debt = Debt.objects.create(
        client=client, sale=None, amount=amount, remaining=amount,
        created_by=user,
    )
    Client.objects.filter(pk=client.pk).update(
        current_debt=F("current_debt") + amount
    )

    # Debt'da `note` maydoni yo'q — CLAUDE.md 5.3 "qoldiq tuzatish" majburiy
    # yozilishi kerak bo'lgan harakatlardan, shu sabab AuditLog'ga yoziladi.
    from apps.core.models import AuditLog

    AuditLog.objects.create(
        user=user, action="debt.opening_balance", model_name="Debt",
        object_id=str(debt.id),
        changes={"client": str(client.id), "amount": str(amount), "note": note},
    )
    return debt


def _opening_clients(branch):
    qs = Client.objects.filter(is_blocked=False)
    return qs.filter(branch=branch) if branch is not None else qs


def client_opening_sheet(branch=None) -> list[dict]:
    """Boshlang'ich qarz uchun bloklanmagan mijozlar — joriy qarzi bilan.

    `branch` — faqat shu filial mijozlari (filial rahbari uchun).
    """
    return [
        sheet_row(id=c.id, name=c.name, code=c.phone, current=c.current_debt)
        for c in _opening_clients(branch).order_by("name", "phone", "pk")
    ]


@transaction.atomic
def client_opening_bulk(*, rows: list[dict], note: str, user, branch=None) -> dict:
    """Yakuniy qarz kiritiladi — faqat oshirish mumkin (qarz sotuvsiz yaratiladi).

    Kamaytirish qarz to'lovi orqali bo'ladi, aks holda qarzlar jurnali
    (Debt/DebtPayment) va `current_debt` bir-biridan ajrab qoladi.
    """
    clients = {
        c.id: c
        for c in _opening_clients(branch).select_for_update().filter(
            id__in=[row["id"] for row in rows]
        )
    }
    changes = plan_deltas(rows, {pk: c.current_debt for pk, c in clients.items()})
    lowered = [clients[pk].name for pk, delta in changes if delta < _ZERO]
    if lowered:
        names = ", ".join(lowered[:3]) + ("…" if len(lowered) > 3 else "")
        raise ValidationError({
            "rows": (
                f"Qarzni bu yerda kamaytirib bo'lmaydi ({names}) — "
                "qarz to'lovi orqali kiriting."
            )
        })
    for client_id, delta in changes:
        if delta > _ZERO:
            create_opening_debt(
                client=clients[client_id], amount=delta, note=note, user=user
            )
    audit_bulk(user=user, kind="client", note=note, changes=changes)
    return bulk_result(changes)


@transaction.atomic
def adjust_client_debt(
    *,
    client: Client,
    target_debt: Decimal,
    user=None,
    note: str = "Django Admin tuzatish",
) -> Decimal:
    """Mijozning joriy qarzini (`Debt` yozuvlari bilan mos holda) belgilangan qiymatga keltiradi."""
    target_debt = Decimal(target_debt)
    if target_debt < _ZERO:
        raise BusinessError(
            message="Mijoz qarzi manfiy bo'lishi mumkin emas.",
            code="INVALID_AMOUNT",
        )

    locked = Client.objects.select_for_update().get(pk=client.pk)
    before_debt = locked.current_debt
    actual_remaining = (
        Debt.objects.filter(client=locked, is_deleted=False).aggregate(s=Sum("remaining"))["s"]
        or _ZERO
    )
    delta = target_debt - actual_remaining

    if delta > _ZERO:
        create_opening_debt(client=locked, amount=delta, note=note, user=user)
    elif delta < _ZERO:
        left = -delta
        # Avval sotuvsiz boshlang'ich qarzlarni, yetmasa oxirgi ochiq sotuv qarzlarini kamaytiramiz
        open_debts = (
            Debt.objects.select_for_update()
            .filter(client=locked, is_deleted=False, remaining__gt=_ZERO)
            .order_by(F("sale_id").asc(nulls_first=True), "-created_at", "-pk")
        )
        for debt in open_debts:
            cut = min(left, debt.remaining)
            debt.amount -= cut
            debt.recalc()
            debt.save(update_fields=["amount", "remaining", "status", "updated_at"])
            left -= cut
            if left <= _ZERO:
                break

    Client.objects.filter(pk=locked.pk).update(current_debt=target_debt)
    client.current_debt = target_debt

    if before_debt != target_debt or delta != _ZERO:
        AuditLog.objects.create(
            user=user,
            action="client.debt_adjusted",
            model_name="Client",
            object_id=str(locked.pk),
            changes={
                "before": str(before_debt),
                "after": str(target_debt),
                "delta": str(delta),
                "note": note,
            },
        )
    return target_debt
