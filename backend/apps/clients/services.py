"""Mijozlar — service layer."""
from __future__ import annotations

from datetime import date as date_cls
from decimal import Decimal

from django.db import transaction
from django.db.models import F

from apps.core.business_day import business_date
from apps.sales.services.sale import ensure_client_in_scope
from apps.wallet.constants import TransactionType
from apps.wallet.services import wallet_apply

from .models import Client, ClientAdvance


@transaction.atomic
def record_client_advance(
    *,
    client: Client,
    amount: Decimal,
    payment_type: str,
    user,
    pay_date: date_cls | None = None,
    note: str = "",
) -> Client:
    """Mijozdan avans qabul qiladi, balans va hamyonni atomik yangilaydi."""
    locked = Client.objects.select_for_update().get(pk=client.pk)
    ensure_client_in_scope(user, locked)
    resolved_date = pay_date or business_date()

    adv = ClientAdvance.objects.create(
        client=locked,
        amount=amount,
        payment_type=payment_type,
        date=resolved_date,
        received_by=user,
        note=note,
        created_by=user,
    )
    Client.objects.filter(pk=locked.pk).update(
        advance_balance=F("advance_balance") + amount
    )
    if payment_type == "NAQD":
        wallet_apply(
            distributor=user,
            transaction_type=TransactionType.DEBT_COLLECTED,
            amount=amount,
            date=resolved_date,
            reference_type="client_advance",
            reference_id=adv.id,
            note=f"Avans: {locked.name}",
            user=user,
        )
    locked.refresh_from_db()
    return locked
