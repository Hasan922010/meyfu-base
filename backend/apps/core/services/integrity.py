"""Butunlik tekshiruvi — balans = jurnal yig'indisi (CLAUDE.md 5.2, 15).

`DistributorWallet.balance`, `Stock.quantity`, `VanStock.quantity`,
`CashAccount.balance` — denormalized (tezlik uchun). Haqiqat manbai — jurnal.
Bu modul denormalized qiymatni jurnal yig'indisi bilan solishtiradi va
farqlarni qaytaradi. Tuzatish (`apply_integrity_fix`) denormalized qiymatni
jurnalga moslaydi — jurnalning o'zi hech qachon o'zgartirilmaydi.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_MILLI = Decimal("0.001")


def _q(value: Decimal, step: Decimal) -> str:
    return str((value or _ZERO).quantize(step))


def _wallet_mismatches() -> list[dict]:
    from apps.wallet.models import DistributorWallet

    out: list[dict] = []
    qs = DistributorWallet.objects.select_related("distributor").annotate(
        ledger=Sum("transactions__amount")
    )
    for w in qs:
        ledger = w.ledger or _ZERO
        if w.balance != ledger:
            out.append({
                "kind": "wallet",
                "id": str(w.id),
                "label": f"Hamyon · {w.distributor.full_name}",
                "stored": _q(w.balance, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(w.balance - ledger, _CENT),
            })
    return out


def _stock_mismatches() -> list[dict]:
    from apps.warehouse.models import Stock, StockMovement

    movement_totals = {
        (r["warehouse_id"], r["product_id"]): r["x"] or _ZERO
        for r in StockMovement.objects.values("warehouse_id", "product_id").annotate(
            x=Sum("quantity")
        )
    }
    out: list[dict] = []
    for s in Stock.objects.select_related("warehouse", "product"):
        ledger = movement_totals.get((s.warehouse_id, s.product_id), _ZERO)
        if s.quantity != ledger:
            out.append({
                "kind": "stock",
                "id": str(s.id),
                "label": f"Ombor qoldig'i · {s.product.sku} @ {s.warehouse.name}",
                "stored": _q(s.quantity, _MILLI),
                "ledger": _q(ledger, _MILLI),
                "diff": _q(s.quantity - ledger, _MILLI),
            })
    return out


def _van_mismatches() -> list[dict]:
    from apps.warehouse.constants import LoadingStatus
    from apps.warehouse.models import LoadingItem, VanStock

    loaded_map = {
        (r["loading__distributor_id"], r["product_id"]): r["s"] or _ZERO
        for r in LoadingItem.objects.filter(
            loading__status__in=[LoadingStatus.CONFIRMED, LoadingStatus.CLOSED]
        )
        .values("loading__distributor_id", "product_id")
        .annotate(s=Sum("quantity"))
    }
    sold_map: dict[tuple, Decimal] = {}
    returned_map: dict[tuple, Decimal] = {}
    try:
        from apps.sales.models import SaleItem, SaleReturnItem

        sold_map = {
            (r["sale__distributor_id"], r["product_id"]): r["s"] or _ZERO
            for r in SaleItem.objects.filter(
                sale__status__in=["COMPLETED", "FLAGGED"]
            )
            .values("sale__distributor_id", "product_id")
            .annotate(s=Sum("quantity"))
        }
        returned_map = {
            (r["sale_return__distributor_id"], r["product_id"]): r["s"] or _ZERO
            for r in SaleReturnItem.objects.filter(sale_return__restock=True)
            .exclude(sale_return__sale__status="CANCELLED")
            .values("sale_return__distributor_id", "product_id")
            .annotate(s=Sum("quantity"))
        }
    except Exception:  # noqa: BLE001 — sales app hali migratsiya qilinmagan bo'lishi mumkin
        pass

    daily_ret_map: dict[tuple, Decimal] = {}
    try:
        from apps.dayclose.constants import DayCloseStatus
        from apps.dayclose.models import DailyReturnItem

        daily_ret_map = {
            (r["daily_return__distributor_id"], r["product_id"]): r["s"] or _ZERO
            for r in DailyReturnItem.objects.filter(
                daily_return__day_close__status=DayCloseStatus.CLOSED
            )
            .values("daily_return__distributor_id", "product_id")
            .annotate(s=Sum("quantity"))
        }
    except Exception:  # noqa: BLE001 — dayclose app hali migratsiya qilinmagan bo'lishi mumkin
        pass

    out: list[dict] = []
    for vs in VanStock.objects.select_related("distributor", "product"):
        key = (vs.distributor_id, vs.product_id)
        expected = (
            loaded_map.get(key, _ZERO)
            - sold_map.get(key, _ZERO)
            + returned_map.get(key, _ZERO)
            - daily_ret_map.get(key, _ZERO)
        )
        if vs.quantity != expected:
            out.append({
                "kind": "van_stock",
                "id": str(vs.id),
                "label": (
                    f"Mashina qoldig'i · {vs.product.sku} @ "
                    f"{vs.distributor.full_name}"
                ),
                "stored": _q(vs.quantity, _MILLI),
                "ledger": _q(expected, _MILLI),
                "diff": _q(vs.quantity - expected, _MILLI),
            })
    return out


def _cash_mismatches() -> list[dict]:
    """Markaz va har bir filial kassasi (audit BE-106)."""
    from apps.finance.models import CashAccount
    from apps.finance.services import get_account

    get_account()  # markaz kassasi har doim mavjud
    out: list[dict] = []
    for account in CashAccount.objects.annotate(ledger=Sum("transactions__amount")):
        ledger = account.ledger or _ZERO
        if account.balance != ledger:
            out.append({
                "kind": "cash_account",
                "id": str(account.id),
                "label": f"Kassa · {account.name}",
                "stored": _q(account.balance, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(account.balance - ledger, _CENT),
            })
    return out


def _supplier_mismatches() -> list[dict]:
    """Supplier.balance == SUM(SupplierTransaction.amount) (audit BE-106)."""
    from apps.warehouse.models import Supplier

    out: list[dict] = []
    for sup in Supplier.objects.annotate(ledger=Sum("transactions__amount")):
        ledger = sup.ledger or _ZERO
        if sup.balance != ledger:
            out.append({
                "kind": "supplier",
                "id": str(sup.id),
                "label": f"Ta'minotchi · {sup.name}",
                "stored": _q(sup.balance, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(sup.balance - ledger, _CENT),
            })
    return out


def _client_debt_mismatches() -> list[dict]:
    """Client.current_debt == SUM(Debt.remaining) (audit BE-106)."""
    from apps.clients.models import Client

    out: list[dict] = []
    for c in Client.objects.annotate(
        ledger=Sum("debts__remaining", filter=Q(debts__is_deleted=False))
    ):
        ledger = c.ledger or _ZERO
        if c.current_debt != ledger:
            out.append({
                "kind": "client_debt",
                "id": str(c.id),
                "label": f"Mijoz qarzi · {c.name}",
                "stored": _q(c.current_debt, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(c.current_debt - ledger, _CENT),
            })
    return out


def _client_advance_mismatches() -> list[dict]:
    """Client.advance_balance == SUM(ClientAdvance.amount) - SUM(Sale.advance_used)."""
    from apps.clients.models import Client, ClientAdvance
    from apps.sales.models import Sale

    in_map = {
        r["client_id"]: r["s"] or _ZERO
        for r in ClientAdvance.objects.values("client_id").annotate(s=Sum("amount"))
    }
    used_map = {
        r["client_id"]: r["s"] or _ZERO
        for r in Sale.objects.filter(status__in=["COMPLETED", "FLAGGED"])
        .values("client_id")
        .annotate(s=Sum("advance_used"))
    }
    out: list[dict] = []
    for c in Client.objects.all():
        ledger = max(_ZERO, in_map.get(c.id, _ZERO) - used_map.get(c.id, _ZERO))
        if c.advance_balance != ledger:
            out.append({
                "kind": "client_advance",
                "id": str(c.id),
                "label": f"Mijoz avansi · {c.name}",
                "stored": _q(c.advance_balance, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(c.advance_balance - ledger, _CENT),
            })
    return out


def _order_mismatches() -> list[dict]:
    """Order.total_amount == SUM(items.amount) (v4 T1, CLAUDE.md 5.2)."""
    from apps.orders.models import Order

    out: list[dict] = []
    qs = Order.objects.annotate(items_sum=Sum("items__amount"))
    for o in qs:
        ledger = o.items_sum or _ZERO
        if o.total_amount != ledger:
            out.append({
                "kind": "order_total",
                "id": str(o.id),
                "label": f"Buyurtma · {o.number}",
                "stored": _q(o.total_amount, _CENT),
                "ledger": _q(ledger, _CENT),
                "diff": _q(o.total_amount - ledger, _CENT),
            })
    return out


def run_integrity_check() -> dict:
    """Barcha denormalized balanslarni jurnal bilan solishtiradi.

    Hech narsani o'zgartirmaydi. Natija: ``{ok, checked_at, counts,
    mismatch_count, mismatches}``.
    """
    from apps.clients.models import Client
    from apps.finance.models import CashAccount
    from apps.orders.models import Order
    from apps.wallet.models import DistributorWallet
    from apps.warehouse.models import Stock, Supplier, VanStock

    mismatches = (
        _wallet_mismatches()
        + _stock_mismatches()
        + _van_mismatches()
        + _cash_mismatches()
        + _supplier_mismatches()
        + _client_debt_mismatches()
        + _client_advance_mismatches()
        + _order_mismatches()
    )
    return {
        "ok": not mismatches,
        "checked_at": timezone.now().isoformat(),
        "counts": {
            "wallets": DistributorWallet.objects.count(),
            "stocks": Stock.objects.count(),
            "van_stocks": VanStock.objects.count(),
            "cash_accounts": CashAccount.objects.count(),
            "suppliers": Supplier.objects.count(),
            "clients": Client.objects.count(),
            "orders": Order.objects.count(),
        },
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


_FIX_TARGETS = {
    "wallet": ("apps.wallet.models", "DistributorWallet", "balance"),
    "stock": ("apps.warehouse.models", "Stock", "quantity"),
    "van_stock": ("apps.warehouse.models", "VanStock", "quantity"),
    "cash_account": ("apps.finance.models", "CashAccount", "balance"),
    "supplier": ("apps.warehouse.models", "Supplier", "balance"),
    "client_debt": ("apps.clients.models", "Client", "current_debt"),
    "client_advance": ("apps.clients.models", "Client", "advance_balance"),
    "order_total": ("apps.orders.models", "Order", "total_amount"),
}


@transaction.atomic
def apply_integrity_fixes(mismatches: list[dict]) -> None:
    """Bir nechta farqni bitta tranzaksiyada model turi bo'yicha ommaviy tuzatadi."""
    from importlib import import_module

    grouped: dict[str, list[dict]] = {}
    for m in mismatches:
        kind = m["kind"]
        if kind not in _FIX_TARGETS:  # pragma: no cover
            raise ValueError(f"Noma'lum tur: {kind}")
        grouped.setdefault(kind, []).append(m)

    for kind, items in grouped.items():
        mod_path, cls_name, field_name = _FIX_TARGETS[kind]
        model = getattr(import_module(mod_path), cls_name)
        objs = [model(pk=m["id"], **{field_name: Decimal(m["ledger"])}) for m in items]
        model.objects.bulk_update(objs, [field_name], batch_size=500)


def apply_integrity_fix(mismatch: dict) -> None:
    """Bitta farqni tuzatadi — denormalized qiymatni jurnal yig'indisiga moslaydi.

    Jurnal (append-only) tegilmaydi. `mismatch` — `run_integrity_check`
    qaytargan lug'atlardan biri.
    """
    apply_integrity_fixes([mismatch])
