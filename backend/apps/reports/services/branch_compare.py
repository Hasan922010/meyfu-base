"""Filiallar kesimidagi solishtirish va markaz bilan hisob-kitob (v5: A5, A6).

Davr ko'rsatkichlari — hujjatdagi muhrlangan `branch` bo'yicha (A2).
Hisob-kitob — butun tarix bo'yicha: markazdan olingan tovar (qabul qilingan
miqdor × jo'natilgan paytdagi tannarx) − markazga qaytarilgan tovar − markazga
topshirilgan pul. Musbat qoldiq — filial markazga shuncha qarzdor.
"""
from __future__ import annotations

from datetime import date as date_cls
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum, Value
from django.db.models.functions import Coalesce

from apps.expenses.models import DistributorExpense
from apps.finance.constants import CashTxType
from apps.finance.models import CashAccount, CashTransaction, CompanyExpense
from apps.sales.models import Debt, Sale, SaleItem
from apps.warehouse.constants import TransferStatus
from apps.warehouse.models import TransferItem, Warehouse

_ZERO = Decimal("0")
_DEC = DecimalField(max_digits=20, decimal_places=2)
_ACTIVE = ("COMPLETED", "FLAGGED")


def _money(value) -> str:
    return str((value or _ZERO).quantize(Decimal("0.01")))


def _sum(qs, field: str) -> Decimal:
    return qs.aggregate(s=Coalesce(Sum(field), Value(_ZERO), output_field=_DEC))["s"]


def _goods_value(qs) -> Decimal:
    value = ExpressionWrapper(F("received_quantity") * F("cost_price"), output_field=_DEC)
    return qs.aggregate(s=Coalesce(Sum(value), Value(_ZERO), output_field=_DEC))["s"]


def _received_items(branch):
    return TransferItem.objects.filter(
        transfer__status=TransferStatus.RECEIVED, received_quantity__isnull=False,
    ).filter(Q(transfer__to_warehouse=branch) | Q(transfer__from_warehouse=branch))


def settlement(branch: Warehouse) -> dict:
    """Filial ↔ markaz hisob-kitobi (butun tarix)."""
    items = _received_items(branch)
    from_center = _goods_value(items.filter(
        transfer__to_warehouse=branch, transfer__from_warehouse__is_branch=False,
    ))
    to_center = _goods_value(items.filter(
        transfer__from_warehouse=branch, transfer__to_warehouse__is_branch=False,
    ))
    cash_to_center = -_sum(
        CashTransaction.objects.filter(
            account__branch=branch, transaction_type=CashTxType.BRANCH_OUT,
        ),
        "amount",
    )
    return {
        "goods_from_center": _money(from_center),
        "goods_to_center": _money(to_center),
        "cash_to_center": _money(cash_to_center),
        "balance": _money(from_center - to_center - cash_to_center),
    }


def _group_sum(qs, group_field: str, expr) -> dict:
    return {
        row[group_field]: row["s"]
        for row in qs.values(group_field).annotate(
            s=Coalesce(Sum(expr), Value(_ZERO), output_field=_DEC)
        )
    }


def _row(
    branch: Warehouse,
    *,
    sales_map: dict,
    profit_map: dict,
    dist_exp_map: dict,
    comp_exp_map: dict,
    cash_map: dict,
    debt_map: dict,
    from_center_map: dict,
    to_center_map: dict,
    cash_to_center_map: dict,
) -> dict:
    bid = branch.pk
    agg = sales_map.get(bid) or {}
    gross = profit_map.get(bid, _ZERO)
    dist_exp = dist_exp_map.get(bid, _ZERO)
    company_exp = comp_exp_map.get(bid, _ZERO)
    from_center = from_center_map.get(bid, _ZERO)
    to_center = to_center_map.get(bid, _ZERO)
    cash_to_center = -cash_to_center_map.get(bid, _ZERO)
    return {
        "id": str(bid),
        "name": branch.name,
        "manager_name": branch.manager.full_name if branch.manager else None,
        "sales_total": _money(agg.get("total")),
        "sales_count": agg.get("count", 0),
        "active_distributors": agg.get("distributors", 0),
        "gross_profit": _money(gross),
        "expenses": _money(dist_exp + company_exp),
        "net_profit": _money(gross - dist_exp - company_exp),
        "outstanding_debt": _money(debt_map.get(bid)),
        "cash_balance": _money(cash_map.get(bid)),
        "settlement": {
            "goods_from_center": _money(from_center),
            "goods_to_center": _money(to_center),
            "cash_to_center": _money(cash_to_center),
            "balance": _money(from_center - to_center - cash_to_center),
        },
    }


def branch_comparison(start: date_cls, end: date_cls, branch_ids=None) -> dict:
    """Barcha faol filiallar (yoki `branch_ids`) — davr bo'yicha yonma-yon."""
    branches_qs = Warehouse.objects.filter(is_branch=True, is_active=True).select_related(
        "manager"
    ).order_by("name")
    if branch_ids is not None:
        branches_qs = branches_qs.filter(pk__in=branch_ids)
    branches = list(branches_qs)
    if not branches:
        return {"date_from": str(start), "date_to": str(end), "rows": []}

    bids = [b.pk for b in branches]
    sales_qs = Sale.objects.filter(
        branch_id__in=bids, date__gte=start, date__lte=end, status__in=_ACTIVE,
    )
    sales_map = {
        r["branch_id"]: r
        for r in sales_qs.values("branch_id").annotate(
            total=Coalesce(Sum("total_amount"), Value(_ZERO), output_field=_DEC),
            count=Count("id"),
            distributors=Count("distributor", distinct=True),
        )
    }
    profit_map = _group_sum(
        SaleItem.objects.filter(
            sale__branch_id__in=bids, sale__date__gte=start, sale__date__lte=end,
            sale__status__in=_ACTIVE,
        ),
        "sale__branch_id", "profit",
    )
    dist_exp_map = _group_sum(
        DistributorExpense.objects.filter(
            branch_id__in=bids, date__gte=start, date__lte=end, status="APPROVED",
        ),
        "branch_id", "amount",
    )
    comp_exp_map = _group_sum(
        CompanyExpense.objects.filter(branch_id__in=bids, date__gte=start, date__lte=end),
        "branch_id", "amount",
    )
    cash_map = {
        a.branch_id: a.balance
        for a in CashAccount.objects.filter(branch_id__in=bids)
    }
    debt_map = _group_sum(
        Debt.objects.filter(client__branch_id__in=bids).exclude(status="PAID"),
        "client__branch_id", "remaining",
    )

    goods_expr = ExpressionWrapper(F("received_quantity") * F("cost_price"), output_field=_DEC)
    received = TransferItem.objects.filter(
        transfer__status=TransferStatus.RECEIVED, received_quantity__isnull=False,
    )
    from_center_map = _group_sum(
        received.filter(
            transfer__to_warehouse_id__in=bids, transfer__from_warehouse__is_branch=False,
        ),
        "transfer__to_warehouse_id", goods_expr,
    )
    to_center_map = _group_sum(
        received.filter(
            transfer__from_warehouse_id__in=bids, transfer__to_warehouse__is_branch=False,
        ),
        "transfer__from_warehouse_id", goods_expr,
    )
    cash_to_center_map = _group_sum(
        CashTransaction.objects.filter(
            account__branch_id__in=bids, transaction_type=CashTxType.BRANCH_OUT,
        ),
        "account__branch_id", "amount",
    )

    rows = [
        _row(
            b,
            sales_map=sales_map,
            profit_map=profit_map,
            dist_exp_map=dist_exp_map,
            comp_exp_map=comp_exp_map,
            cash_map=cash_map,
            debt_map=debt_map,
            from_center_map=from_center_map,
            to_center_map=to_center_map,
            cash_to_center_map=cash_to_center_map,
        )
        for b in branches
    ]
    rows.sort(key=lambda r: Decimal(r["sales_total"]), reverse=True)
    return {"date_from": str(start), "date_to": str(end), "rows": rows}


def comparison_rows_for_export(payload: dict) -> list[list]:
    header = ["Filial", "Savdo", "Sotuvlar", "Yalpi foyda", "Xarajat", "Sof foyda",
              "Qarzdorlik", "Kassa", "Markazdan tovar", "Markazga tovar",
              "Markazga pul", "Hisob-kitob qoldig'i"]
    body = [
        [r["name"], float(r["sales_total"]), r["sales_count"], float(r["gross_profit"]),
         float(r["expenses"]), float(r["net_profit"]), float(r["outstanding_debt"]),
         float(r["cash_balance"]), float(r["settlement"]["goods_from_center"]),
         float(r["settlement"]["goods_to_center"]), float(r["settlement"]["cash_to_center"]),
         float(r["settlement"]["balance"])]
        for r in payload["rows"]
    ]
    return [header, *body]
