import pytest

from apps.catalog.models import Product


@pytest.mark.django_db
def test_manager_can_create_product(manager_api, catalog):
    payload = {
        "name": "Yangi shampun",
        "sku": "SHMP-1",
        "category": str(catalog["category"].id),
        "unit": str(catalog["unit"].id),
        "retail_price": "15000",
    }
    resp = manager_api.post("/api/v1/products/", payload, format="json")
    assert resp.status_code == 201, resp.data
    assert resp.data["success"] is True
    assert Product.objects.filter(sku="SHMP-1").exists()


@pytest.mark.django_db
def test_distributor_cannot_create_product(auth_api, catalog):
    resp = auth_api.post(
        "/api/v1/products/",
        {"name": "x", "sku": "x", "category": str(catalog["category"].id),
         "unit": str(catalog["unit"].id)},
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_manager_cannot_change_price_fields(manager_api, catalog):
    pid = catalog["product"].id
    resp = manager_api.patch(
        f"/api/v1/products/{pid}/", {"cost_price": "99999"}, format="json"
    )
    assert resp.status_code == 400
    catalog["product"].refresh_from_db()
    assert str(catalog["product"].cost_price) == "20000.00"


@pytest.mark.django_db
def test_admin_can_change_price_fields(admin_api, catalog):
    pid = catalog["product"].id
    resp = admin_api.patch(
        f"/api/v1/products/{pid}/", {"wholesale_price": "26000"}, format="json"
    )
    assert resp.status_code == 200
    catalog["product"].refresh_from_db()
    assert str(catalog["product"].wholesale_price) == "26000.00"


@pytest.mark.django_db
def test_product_search(manager_api, catalog):
    resp = manager_api.get("/api/v1/products/search/?q=kukun")
    assert resp.status_code == 200
    skus = [p["sku"] for p in resp.data["data"]]
    assert "PWD-3KG" in skus


@pytest.mark.django_db
def test_catalog_sync_delta(manager_api, catalog):
    from django.utils import timezone

    full = manager_api.get("/api/v1/sync/catalog/")
    assert full.status_code == 200
    assert full.data["data"]["count"] == 1

    since = timezone.now().isoformat()
    delta = manager_api.get("/api/v1/sync/catalog/", {"since": since})
    assert delta.status_code == 200, delta.data
    assert delta.data["data"]["count"] == 0


@pytest.mark.django_db
def test_product_search_by_category_and_brand_and_q(manager_api, catalog):
    # Search by category name
    resp_cat = manager_api.get("/api/v1/products/?search=Kir yuvish")
    assert resp_cat.status_code == 200
    assert resp_cat.data["data"]["count"] == 1
    assert resp_cat.data["data"]["results"][0]["sku"] == "PWD-3KG"

    # Search by brand name
    resp_b = manager_api.get("/api/v1/products/?search=Test Brand")
    assert resp_b.status_code == 200
    assert resp_b.data["data"]["count"] == 1

    # Search by q param
    resp_q = manager_api.get("/api/v1/products/?q=kukun")
    assert resp_q.status_code == 200
    assert resp_q.data["data"]["count"] == 1

    # Search with no match
    resp_nomatch = manager_api.get("/api/v1/products/?search=topilmaydigan_narsa")
    assert resp_nomatch.status_code == 200
    assert resp_nomatch.data["data"]["count"] == 0


@pytest.mark.django_db
def test_product_export_permissions_formula_escape_and_branch_scope(
    admin_api, auth_api, catalog
):
    from decimal import Decimal

    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient

    from apps.catalog.models import BranchPrice
    from apps.users.constants import Role
    from apps.warehouse.constants import MovementType
    from apps.warehouse.models import Warehouse
    from apps.warehouse.services import apply_movement

    User = get_user_model()
    branch_a = Warehouse.objects.create(name="Filial A", is_branch=True)
    branch_b = Warehouse.objects.create(name="Filial B", is_branch=True)

    # Formula inyeksiyasini tekshirish uchun maxsus nom va SKU
    formula_prod = Product.objects.create(
        name="=SUM(A1)",
        sku="+CMD-1",
        category=catalog["category"],
        unit=catalog["unit"],
        cost_price=Decimal("10000"),
        wholesale_price=Decimal("15000"),
        retail_price=Decimal("18000"),
    )
    apply_movement(
        warehouse=branch_a,
        product=formula_prod,
        quantity=Decimal("12"),
        movement_type=MovementType.IN_PURCHASE,
    )
    apply_movement(
        warehouse=branch_b,
        product=formula_prod,
        quantity=Decimal("99"),
        movement_type=MovementType.IN_PURCHASE,
    )
    BranchPrice.objects.create(
        branch=branch_a,
        product=formula_prod,
        wholesale_price=Decimal("17500"),
        retail_price=Decimal("20000"),
    )

    # Tarqatuvchi eksport qila olmaydi
    assert auth_api.get("/api/v1/products/export/").status_code == 403

    # Markaziy buxgalter eksport qila oladi va XLSX formula belgilari ekranlanadi
    import io

    from openpyxl import load_workbook

    accountant = User.objects.create_user(
        phone="+998901239988",
        password="pass12345",
        full_name="Buxgalter",
        role=Role.ACCOUNTANT,
    )
    acc_api = APIClient()
    acc_api.force_authenticate(user=accountant)
    acc_resp = acc_api.get("/api/v1/products/export/")
    assert acc_resp.status_code == 200
    assert acc_resp["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert acc_resp.content[:2] == b"PK"
    wb_acc = load_workbook(io.BytesIO(acc_resp.content))
    ws_acc = wb_acc.active
    acc_rows = list(ws_acc.iter_rows(values_only=True))
    assert acc_rows[0][1:3] == ("Kategoriya", "Mahsulot nomi")
    assert any("'=SUM(A1)" in (row[2] or "") for row in acc_rows[1:])
    assert any("'+CMD-1" in (row[3] or "") for row in acc_rows[1:])

    # Filial rahbari faqat o'z filiali narxi va ombor qoldig'ini eksportda va stock endpointida ko'radi
    bm = User.objects.create_user(
        phone="+998901239977",
        password="pass12345",
        full_name="Filial A Rahbar",
        role=Role.BRANCH_MANAGER,
        warehouse=branch_a,
    )
    bm_api = APIClient()
    bm_api.force_authenticate(user=bm)
    bm_export = bm_api.get("/api/v1/products/export/")
    assert bm_export.status_code == 200
    wb_bm = load_workbook(io.BytesIO(bm_export.content))
    ws_bm = wb_bm.active
    bm_rows = list(ws_bm.iter_rows(values_only=True))
    headers = bm_rows[0]
    for removed in ("Ulgurji narx", "Chakana narx", "Min narx", "Band qoldiq"):
        assert removed not in headers
    data_dicts = [dict(zip(headers, r, strict=True)) for r in bm_rows[1:]]
    formula_row = next(r for r in data_dicts if r["SKU"] == "'+CMD-1")
    assert Decimal(str(formula_row["Jami qoldiq"])) == Decimal("12")
    assert Decimal(str(formula_row["Mavjud qoldiq"])) == Decimal("12")

    stock_resp = bm_api.get(f"/api/v1/products/{formula_prod.id}/stock/")
    assert stock_resp.status_code == 200
    wh_ids = [w["warehouse_id"] for w in stock_resp.data["data"]["by_warehouse"]]
    assert wh_ids == [str(branch_a.id)]
    assert Decimal(stock_resp.data["data"]["total"]) == Decimal("12")


@pytest.mark.django_db
def test_packaging_rejects_same_outer_and_inner_unit_when_packed(manager_api, catalog):
    from apps.catalog.models import Unit

    xalta, _ = Unit.objects.get_or_create(name="Xalta", defaults={"short_name": "xalta"})
    quti, _ = Unit.objects.get_or_create(name="Quti", defaults={"short_name": "quti"})

    same_empty = manager_api.post(
        "/api/v1/products/",
        {
            "name": "Kukun Xalta",
            "sku": "KUK-XAL-1",
            "category": str(catalog["category"].id),
            "unit": str(xalta.id),
            "package_type": "",
            "pack_quantity": "10",
            "cost_price": "50000",
        },
        format="json",
    )
    assert same_empty.status_code == 400
    assert "package_type" in str(same_empty.data)

    same_explicit = manager_api.post(
        "/api/v1/products/",
        {
            "name": "Sovun Quti",
            "sku": "SOV-QUT-1",
            "category": str(catalog["category"].id),
            "unit": str(quti.id),
            "package_type": "quti",
            "pack_quantity": "10",
            "cost_price": "50000",
        },
        format="json",
    )
    assert same_explicit.status_code == 400
    assert "package_type" in str(same_explicit.data)

    single_bag = manager_api.post(
        "/api/v1/products/",
        {
            "name": "Yakka Xalta",
            "sku": "YAK-XAL-1",
            "category": str(catalog["category"].id),
            "unit": str(xalta.id),
            "package_type": "",
            "pack_quantity": "1",
            "cost_price": "50000",
        },
        format="json",
    )
    assert single_bag.status_code == 201, single_bag.data

    packed_box = manager_api.post(
        "/api/v1/products/",
        {
            "name": "Choy Quti",
            "sku": "CHOY-QUT-1",
            "category": str(catalog["category"].id),
            "unit": str(catalog["unit"].id),
            "package_type": "quti",
            "pack_quantity": "10",
            "cost_price": "50000",
        },
        format="json",
    )
    assert packed_box.status_code == 201, packed_box.data
    assert packed_box.data["data"]["package_type"] == "quti"
    assert packed_box.data["data"]["unit_name"] == "dona"


@pytest.mark.django_db
def test_migration_0008_normalizes_container_unit_products(catalog):
    import importlib
    from decimal import Decimal

    from django.apps import apps

    from apps.catalog.models import Unit

    mig = importlib.import_module("apps.catalog.migrations.0008_fix_container_unit_products")
    xalta, _ = Unit.objects.get_or_create(name="Xalta", defaults={"short_name": "xalta"})
    broken = Product.objects.create(
        name="Eski xalta",
        sku="ESKI-XAL-1",
        category=catalog["category"],
        unit=xalta,
        package_type="",
        pack_quantity=Decimal("10"),
        cost_price=Decimal("50000"),
    )

    mig.fix_container_unit_products(apps, None)
    broken.refresh_from_db()
    assert broken.package_type == "xalta"
    assert broken.unit.short_name == "dona"


@pytest.mark.django_db
def test_soft_deleted_sku_brand_unit_can_be_reused_without_500(admin_api, catalog):
    from apps.catalog.models import Brand, Unit

    deleted_prod = Product.objects.create(
        name="Eski tovar",
        sku="EKO-OLD",
        category=catalog["category"],
        unit=catalog["unit"],
    )
    deleted_prod.delete()

    # Faol mahsulotga o'chirilgan mahsulot SKU'sini qo'yish 500 bermaydi
    ok = admin_api.patch(
        f"/api/v1/products/{catalog['product'].id}/",
        {"sku": "EKO-OLD"},
        format="json",
    )
    assert ok.status_code == 200, ok.data
    assert ok.data["data"]["sku"] == "EKO-OLD"

    # Faol takrorlanuvchi SKU esa aniq 400 maydon xatosi beradi
    second = Product.objects.create(
        name="Ikkinchi",
        sku="EKO-ACTIVE",
        category=catalog["category"],
        unit=catalog["unit"],
    )
    dup = admin_api.patch(
        f"/api/v1/products/{second.id}/",
        {"sku": "EKO-OLD"},
        format="json",
    )
    assert dup.status_code == 400
    assert "sku" in dup.data["error"]["details"]

    # Brend va o'lchov birligida ham o'chirilgan nomni qayta yaratish 500 bermaydi
    b = Brand.objects.create(name="DelBrand")
    b.delete()
    rb = admin_api.post("/api/v1/brands/", {"name": "DelBrand"}, format="json")
    assert rb.status_code == 201

    u = Unit.objects.create(name="DelUnit", short_name="du")
    u.delete()
    assert admin_api.post(
        "/api/v1/units/", {"name": "DelUnit", "short_name": "du"}, format="json"
    ).status_code == 201


@pytest.mark.django_db
def test_updating_sku_with_unchanged_cost_price_preserves_sale_prices(admin_api, catalog):
    from decimal import Decimal

    from apps.catalog.models import ProductPrice

    p = catalog["product"]
    p.cost_price = Decimal("20000.00")
    p.wholesale_price = Decimal("25000.00")
    p.retail_price = Decimal("30000.00")
    p.save(update_fields=["cost_price", "wholesale_price", "retail_price"])
    before_count = ProductPrice.objects.filter(product=p).count()

    resp = admin_api.patch(
        f"/api/v1/products/{p.id}/",
        {"sku": "PWD-3KG-NEW", "cost_price": "20000.00"},
        format="json",
    )
    assert resp.status_code == 200, resp.data
    p.refresh_from_db()
    assert p.sku == "PWD-3KG-NEW"
    assert p.wholesale_price == Decimal("25000.00")
    assert p.retail_price == Decimal("30000.00")
    assert ProductPrice.objects.filter(product=p).count() == before_count


def test_api_exception_handler_converts_integrity_error_to_409():
    from django.db import IntegrityError

    from apps.core.exceptions import api_exception_handler

    resp = api_exception_handler(
        IntegrityError("UNIQUE constraint failed"), {"view": None}
    )
    assert resp is not None
    assert resp.status_code == 409
    assert resp.data["success"] is False
    assert resp.data["error"]["code"] == "CONFLICT"





