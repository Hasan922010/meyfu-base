from __future__ import annotations

import io
from decimal import Decimal

from django.db import transaction
from django.db.models import (
    Case,
    CharField,
    DecimalField,
    F,
    Q,
    QuerySet,
    Sum,
    Value,
    When,
)
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import diff_fields, write_audit
from apps.core.branch import branch_scope, ensure_same_branch, scope_queryset, user_branch
from apps.core.exceptions import BusinessError
from apps.core.models import AuditLog
from apps.core.permissions import RolePermission
from apps.core.response import ok
from apps.core.viewsets import BaseModelViewSet
from apps.reports.export import _safe_cell, rows_to_xlsx
from apps.users.constants import Role
from apps.warehouse.constants import MovementType
from apps.warehouse.services import apply_movement
from apps.warehouse.services.stock import sync_product_warehouse_stock

from .filters import ProductFilter
from .models import (
    BranchPrice,
    Brand,
    Category,
    Product,
    ProductImage,
    ProductPrice,
    Unit,
)
from .pricing import PRICE_FIELDS, branch_price_map
from .serializers import (
    BranchPriceSerializer,
    BrandSerializer,
    CategorySerializer,
    ProductAssignWarehouseResultSerializer,
    ProductAssignWarehouseSerializer,
    ProductBulkResultSerializer,
    ProductBulkSerializer,
    ProductImagePatchSerializer,
    ProductImageSerializer,
    ProductImageUploadSerializer,
    ProductLiteSerializer,
    ProductPriceSerializer,
    ProductSerializer,
    UnitSerializer,
)
from .services import (
    add_product_images,
    delete_product_image,
    reorder_product_images,
    set_primary_image,
)
from .services.product_import import TEMPLATE_HEADER, import_products

_CATALOG_WRITE = (Role.MANAGER, Role.SUPER_ADMIN)
_XLSX_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class CategoryViewSet(BaseModelViewSet):
    queryset = Category.objects.select_related("parent").all()
    serializer_class = CategorySerializer
    write_roles = _CATALOG_WRITE
    central_only_write = True  # katalog va narx — faqat markaz (filial o'qiydi)
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")


class BrandViewSet(BaseModelViewSet):
    queryset = Brand.objects.all()
    serializer_class = BrandSerializer
    write_roles = _CATALOG_WRITE
    central_only_write = True  # katalog va narx — faqat markaz (filial o'qiydi)
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")


class UnitViewSet(BaseModelViewSet):
    queryset = Unit.objects.all()
    serializer_class = UnitSerializer
    write_roles = _CATALOG_WRITE
    central_only_write = True  # katalog va narx — faqat markaz (filial o'qiydi)
    search_fields = ("name", "short_name")


class ProductViewSet(BaseModelViewSet):
    queryset = Product.objects.select_related(
        "category", "brand", "unit", "warehouse", "bonus_product"
    )
    serializer_class = ProductSerializer
    write_roles = _CATALOG_WRITE
    central_only_write = True  # katalog va narx — faqat markaz (filial o'qiydi)
    filterset_class = ProductFilter
    search_fields = (
        "name",
        "sku",
        "barcode",
        "category__name",
        "brand__name",
    )
    # Admin jadvalidagi har bir ustun (UI: shared/table)
    ordering_fields = (
        "name", "sku", "category__name", "warehouse__name",
        "cost_price", "retail_price", "wholesale_price", "min_price",
        "is_active", "created_at", "available_stock", "updated_at",
    )

    def filter_queryset(self, queryset):
        search_val = (
            self.request.query_params.get("search")
            or self.request.query_params.get("q")
        )
        if search_val:
            val = search_val.strip()
            apostrophes = ("\u2018", "\u2019", "`", "'")
            clean = val
            for a in apostrophes:
                clean = clean.replace(a, "'")
            variants = {clean, clean.replace("'", "\u2018"), clean.replace("'", "\u2019")}
            q_filter = Q()
            for var in variants:
                q_filter |= (
                    Q(name__icontains=var)
                    | Q(sku__icontains=var)
                    | Q(barcode__icontains=var)
                    | Q(category__name__icontains=var)
                    | Q(brand__name__icontains=var)
                )
            queryset = queryset.filter(q_filter)

        original_backends = self.filter_backends
        if search_val:
            self.filter_backends = [
                b for b in original_backends if getattr(b, "__name__", "") != "SearchFilter"
            ]
        try:
            return super().filter_queryset(queryset)
        finally:
            self.filter_backends = original_backends
    action_roles = {
        "images": _CATALOG_WRITE,
        "image_detail": _CATALOG_WRITE,
        "bulk": _CATALOG_WRITE,
        "assign_warehouse": (*_CATALOG_WRITE, Role.WAREHOUSE),
        "export": (*_CATALOG_WRITE, Role.ACCOUNTANT),
        "import_excel": _CATALOG_WRITE,
        "import_template": _CATALOG_WRITE,
    }

    def get_queryset(self):
        branch = user_branch(self.request.user)
        stock_q = Q(stocks__is_deleted=False)
        if branch is not None:
            stock_q &= Q(stocks__warehouse=branch)
        return super().get_queryset().annotate(
            total_stock=Sum(
                "stocks__quantity", filter=stock_q,
                default=Value(0), output_field=DecimalField(max_digits=14, decimal_places=3),
            ),
            reserved_stock=Sum(
                "stocks__reserved_quantity", filter=stock_q,
                default=Value(0), output_field=DecimalField(max_digits=14, decimal_places=3),
            ),
        ).annotate(
            available_stock=F("total_stock") - F("reserved_stock"),
        ).annotate(
            stock_status=Case(
                When(available_stock__lte=0, then=Value("out")),
                When(available_stock__lte=F("min_stock_alert"), then=Value("low")),
                default=Value("ok"),
                output_field=CharField(max_length=3),
            )
        ).prefetch_related("images").order_by("name", "id")
    def get_serializer_context(self) -> dict:
        # Filial xodimi — o'z filiali narxini ko'radi (v5: A7)
        context = super().get_serializer_context()
        context["branch_price_map"] = branch_price_map(user_branch(self.request.user))
        return context

    @transaction.atomic
    def perform_create(self, serializer: ProductSerializer) -> None:
        stock_warehouse = serializer.validated_data.pop("initial_stock_warehouse", None)
        stock_quantity = serializer.validated_data.pop("initial_stock_quantity", None)
        product = serializer.save(created_by=self.request.user)
        if stock_warehouse and stock_quantity:
            apply_movement(
                warehouse=stock_warehouse,
                product=product,
                quantity=stock_quantity,
                movement_type=MovementType.OPENING_BALANCE,
                user=self.request.user,
                note="Mahsulot yaratilganda boshlang'ich qoldiq",
            )

    @transaction.atomic
    def perform_update(self, serializer: ProductSerializer) -> None:
        # CLAUDE.md 5.3 / 6: narx o'zgarishi — AuditLog + ProductPrice tarixi (BE-104)
        old_warehouse_id = serializer.instance.warehouse_id
        changes = diff_fields(
            serializer.instance, Product.PRICE_FIELDS, serializer.validated_data
        )
        product = serializer.save()
        if product.warehouse_id and product.warehouse_id != old_warehouse_id:
            sync_product_warehouse_stock(
                product=product,
                target_warehouse=product.warehouse,
                user=self.request.user,
            )
        if not changes:
            return
        ProductPrice.objects.create(
            product=product,
            cost_price=product.cost_price,
            wholesale_price=product.wholesale_price,
            retail_price=product.retail_price,
            min_price=product.min_price,
            effective_from=timezone.now(),
            reason="Qo'lda o'zgartirildi",
            created_by=self.request.user,
        )
        write_audit(self.request, "product.price_changed", product, changes)

    def perform_destroy(self, instance: Product) -> None:
        write_audit(self.request, "product.deleted", instance,
                    {"sku": instance.sku, "name": instance.name})
        super().perform_destroy(instance)

    @extend_schema(summary="Mahsulot rasmlari (galereya) — yuklash",
                   request=ProductImageUploadSerializer,
                   responses=ProductImageSerializer(many=True))
    @action(detail=True, methods=["post"], url_path="images",
            parser_classes=[MultiPartParser, FormParser])
    def images(self, request: Request, pk: str | None = None) -> Response:
        product = self.get_object()
        uploads = request.FILES.getlist("images") or request.FILES.getlist("image")
        if not uploads:
            s = ProductImageUploadSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            uploads = s.validated_data["images"]
        created = add_product_images(product, list(uploads), user=request.user)
        return ok(
            ProductImageSerializer(
                created, many=True, context=self.get_serializer_context()
            ).data,
            status_code=201,
        )

    @extend_schema(
        summary="Bitta rasmni o'zgartirish / o'chirish",
        request=ProductImagePatchSerializer,
        parameters=[
            OpenApiParameter(
                name="img_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                description="Rasm UUID identifikatori",
            )
        ],
    )
    @action(detail=True, methods=["patch", "delete"],
            url_path=r"images/(?P<img_id>[^/.]+)")
    def image_detail(
        self, request: Request, pk: str | None = None, img_id: str | None = None
    ) -> Response:
        product = self.get_object()
        image = ProductImage.objects.filter(product=product, pk=img_id).first()
        if image is None:
            from apps.core.exceptions import BusinessError

            raise BusinessError(message="Rasm topilmadi.", code="NOT_FOUND",
                                status_code=404)
        if request.method == "DELETE":
            delete_product_image(image, user=request.user)
            return ok({"deleted": str(img_id)})

        s = ProductImagePatchSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        if "sort_order" in data:
            image = reorder_product_images(image, data["sort_order"],
                                           user=request.user)
        if data.get("is_primary"):
            image = set_primary_image(image, user=request.user)
        return ok(
            ProductImageSerializer(
                image, context=self.get_serializer_context()
            ).data
        )

    @extend_schema(
        summary="Mahsulotlar ustida ommaviy amal",
        request=ProductBulkSerializer,
        responses={200: ProductBulkResultSerializer},
    )
    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk(self, request: Request) -> Response:
        serializer = ProductBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data["ids"]
        action_name = serializer.validated_data["action"]
        qs = Product.all_objects.filter(id__in=ids)
        found = set(qs.values_list("id", flat=True))
        missing = [value for value in ids if value not in found]
        errors = []
        if action_name in ("delete", "soft-delete"):
            updated = qs.filter(is_deleted=False).update(
                is_deleted=True, updated_at=timezone.now()
            )
        else:
            updated = qs.filter(is_deleted=False).update(
                is_active=(action_name == "activate"), updated_at=timezone.now()
            )
        result = {
            "action": action_name,
            "requested": len(ids),
            "updated": updated,
            "missing_ids": missing,
            "errors": errors,
        }
        return ok(ProductBulkResultSerializer(result).data)

    @extend_schema(
        summary="Mahsulotlarni ombor bo'yicha ajratish",
        request=ProductAssignWarehouseSerializer,
        responses={200: ProductAssignWarehouseResultSerializer},
    )
    @action(detail=False, methods=["post"], url_path="assign-warehouse")
    @transaction.atomic
    def assign_warehouse(self, request: Request) -> Response:
        serializer = ProductAssignWarehouseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data["ids"]
        warehouse = serializer.validated_data["warehouse"]
        products = list(Product.objects.filter(id__in=ids))
        updated = Product.objects.filter(id__in=ids).update(
            warehouse=warehouse,
            updated_at=timezone.now(),
        )
        if warehouse is not None:
            for p in products:
                sync_product_warehouse_stock(
                    product=p, target_warehouse=warehouse, user=request.user
                )
        write_audit(
            request,
            "product.assign_warehouse",
            warehouse or request.user,
            {
                "warehouse_id": str(warehouse.id) if warehouse else None,
                "warehouse_name": warehouse.name if warehouse else None,
                "requested": len(ids),
                "updated": updated,
            },
        )
        result = {
            "warehouse": warehouse.id if warehouse else None,
            "warehouse_name": warehouse.name if warehouse else None,
            "requested": len(ids),
            "updated": updated,
        }
        return ok(ProductAssignWarehouseResultSerializer(result).data)

    @extend_schema(
        summary="Mahsulotlar ro'yxatini XLSX eksport qilish",
        responses={200: OpenApiResponse(
            response=OpenApiTypes.BINARY, description="Excel (.xlsx) fayl."
        )},
    )
    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request: Request) -> HttpResponse:
        queryset = self.filter_queryset(self.get_queryset())
        if not request.query_params.get("ordering"):
            queryset = queryset.order_by("category__name", "name")

        headers = [
            "№", "Kategoriya", "Mahsulot nomi", "SKU", "Shtrix-kod", "Brend", "Holat",
            "Tannarx", "Jami qoldiq", "Mavjud qoldiq", "Zaxira holati", "Ombor",
        ]
        stock_labels = {"ok": "Yetarli", "low": "Kam", "out": "Tugagan"}
        rows: list[list[object]] = [headers]
        for idx, product in enumerate(queryset.iterator(chunk_size=500), start=1):
            rows.append([
                idx,
                _safe_cell(product.category.name),
                _safe_cell(product.name),
                _safe_cell(product.sku),
                _safe_cell(product.barcode),
                _safe_cell(product.brand.name if product.brand_id else ""),
                "Faol" if product.is_active else "Nofaol",
                float(product.cost_price),
                float(product.total_stock),
                float(product.available_stock),
                stock_labels.get(product.stock_status, _safe_cell(product.stock_status)),
                _safe_cell(product.warehouse.name if product.warehouse_id else ""),
            ])

        wb = Workbook()
        ws = wb.active
        ws.title = "Mahsulotlar"
        ws.freeze_panes = "A2"

        header_fill = PatternFill("solid", fgColor="1E293B")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        zebra_fill = PatternFill("solid", fgColor="F8FAFC")
        thin_side = Side(style="thin", color="E2E8F0")
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        for r_idx, row in enumerate(rows, start=1):
            is_header = r_idx == 1
            if is_header:
                ws.row_dimensions[r_idx].height = 24
            for c_idx, val in enumerate(row, start=1):
                cell = ws.cell(row=r_idx, column=c_idx, value=val)
                cell.border = cell_border
                if is_header:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = Alignment(
                        horizontal="right" if 8 <= c_idx <= 10 else "left",
                        vertical="center",
                    )
                else:
                    if r_idx % 2 == 1:
                        cell.fill = zebra_fill
                    if 8 <= c_idx <= 10:
                        cell.number_format = "#,##0"
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                    elif c_idx in (1, 7, 11):
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    else:
                        cell.alignment = Alignment(horizontal="left", vertical="center")

        for c_idx in range(1, len(headers) + 1):
            width = max((len(str(row[c_idx - 1])) for row in rows), default=8)
            ws.column_dimensions[get_column_letter(c_idx)].width = min(width + 4, 42)
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows)}"

        buf = io.BytesIO()
        wb.save(buf)
        response = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="mahsulotlar.xlsx"'
        return response

    @extend_schema(summary="Mahsulot omborlardagi qoldig'i")
    @action(detail=True, methods=["get"])
    def stock(self, request: Request, pk: str | None = None) -> Response:
        product = self.get_object()
        rows = list(
            scope_queryset(
                product.stocks.select_related("warehouse")
                .filter(
                    Q(warehouse__is_branch=True)
                    | Q(product__warehouse__isnull=True)
                    | Q(product__warehouse_id=F("warehouse_id"))
                )
                .exclude(quantity=0, reserved_quantity=0),
                request.user,
                "warehouse",
            )
        )
        data = [
            {
                "warehouse_id": str(s.warehouse_id),
                "warehouse_name": s.warehouse.name,
                "quantity": str(s.quantity),
                "reserved_quantity": str(s.reserved_quantity),
                "available_quantity": str(s.available_quantity),
            }
            for s in rows
        ]
        total = sum((s.quantity for s in rows), Decimal("0"))
        return ok(
            {
                "product_id": str(product.id),
                "total": str(total),
                "by_warehouse": data,
            }
        )

    @extend_schema(
        summary="Tez qidiruv (nomi / SKU / barcode)",
        parameters=[OpenApiParameter("q", str, required=True)],
    )
    @action(detail=False, methods=["get"])
    def search(self, request: Request) -> Response:
        q = request.query_params.get("q", "").strip()
        qs: QuerySet[Product] = self.get_queryset().filter(is_active=True)
        if q:
            from django.db.models import Q

            qs = qs.filter(
                Q(name__icontains=q) | Q(sku__icontains=q) | Q(barcode__iexact=q)
            )
        qs = qs[:20]
        data = ProductSerializer(
            qs, many=True, context=self.get_serializer_context()
        ).data
        return ok(data)

    @extend_schema(
        summary="Mahsulot narx tarixi",
        responses=ProductPriceSerializer(many=True),
    )
    @action(detail=True, methods=["get"], url_path="price-history")
    def price_history(self, request: Request, pk: str | None = None) -> Response:
        product = self.get_object()
        return ok(
            ProductPriceSerializer(product.price_history.all(), many=True).data
        )

    @extend_schema(
        summary="Mahsulotlarni Excel'dan import (v5: B1)",
        request={"multipart/form-data": {
            "type": "object",
            "properties": {"file": {"type": "string", "format": "binary"},
                           "dry_run": {"type": "boolean"}},
        }},
        responses={200: dict},
    )
    @action(detail=False, methods=["post"], url_path="import",
            parser_classes=[MultiPartParser, FormParser])
    def import_excel(self, request: Request) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise BusinessError(message="Excel faylni tanlang.", code="FILE_REQUIRED")
        dry_run = str(request.data.get("dry_run", "true")).lower() in ("1", "true", "yes")
        report = import_products(upload, user=request.user, dry_run=dry_run)
        return ok(report.as_dict())

    @extend_schema(summary="Import uchun Excel shablon", responses={200: bytes})
    @action(detail=False, methods=["get"], url_path="import-template")
    def import_template(self, request: Request) -> HttpResponse:
        sample = [
            "Ariel 3 kg",          # nomi
            "ARL-3",               # artikul
            "",                    # shtrix-kod
            "Kir yuvish kukuni",   # kategoriya
            "dona",                # birlik
            "Ariel",               # brend
            95000,                 # tannarx
            "yo'q",                # farqni kuzatish
            1,                     # zakaz komissiyasi (%)
            2,                     # tarqatish komissiyasi (%)
            "ha",                  # bonus
            10,                    # bonus sharti
            1,                     # bonus soni
            "",                    # bonus tovar (artikul; bo'sh = o'zidan)
            "qop",                 # qadoq turi
            4,                     # qadoqdagi soni
            10,                    # kam qoldiq
            "ha",                  # faol
        ]
        content = rows_to_xlsx([TEMPLATE_HEADER, sample], sheet_name="Mahsulotlar")
        response = HttpResponse(content, content_type=_XLSX_CT)
        response["Content-Disposition"] = 'attachment; filename="mahsulot-shablon.xlsx"'
        return response


class BranchPriceViewSet(BaseModelViewSet):
    """Filial narxlari — markaz belgilaydi, filial o'z narxlarini o'qiydi (v5: A7)."""

    queryset = BranchPrice.objects.select_related("branch", "product")
    serializer_class = BranchPriceSerializer
    write_roles = (Role.SUPER_ADMIN,)  # narx — faqat SUPER_ADMIN (CLAUDE.md 2)
    central_only_write = True
    branch_lookup = "branch"
    filterset_fields = ("branch", "product")
    search_fields = ("product__name", "product__sku")
    pagination_class = None

    def perform_create(self, serializer) -> None:
        user = self.request.user
        branch = serializer.validated_data.get("branch")
        if branch_scope(user) is not None:
            ensure_same_branch(user, branch.pk if branch else None, "branch")
        price = serializer.save(created_by=user)
        self._audit("branch_price.create", price, {})

    def perform_update(self, serializer) -> None:
        user = self.request.user
        branch = serializer.validated_data.get("branch", serializer.instance.branch)
        if branch_scope(user) is not None:
            ensure_same_branch(user, branch.pk if branch else None, "branch")
        before = {f: str(getattr(serializer.instance, f)) for f in PRICE_FIELDS}
        price = serializer.save()
        self._audit("branch_price.update", price, {"before": before})

    def perform_destroy(self, instance) -> None:
        user = self.request.user
        if branch_scope(user) is not None:
            ensure_same_branch(user, instance.branch_id, "branch")
        self._audit("branch_price.delete", instance, {})
        instance.hard_delete()

    def _audit(self, action_name: str, price, extra: dict) -> None:
        # CLAUDE.md 5.3 — narx o'zgarishi majburiy audit
        AuditLog.objects.create(
            user=self.request.user, action=action_name, model_name="BranchPrice",
            object_id=str(price.pk),
            changes={**extra, "branch": price.branch.name, "product": price.product.sku,
                     **{f: str(getattr(price, f)) for f in PRICE_FIELDS}},
        )


class CatalogSyncView(APIView):
    """Offline uchun delta yuklab olish (CLAUDE.md 4.1, 10).

    GET /api/v1/sync/catalog/?since=<ISO8601>
    `since` berilmasa — to'liq katalog. O'chirilganlar ham qaytadi (is_deleted).
    """

    permission_classes = [IsAuthenticated, RolePermission]

    @extend_schema(
        summary="Katalog sinxronizatsiyasi (delta)",
        parameters=[OpenApiParameter("since", str, required=False)],
        responses=ProductLiteSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        since_raw = request.query_params.get("since")
        branch = user_branch(request.user)
        qs = Product.all_objects.select_related("unit").prefetch_related("images").all()
        if since_raw:
            since = parse_datetime(since_raw)
            if since is None:
                from apps.core.exceptions import BusinessError

                raise BusinessError(
                    message="`since` ISO8601 formatda bo'lishi kerak.",
                    code="INVALID_SINCE",
                    status_code=400,
                )
            # Filial narxi o'zgarsa ham mahsulot qaytadan yuborilsin (A7)
            changed = Q(updated_at__gt=since)
            if branch is not None:
                changed |= Q(branch_prices__branch=branch,
                             branch_prices__updated_at__gt=since)
            qs = qs.filter(changed).distinct()

        from django.utils import timezone

        context = {"request": request, "branch_price_map": branch_price_map(branch)}
        products_data = ProductLiteSerializer(qs, many=True, context=context).data
        return ok(
            {
                "server_time": timezone.now().isoformat(),
                "count": len(products_data),
                "products": products_data,
            }
        )
