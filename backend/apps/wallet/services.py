"""Hamyon — service layer (CLAUDE.md 5.2, 6).

Barcha naqd pul harakati SHU YERDAN o'tadi. `amount` ishorali saqlanadi:
  balance == SUM(WalletTransaction.amount)   (butunlik sharti)
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from apps.core.business_day import business_date

from .constants import NEGATIVE_TYPES, POSITIVE_TYPES, TransactionType
from .models import DistributorWallet, WalletTransaction

_ZERO = Decimal("0")


def get_or_create_wallet(distributor) -> DistributorWallet:
    wallet, _created = DistributorWallet.objects.get_or_create(
        distributor=distributor, defaults={"balance": _ZERO}
    )
    return wallet


def live_wallet_summary(
    distributor,
) -> tuple[DistributorWallet, Decimal, Decimal, Decimal]:
    """`(wallet, pending_expense, pending_handover, live_balance)` — Qo'limdagi pul."""
    from apps.dayclose.models import CashHandover
    from apps.expenses.models import DistributorExpense

    wallet = get_or_create_wallet(distributor)
    pending_expense = (
        DistributorExpense.objects.filter(
            distributor=distributor,
            status="PENDING",
            payment_source="CASH_ON_HAND",
        ).aggregate(s=Sum("amount"))["s"]
        or _ZERO
    )
    pending_handover = (
        CashHandover.objects.filter(
            distributor=distributor, confirmed=False
        ).aggregate(s=Sum("amount"))["s"]
        or _ZERO
    )
    live_balance = wallet.balance - pending_expense - pending_handover
    return wallet, pending_expense, pending_handover, live_balance


@transaction.atomic
def wallet_apply(
    *,
    distributor,
    transaction_type: str,
    amount: Decimal,
    date=None,
    reference_type: str = "",
    reference_id: str = "",
    note: str = "",
    user=None,
) -> WalletTransaction:
    """Hamyon balansini `amount` ga o'zgartiradi (ishorali kiritiladi).

    Kirim turlari uchun amount > 0, chiqim turlari uchun amount < 0 bo'lishi kerak
    (CORRECTION bundan mustasno).
    """
    if amount == _ZERO:
        raise ValueError("amount 0 bo'lishi mumkin emas")
    if transaction_type in POSITIVE_TYPES and amount < _ZERO:
        raise ValueError(f"{transaction_type} uchun amount musbat bo'lishi kerak")
    if transaction_type in NEGATIVE_TYPES and amount > _ZERO:
        raise ValueError(f"{transaction_type} uchun amount manfiy bo'lishi kerak")

    wallet = DistributorWallet.objects.select_for_update().get_or_create(
        distributor=distributor, defaults={"balance": _ZERO}
    )[0]

    new_balance = wallet.balance + amount
    wallet.balance = new_balance
    wallet.save(update_fields=["balance", "updated_at"])

    tx = WalletTransaction.objects.create(
        wallet=wallet,
        date=date or business_date(),
        transaction_type=transaction_type,
        amount=amount,
        balance_after=new_balance,
        reference_type=reference_type,
        reference_id=str(reference_id),
        note=note,
        created_by=user,
    )

    from realtime.broadcast import broadcast

    broadcast(f"distributor_{distributor.id}", "wallet.updated", {
        "balance": str(new_balance),
        "transaction_type": transaction_type,
        "amount": str(amount),
    })
    return tx


@transaction.atomic
def reverse_reference(
    *, distributor, reference_type: str, reference_id: str, user=None, note: str = ""
) -> list[WalletTransaction]:
    """Berilgan havola hamyonga qo'shgan sof ta'sirni CORRECTION bilan bekor qiladi.

    O'chirilmaydi — teskari ishorali yozuv qo'shiladi (CLAUDE.md 5.1). Idempotent:
    havola bo'yicha barcha yozuvlar (avvalgi CORRECTION'lar ham) yig'indisi olinadi,
    shuning uchun ikki marta chaqirilsa ikkinchisi hech narsa qilmaydi.
    """
    wallet, _created = DistributorWallet.objects.select_for_update().get_or_create(
        distributor=distributor, defaults={"balance": _ZERO}
    )
    net = WalletTransaction.objects.filter(
        wallet=wallet, reference_type=reference_type,
        reference_id=str(reference_id),
    ).aggregate(s=Sum("amount"))["s"] or _ZERO

    if net == _ZERO:
        return []

    return [wallet_apply(
        distributor=distributor,
        transaction_type=TransactionType.CORRECTION,
        amount=-net,
        reference_type=reference_type,
        reference_id=reference_id,
        note=note or "Bekor qilindi",
        user=user,
    )]


def _opening_staff():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.filter(is_active=True, is_deleted=False)


def wallet_opening_sheet() -> list[dict]:
    """Boshlang'ich balans uchun faol xodimlar — hamyon balansi bilan."""
    from apps.core.services.opening import sheet_row

    balances = dict(DistributorWallet.objects.values_list("distributor_id", "balance"))
    return [
        sheet_row(id=u.id, name=u.full_name, code=u.phone,
                  current=balances.get(u.id, _ZERO))
        for u in _opening_staff().order_by("full_name", "pk")
    ]


@transaction.atomic
def wallet_opening_bulk(*, rows: list[dict], note: str, user) -> dict:
    from apps.core.services.opening import audit_bulk, bulk_result, plan_deltas

    staff = {u.id: u for u in _opening_staff().filter(id__in=[r["id"] for r in rows])}
    current = dict.fromkeys(staff, _ZERO)
    current.update(
        DistributorWallet.objects.select_for_update()
        .filter(distributor_id__in=staff)
        .values_list("distributor_id", "balance")
    )
    changes = plan_deltas(rows, current)
    for staff_id, delta in changes:
        if delta != _ZERO:
            wallet_apply(
                distributor=staff[staff_id],
                transaction_type=TransactionType.OPENING_BALANCE,
                amount=delta, note=note, user=user,
            )
    audit_bulk(user=user, kind="wallet", note=note, changes=changes)
    return bulk_result(changes)


def wallet_matches_ledger(distributor) -> bool:
    """CLAUDE.md 5.2: balance == SUM(transactions.amount)?"""
    wallet = get_or_create_wallet(distributor)
    total = wallet.transactions.aggregate(s=Sum("amount"))["s"] or _ZERO
    return wallet.balance == total
