from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.models import Product
from apps.clients.models import Client
from apps.core.branch import ensure_same_branch, scope_queryset, staff_branch
from apps.core.exceptions import BusinessError
from apps.core.permissions import is_order_taker
from apps.core.response import ok
from apps.core.viewsets import BaseModelViewSet
from apps.users.constants import Role
from apps.warehouse.models import Warehouse

from .constants import OrderStatus
from .models import Order, OrderItem
from .serializers import (
    LoadingFromOrdersSerializer,
    OrderCancelSerializer,
    OrderCreateSerializer,
    OrderFulfillSerializer,
    OrderSerializer,
)
from .services import (
    FulfillLine,
    OrderLine,
    approve_order,
    build_loading_from_orders,
    cancel_order,
    create_order,
    fulfill_order,
    place_order,
)

User = get_user_model()

_ADMIN = (Role.MANAGER, Role.SUPER_ADMIN)
_WAREHOUSE = (Role.WAREHOUSE, Role.MANAGER, Role.SUPER_ADMIN)
_READ = (Role.MANAGER, Role.SUPER_ADMIN, Role.ACCOUNTANT, Role.WAREHOUSE,
         Role.DISTRIBUTOR, Role.ORDER_TAKER)
_WRITE = (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.MANAGER, Role.SUPER_ADMIN, Role.WAREHOUSE)


def _is_distributor(user) -> bool:
    return getattr(user, "role", None) == Role.DISTRIBUTOR and not user.is_superuser


def _is_field_staff(user) -> bool:
    """O'z nomidan ishlaydigan xodim — `taken_by`/`distributor` o'ziga majburlanadi."""
    return (
        _is_distributor(user)
        or is_order_taker(user)
        or (getattr(user, "role", None) == Role.WAREHOUSE and not getattr(user, "is_superuser", False))
    )


class OrderViewSet(BaseModelViewSet):
    serializer_class = OrderSerializer
    branch_lookup = "client__branch"
    http_method_names = ["get", "post", "head", "options"]
    read_roles = _READ
    write_roles = _WRITE
    action_roles = {
        "approve": _ADMIN,
        "cancel": (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.WAREHOUSE, *_ADMIN),
        "build_loading": _WAREHOUSE,
        "for_loading": _WAREHOUSE,
        # Yetkazish (Sale yaratadi) — tarqatuvchi, omborchi va admin
        "fulfill": (Role.DISTRIBUTOR, Role.WAREHOUSE, *_ADMIN),
        "give_on_debt": (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.WAREHOUSE, *_ADMIN, Role.ACCOUNTANT),
        "my_to_take": (Role.DISTRIBUTOR, Role.ORDER_TAKER, Role.WAREHOUSE, *_ADMIN),
        "my_to_deliver": (Role.DISTRIBUTOR, Role.WAREHOUSE, *_ADMIN),
    }
    filterset_fields = ("status", "client", "taken_by", "assigned_to", "date")
    search_fields = ("number", "client__name")
    ordering_fields = ("date", "created_at", "total_amount")

    def get_queryset(self) -> QuerySet[Order]:
        qs = Order.objects.select_related(
            "client", "taken_by", "assigned_to", "loading"
        ).prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("product", "product__unit"))
        )
        if _is_distributor(self.request.user):
            return qs.filter(
                Q(taken_by=self.request.user) | Q(assigned_to=self.request.user)
            )
        if is_order_taker(self.request.user):
            return qs.filter(taken_by=self.request.user)
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return OrderCreateSerializer
        return OrderSerializer

    @extend_schema(request=OrderCreateSerializer, responses=OrderSerializer)
    def create(self, request: Request, *args, **kwargs) -> Response:
        s = OrderCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data

        if not request.user.has_app_permission("can_take_orders"):
            raise BusinessError(
                message="Sizda buyurtma olish huquqi yo'q.",
                code="ORDER_TAKING_FORBIDDEN",
                status_code=403,
            )

        client = Client.objects.select_related("route").filter(pk=data["client"]).first()
        if client is None:
            raise BusinessError(
                message="Mijoz topilmadi.", code="NOT_FOUND", status_code=404
            )
        # Zakaz oluvchi va tarqatuvchi faqat o'z mijozi/marshruti uchun buyurtma oladi
        from apps.clients.models import is_client_off_route
        from apps.sales.services.sale import ensure_client_in_scope

        ensure_client_in_scope(request.user, client)
        if is_client_off_route(
            request.user, client, require_owner_if_unassigned=is_order_taker(request.user)
        ):
            raise BusinessError(
                message=f"«{client.name}» sizning mijozingiz yoki marshrutingizda emas.",
                code="CLIENT_NOT_ON_ROUTE",
                details={"client_id": str(client.id)},
            )
        taken_by = request.user
        if data.get("taken_by") and not _is_field_staff(request.user):
            taken_by = User.objects.filter(pk=data["taken_by"]).first()
            if taken_by is None:
                raise BusinessError(
                    message="Xodim topilmadi.", code="NOT_FOUND", status_code=404
                )

        products = {
            str(p.id): p
            for p in Product.objects.select_related("unit").filter(
                id__in=[r["product"] for r in data["items"]]
            )
        }
        lines: list[OrderLine] = []
        for row in data["items"]:
            product = products.get(str(row["product"]))
            if product is None:
                raise BusinessError(
                    message=f"Mahsulot topilmadi: {row['product']}",
                    code="NOT_FOUND",
                    status_code=404,
                )
            lines.append(
                OrderLine(
                    product=product,
                    quantity=row["quantity"], price=row["price"],
                    is_bonus=bool(row.get("is_bonus", False)),
                )
            )
        result = create_order(
            client=client,
            taken_by=taken_by,
            lines=lines,
            date=data.get("date"),
            payment_intent=data.get("payment_intent", ""),
            desired_date=data.get("desired_date"),
            note=data.get("note", ""),
            place=data.get("place", False),
            client_uuid=str(data["client_uuid"]) if data.get("client_uuid") else None,
            device_time=data.get("device_time"),
            user=request.user,
        )
        return ok(
            OrderSerializer(result.order).data,
            status_code=200 if result.duplicate else 201,
        )

    @extend_schema(summary="Buyurtmani berish (DRAFT → PLACED)", request=None)
    @action(detail=True, methods=["post"])
    def place(self, request: Request, pk: str | None = None) -> Response:
        order = self.get_object()
        if _is_field_staff(request.user) and order.taken_by_id != request.user.id:
            raise BusinessError(
                message="Faqat o'zingiz olgan buyurtmani yubora olasiz.",
                code="NOT_YOUR_ORDER",
                status_code=403,
            )
        return ok(OrderSerializer(place_order(order, user=request.user)).data)

    @extend_schema(summary="Buyurtmani tasdiqlash", request=None)
    @action(detail=True, methods=["post"])
    def approve(self, request: Request, pk: str | None = None) -> Response:
        return ok(OrderSerializer(approve_order(self.get_object(),
                                                user=request.user)).data)

    @extend_schema(summary="Buyurtmani bekor qilish", request=OrderCancelSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        order = self.get_object()
        user = request.user
        if _is_field_staff(user):
            if order.taken_by_id != user.id and order.assigned_to_id != user.id:
                raise BusinessError(
                    message="Faqat o'zingiz olgan buyurtmani bekor qila olasiz.",
                    code="NOT_YOUR_ORDER",
                    status_code=403,
                )
            allowed_statuses = (
                (OrderStatus.DRAFT, OrderStatus.PLACED, OrderStatus.APPROVED, OrderStatus.LOADED)
                if user.role == Role.DISTRIBUTOR
                else (OrderStatus.DRAFT, OrderStatus.PLACED)
            )
            if order.status not in allowed_statuses:
                raise BusinessError(
                    message="Bu holatdagi buyurtmani bekor qilish mumkin emas.",
                    code="ORDER_CANNOT_BE_CANCELLED",
                    status_code=400,
                )
        s = OrderCancelSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        order = cancel_order(
            order, user=request.user,
            reason=s.validated_data.get("reason", ""),
        )
        return ok(OrderSerializer(order).data)

    @extend_schema(summary="Buyurtmani mijozga qarzga berish (qarziga qo'shish)")
    @action(detail=True, methods=["post"], url_path="give-on-debt")
    def give_on_debt(self, request: Request, pk: str | None = None) -> Response:
        from .services.order import give_order_on_debt

        order = self.get_object()
        order = give_order_on_debt(order, user=request.user)
        return ok(OrderSerializer(order).data)

    @extend_schema(summary="Buyurtmani yetkazish → Sale yaratish",
                   request=OrderFulfillSerializer)
    @action(detail=True, methods=["post"])
    def fulfill(self, request: Request, pk: str | None = None) -> Response:
        from apps.sales.serializers import SaleSerializer

        s = OrderFulfillSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        order = self.get_object()

        by_id = {str(it.id): it for it in order.items.all()}
        fulfill_lines: list[FulfillLine] = []
        for row in data["lines"]:
            item = by_id.get(str(row["item"]))
            if item is None:
                raise BusinessError(
                    message="Buyurtma qatori topilmadi.",
                    code="ORDER_LINE_NOT_FOUND",
                )
            fulfill_lines.append(
                FulfillLine(
                    item=item,
                    delivered_quantity=row["delivered_quantity"],
                    price=row.get("price"),
                )
            )
        # `distributor` override faqat admin/managerga ruxsat etiladi. Tarqatuvchi
        # o'zgacha `distributor` yuborsa — e'tiborsiz qoldiriladi va o'ziga majburlanadi
        # (create() dagi `taken_by` bilan bir xil himoya): aks holda bir tarqatuvchi
        # boshqasining qoldig'i/hamyoni/qarzini manipulyatsiya qila oladi.
        distributor = None
        if data.get("distributor") and not _is_field_staff(request.user):
            distributor = User.objects.get(pk=data["distributor"])
        elif _is_field_staff(request.user):
            distributor = request.user

        result = fulfill_order(
            order,
            fulfill_lines,
            distributor=distributor,
            payment_type=data.get("payment_type") or None,
            paid_amount=data.get("paid_amount"),
            due_date=data.get("due_date"),
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
            note=data.get("note", ""),
            client_uuid=str(data["client_uuid"]) if data.get("client_uuid") else None,
            device_time=data.get("device_time"),
            user=request.user,
        )
        return ok(
            {"sale": SaleSerializer(result.sale).data,
             "order": OrderSerializer(Order.objects.get(pk=order.pk)).data},
            status_code=200 if result.duplicate else 201,
        )

    @extend_schema(summary="Bugun men olgan buyurtmalar", request=None)
    @action(detail=False, methods=["get"], url_path="my-to-take")
    def my_to_take(self, request: Request) -> Response:
        qs = self.get_queryset().filter(taken_by=request.user)
        return ok(OrderSerializer(qs, many=True).data)

    @extend_schema(summary="Menga biriktirilgan yetkaziladigan buyurtmalar",
                   request=None)
    @action(detail=False, methods=["get"], url_path="my-to-deliver")
    def my_to_deliver(self, request: Request) -> Response:
        qs = self.get_queryset().filter(
            assigned_to=request.user,
            status__in=[OrderStatus.APPROVED, OrderStatus.LOADED],
        )
        return ok(OrderSerializer(qs, many=True).data)

    @extend_schema(summary="Yuklamaga yig'ish uchun tasdiqlangan buyurtmalar",
                   request=None)
    @action(detail=False, methods=["get"], url_path="for-loading")
    def for_loading(self, request: Request) -> Response:
        qs = (
            Order.objects.select_related("client", "taken_by", "assigned_to", "loading")
            .prefetch_related("items__product__unit")
            .filter(status=OrderStatus.APPROVED)
        )
        # filial xodimi faqat o'z filiali buyurtmalarini ko'radi (audit SEC-113)
        qs = scope_queryset(qs, request.user, "client__branch")
        return ok(OrderSerializer(qs, many=True).data)

    @extend_schema(summary="Tanlangan buyurtmalardan yuklama yig'ish",
                   request=LoadingFromOrdersSerializer)
    @action(detail=False, methods=["post"], url_path="build-loading")
    def build_loading(self, request: Request) -> Response:
        from apps.warehouse.serializers import LoadingSerializer

        s = LoadingFromOrdersSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        orders = list(
            scope_queryset(
                Order.objects.filter(id__in=data["order_ids"]),
                request.user, "client__branch",
            ).select_related("client")
        )
        distributor = User.objects.filter(pk=data["distributor"]).first()
        if distributor is None:
            raise BusinessError(
                message="Xodim topilmadi.", code="NOT_FOUND", status_code=404
            )
        wh_ids: list = []
        for wid in [data.get("warehouse"), *(data.get("warehouses") or [])]:
            if wid and wid not in wh_ids:
                wh_ids.append(wid)
        for alloc in data.get("allocations") or []:
            wid = alloc["warehouse"]
            if wid not in wh_ids:
                wh_ids.append(wid)
        wh_map = {w.pk: w for w in Warehouse.objects.filter(pk__in=wh_ids)}
        if len(wh_map) != len(wh_ids):
            raise BusinessError(
                message="Tanlangan ombor topilmadi.", code="NOT_FOUND", status_code=404
            )
        wh_list = [wh_map[wid] for wid in wh_ids]
        branch = staff_branch(distributor)
        ensure_same_branch(request.user, branch.pk if branch else None, "distributor")
        for wh in wh_list:
            ensure_same_branch(
                request.user, wh.pk if wh.is_branch else None, "warehouse"
            )
        allocations = [
            {
                "product_id": a["product"],
                "warehouse": wh_map[a["warehouse"]],
                "quantity": a["quantity"],
            }
            for a in (data.get("allocations") or [])
        ]
        loading = build_loading_from_orders(
            distributor=distributor,
            warehouse=wh_map.get(data.get("warehouse")) if data.get("warehouse") else wh_list[0],
            warehouses=wh_list,
            allocations=allocations or None,
            orders=orders,
            date=data.get("date"),
            user=request.user,
        )
        return ok(LoadingSerializer(loading).data, status_code=201)
