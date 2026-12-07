from __future__ import annotations

import time

from django.db.models import Prefetch, QuerySet
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.models import Product
from apps.clients.models import Client
from apps.core.business_day import business_date
from apps.core.exceptions import BusinessError
from apps.core.formatting import fmt_money
from apps.core.models import SyncLog
from apps.core.response import ok
from apps.core.viewsets import BaseModelViewSet, BaseReadOnlyViewSet
from apps.users.constants import Role

from .models import Debt, DebtPayment, Sale, SaleItem, SaleReturn
from .serializers import (
    BulkSyncSerializer,
    DebtPaymentCreateSerializer,
    DebtPaymentSerializer,
    DebtSerializer,
    SaleCreateSerializer,
    SaleReturnCreateSerializer,
    SaleReturnSerializer,
    SaleSerializer,
)
from .services import (
    ReturnLine,
    SaleLine,
    cancel_sale,
    collect_client_debt_payment,
    collect_debt_payment,
    create_sale,
    create_sale_return,
    process_operations,
    resolve_conflict,
)

_ADMIN = (Role.MANAGER, Role.SUPER_ADMIN)
_READ = (Role.MANAGER, Role.SUPER_ADMIN, Role.ACCOUNTANT, Role.DISTRIBUTOR, Role.WAREHOUSE)
_SALE_MANAGE = (*_ADMIN, Role.ACCOUNTANT)


def _is_self_only(user) -> bool:
    return (
        getattr(user, "role", None) in (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.WAREHOUSE)
        and not user.is_superuser
    )


def _resolve_products(rows: list[dict]) -> dict[str, Product]:
    ids = [r["product"] for r in rows]
    return {
        str(p.id): p
        for p in Product.objects.select_related("unit").filter(id__in=ids)
    }


class SaleViewSet(BaseModelViewSet):
    serializer_class = SaleSerializer
    branch_lookup = "branch"
    http_method_names = ["get", "post", "head", "options"]
    read_roles = _READ
    write_roles = (Role.DISTRIBUTOR, Role.MANAGER, Role.SUPER_ADMIN, Role.WAREHOUSE)
    action_roles = {
        "cancel": _SALE_MANAGE,
        "resolve": _SALE_MANAGE,
        "bulk_sync": (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.WAREHOUSE),
        "my_today": _READ,
    }
    filterset_fields = {
        "distributor": ["exact"],
        "client": ["exact"],
        "status": ["exact"],
        "payment_type": ["exact"],
        "flagged": ["exact"],
        "date": ["gte", "lte"],
    }
    search_fields = ("number", "client__name", "distributor__full_name")
    # Admin jadvalidagi har bir ustun (UI: shared/table)
    ordering_fields = (
        "number", "date", "created_at", "client__name", "distributor__full_name",
        "payment_type", "total_amount", "debt_amount", "status",
    )

    def get_queryset(self) -> QuerySet[Sale]:
        qs = Sale.objects.select_related("distributor", "client", "order").prefetch_related(
            Prefetch("items", queryset=SaleItem.objects.select_related("product"))
        )
        if _is_self_only(self.request.user):
            return qs.filter(distributor=self.request.user)
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return SaleCreateSerializer
        return SaleSerializer

    @extend_schema(request=SaleCreateSerializer, responses=SaleSerializer)
    def create(self, request: Request, *args, **kwargs) -> Response:
        s = SaleCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        products = _resolve_products(data["items"])
        client = Client.objects.filter(pk=data["client"]).first()
        if client is None:
            raise BusinessError(
                message="Mijoz topilmadi.", code="NOT_FOUND", status_code=404
            )
        lines: list[SaleLine] = []
        for row in data["items"]:
            product = products.get(str(row["product"]))
            if product is None:
                raise BusinessError(
                    message=f"Mahsulot topilmadi: {row['product']}",
                    code="NOT_FOUND",
                    status_code=404,
                )
            lines.append(
                SaleLine(
                    product=product,
                    quantity=row["quantity"], price=row["price"],
                    discount_percent=row.get("discount_percent", 0),
                    is_bonus=bool(row.get("is_bonus", False)),
                )
            )
        result = create_sale(
            distributor=request.user,
            client=client,
            payment_type=data["payment_type"],
            lines=lines,
            date=data.get("date"),
            paid_amount=data.get("paid_amount"),
            due_date=data.get("due_date"),
            discount_amount=data.get("discount_amount", 0),
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
            note=data.get("note", ""),
            client_uuid=str(data["client_uuid"]) if data.get("client_uuid") else None,
            device_time=data.get("device_time"),
            strict=True,
            debt_override=request.query_params.get("force") == "true",
        )
        status_code = 200 if result.duplicate else 201
        return ok(SaleSerializer(result.sale).data, status_code=status_code)

    @extend_schema(summary="Sotuvni bekor qilish", request=None)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        sale = cancel_sale(
            self.get_object(), user=request.user,
            reason=request.data.get("reason", ""),
        )
        return ok(SaleSerializer(sale).data)

    @extend_schema(summary="Ziddiyatni hal qilish (accept/reject)")
    @action(detail=True, methods=["post"])
    def resolve(self, request: Request, pk: str | None = None) -> Response:
        accept = bool(request.data.get("accept", False))
        sale = resolve_conflict(self.get_object(), accept=accept, user=request.user)
        return ok(SaleSerializer(sale).data)

    @extend_schema(
        summary="Offline outbox sinxronizatsiyasi (CLAUDE.md 4.2)",
        request=BulkSyncSerializer,
    )
    @action(detail=False, methods=["post"], url_path="bulk-sync")
    def bulk_sync(self, request: Request) -> Response:
        s = BulkSyncSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ops = [
            {
                "type": op["type"],
                "client_uuid": str(op["client_uuid"]),
                "payload": op["payload"],
            }
            for op in s.validated_data["operations"]
        ]
        started = time.monotonic()
        results = process_operations(ops, user=request.user)
        # Sinxronizatsiya jurnali (v5: B6) — offline muammolarini tahlil qilish uchun
        SyncLog.objects.create(
            user=request.user,
            device_id=request.headers.get("X-Device-Id", "")[:128]
            or getattr(request.user, "device_id", ""),
            operations_count=len(results),
            conflicts_count=sum(1 for r in results if r.get("status") == "CONFLICT"),
            errors_count=sum(1 for r in results if r.get("status") == "FAILED"),
            duration_ms=int((time.monotonic() - started) * 1000),
            created_by=request.user,
        )
        return ok({"results": results, "server_time": timezone.now().isoformat()})

    @extend_schema(summary="Bugungi sotuvlarim")
    @action(detail=False, methods=["get"], url_path="my-today")
    def my_today(self, request: Request) -> Response:
        today = business_date()
        qs = self.get_queryset().filter(
            distributor=request.user, date=today
        ).exclude(status="CANCELLED")
        return ok(SaleSerializer(qs, many=True).data)

    @extend_schema(summary="Chek ma'lumoti (WhatsApp/Telegram uchun matn)")
    @action(detail=True, methods=["get"])
    def receipt(self, request: Request, pk: str | None = None) -> Response:
        sale = self.get_object()
        lines = [
            f"{i.product.name} — {i.quantity} × {fmt_money(i.price)}"
            f" = {fmt_money(i.amount)}"
            for i in sale.items.select_related("product")
        ]
        text = (
            f"{sale.number}\n{sale.client.name}\n{sale.date:%d.%m.%Y}\n"
            + "\n".join(lines)
            + f"\n\nJami: {fmt_money(sale.total_amount)}"
            + (f"\nTo'landi: {fmt_money(sale.paid_amount)}" if sale.paid_amount else "")
            + (f"\nQarz: {fmt_money(sale.debt_amount)}" if sale.debt_amount else "")
        )
        return ok({"text": text, "sale": SaleSerializer(sale).data})


class DebtViewSet(BaseReadOnlyViewSet):
    serializer_class = DebtSerializer
    branch_lookup = "client__branch"
    read_roles = (*_READ, Role.ORDER_TAKER)
    filterset_fields = ("client", "status")
    search_fields = ("client__name", "client__phone", "sale__number")
    ordering_fields = ("created_at", "due_date", "remaining")

    def get_queryset(self) -> QuerySet[Debt]:
        from uuid import UUID

        from apps.clients.models import own_clients_q, staff_clients_q
        from apps.users.models import User

        qs = Debt.objects.select_related("client", "sale")
        own = own_clients_q(self.request.user, prefix="client__")
        if own is not None:
            return qs.filter(own)
        staff_id = (self.request.query_params.get("staff") or "").strip()
        if staff_id:
            try:
                UUID(staff_id)
            except ValueError:
                return qs.none()
            staff_user = User.objects.filter(pk=staff_id).first()
            return qs.filter(staff_clients_q(staff_user, prefix="client__")) if staff_user else qs.none()
        return qs

    @extend_schema(summary="Marshrutimdagi qarzdorlar")
    @action(detail=False, methods=["get"], url_path="my")
    def my(self, request: Request) -> Response:
        from apps.clients.models import own_clients_q

        qs = (
            Debt.objects.select_related("client", "sale")
            .filter(
                status__in=["ACTIVE", "PARTIAL", "OVERDUE"],
            )
            .order_by("due_date")
        )
        own = own_clients_q(request.user, prefix="client__")
        if own is not None:
            qs = qs.filter(own)
        return ok(DebtSerializer(qs, many=True).data)

    @extend_schema(summary="Mijozlar bo'yicha umumlashtirilgan qarzlar")
    @action(detail=False, methods=["get"], url_path="by-client")
    def by_client(self, request: Request) -> Response:
        from decimal import Decimal

        from django.db.models import (
            Case,
            CharField,
            Count,
            DecimalField,
            F,
            Min,
            Q,
            Sum,
            Value,
            When,
        )
        from django.db.models.functions import Coalesce, Lower

        qs = self.get_queryset()
        client_id = (request.query_params.get("client") or "").strip()
        if client_id:
            qs = qs.filter(client_id=client_id)
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(client__name__icontains=search)
                | Q(client__phone__icontains=search)
                | Q(sale__number__icontains=search)
            )
        only_open = request.query_params.get("only_open") in ("1", "true", "True")
        status_filter = (request.query_params.get("status") or "").strip()

        zero = Decimal("0")
        money = DecimalField(max_digits=14, decimal_places=2)
        agg_qs = (
            qs.order_by()
            .values("client_id", "client__name", "client__phone")
            .annotate(
                debt_count=Count("id"),
                amount_sum=Coalesce(Sum("amount"), Value(zero), output_field=money),
                paid_sum=Coalesce(Sum("paid_amount"), Value(zero), output_field=money),
                rem_sum=Coalesce(Sum("remaining"), Value(zero), output_field=money),
                open_due=Min("due_date", filter=Q(remaining__gt=0)),
                any_due=Min("due_date"),
                overdue_cnt=Count("id", filter=Q(remaining__gt=0, status="OVERDUE")),
                partial_cnt=Count("id", filter=Q(remaining__gt=0, status="PARTIAL")),
            )
            .annotate(
                due_agg=Coalesce("open_due", "any_due"),
                agg_status=Case(
                    When(rem_sum__lte=0, then=Value("PAID")),
                    When(overdue_cnt__gt=0, then=Value("OVERDUE")),
                    When(Q(partial_cnt__gt=0) | Q(paid_sum__gt=0), then=Value("PARTIAL")),
                    default=Value("ACTIVE"),
                    output_field=CharField(),
                ),
            )
        )
        if only_open:
            agg_qs = agg_qs.filter(rem_sum__gt=0)
        if status_filter:
            agg_qs = agg_qs.filter(agg_status=status_filter)
        agg_qs = agg_qs.order_by(F("due_agg").asc(nulls_last=True), Lower("client__name"))

        page = self.paginate_queryset(agg_qs)
        target = page if page is not None else list(agg_qs)

        cids = [r["client_id"] for r in target]
        primary_map: dict = {}
        if cids:
            for cid, did in (
                qs.filter(client_id__in=cids, remaining__gt=0)
                .order_by("due_date", "created_at")
                .values_list("client_id", "id")
            ):
                primary_map.setdefault(cid, str(did))

        status_labels = {
            "OVERDUE": "Muddati o'tgan",
            "PARTIAL": "Qisman",
            "ACTIVE": "Faol",
            "PAID": "To'langan",
        }
        rows = [
            {
                "client": str(r["client_id"]),
                "client_name": r["client__name"],
                "client_phone": r["client__phone"] or "",
                "debt_count": r["debt_count"],
                "amount": f"{r['amount_sum']:.2f}",
                "paid_amount": f"{r['paid_sum']:.2f}",
                "remaining": f"{r['rem_sum']:.2f}",
                "due_date": r["due_agg"].isoformat() if r["due_agg"] else None,
                "status": r["agg_status"],
                "status_display": status_labels[r["agg_status"]],
                "primary_debt_id": primary_map.get(r["client_id"]),
            }
            for r in target
        ]
        if page is not None:
            return self.get_paginated_response(rows)
        return ok(rows)


class DebtPaymentViewSet(BaseModelViewSet):
    serializer_class = DebtPaymentSerializer
    branch_lookup = "debt__client__branch"
    http_method_names = ["get", "post", "head", "options"]
    read_roles = (*_READ, Role.ORDER_TAKER)
    write_roles = (
        Role.DISTRIBUTOR,
        Role.ORDER_TAKER,
        Role.WAREHOUSE,
        Role.MANAGER,
        Role.SUPER_ADMIN,
        Role.ACCOUNTANT,
    )
    filterset_fields = ("debt", "payment_type")
    search_fields = ("debt__client__name", "debt__client__phone")
    ordering_fields = ("date", "created_at")
    action_roles = {
        "cancel": (Role.SUPER_ADMIN,),
    }

    def get_queryset(self) -> QuerySet[DebtPayment]:
        from uuid import UUID

        from apps.clients.models import staff_clients_q
        from apps.users.models import User

        qs = DebtPayment.objects.select_related("debt__client", "collected_by")
        if _is_self_only(self.request.user):
            return qs.filter(collected_by=self.request.user)
        staff_id = (self.request.query_params.get("staff") or "").strip()
        if staff_id:
            try:
                UUID(staff_id)
            except ValueError:
                return qs.none()
            staff_user = User.objects.filter(pk=staff_id).first()
            return (
                qs.filter(staff_clients_q(staff_user, prefix="debt__client__"))
                if staff_user
                else qs.none()
            )
        return qs

    @extend_schema(request=DebtPaymentCreateSerializer, responses=DebtPaymentSerializer)
    def create(self, request: Request, *args, **kwargs) -> Response:
        s = DebtPaymentCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        common = dict(
            amount=data["amount"],
            collected_by=request.user,
            payment_type=data["payment_type"],
            date=data.get("date"),
            client_uuid=(
                str(data["client_uuid"]) if data.get("client_uuid") else None
            ),
            device_time=data.get("device_time"),
            note=data.get("note", ""),
        )
        if data.get("debt"):
            res = collect_debt_payment(debt=Debt.objects.get(pk=data["debt"]), **common)
        else:
            from apps.clients.models import Client

            res = collect_client_debt_payment(
                client=Client.objects.get(pk=data["client"]), **common
            )
        code = 200 if res.duplicate else 201
        return ok(DebtPaymentSerializer(res.payment).data, status_code=code)

    @extend_schema(summary="Qarz to'lovini bekor qilish (faqat SuperAdmin, 24 soat ichida)",
                   responses=DebtPaymentSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        from .services.debt import cancel_debt_payment

        payment = self.get_object()
        cancelled = cancel_debt_payment(
            payment,
            user=request.user,
            reason=str(request.data.get("reason") or ""),
        )
        return ok(DebtPaymentSerializer(cancelled).data)


class SaleReturnViewSet(BaseModelViewSet):
    serializer_class = SaleReturnSerializer
    branch_lookup = "branch"
    http_method_names = ["get", "post", "head", "options"]
    read_roles = _READ
    write_roles = (Role.DISTRIBUTOR, Role.WAREHOUSE, Role.MANAGER, Role.SUPER_ADMIN)
    filterset_fields = ("distributor", "client", "reason")
    ordering_fields = ("date", "created_at")

    def get_queryset(self) -> QuerySet[SaleReturn]:
        qs = SaleReturn.objects.select_related("distributor", "client", "sale").prefetch_related(
            "items__product"
        )
        if _is_self_only(self.request.user):
            return qs.filter(distributor=self.request.user)
        return qs

    @extend_schema(request=SaleReturnCreateSerializer, responses=SaleReturnSerializer)
    def create(self, request: Request, *args, **kwargs) -> Response:
        s = SaleReturnCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        products = _resolve_products(data["items"])
        client = Client.objects.get(pk=data["client"])
        sale = None
        if data.get("sale"):
            sale = Sale.objects.filter(pk=data["sale"]).first()
        lines = [
            ReturnLine(
                product=products[str(row["product"])],
                quantity=row["quantity"], price=row["price"],
            )
            for row in data["items"]
        ]
        res = create_sale_return(
            distributor=request.user, client=client, reason=data["reason"],
            lines=lines, sale=sale, restock=data["restock"],
            date=data.get("date"), note=data.get("note", ""),
            client_uuid=str(data["client_uuid"]) if data.get("client_uuid") else None,
        )
        code = 200 if res.duplicate else 201
        return ok(SaleReturnSerializer(res.sale_return).data, status_code=code)
