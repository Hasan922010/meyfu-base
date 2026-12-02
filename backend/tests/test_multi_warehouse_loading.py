"""Ko'p omborli yuklama va buyurtmadan bir nechta omborga chiqim testlari."""
from __future__ import annotations

from decimal import Decimal

import pytest


@pytest.mark.django_db
def test_build_loading_from_multiple_warehouses_auto_splits_and_confirms(
    manager_api, auth_api, distributor, catalog, warehouse, routed_clients, manager
):
    from apps.catalog.models import Product
    from apps.orders.models import Order
    from apps.orders.services.order import OrderLine, approve_order, create_order
    from apps.warehouse.constants import LoadingStatus, MovementType
    from apps.warehouse.models import Loading, Stock, StockMovement, VanStock, Warehouse
    from apps.warehouse.pdf import loading_to_pdf
    from apps.warehouse.services import apply_movement

    wh1 = warehouse["warehouse"]
    wh2 = Warehouse.objects.create(name="Ombor 2")
    p1 = catalog["product"]
    p2 = Product.objects.create(
        name="Gel 1L",
        sku="GEL-1L",
        category=catalog["category"],
        brand=catalog["brand"],
        unit=catalog["unit"],
        cost_price="10000",
        wholesale_price="14000",
        retail_price="16000",
        min_price="12000",
    )

    # p1 faqat wh1 da (5 dona), p2 wh1 da 2 dona va wh2 da 4 dona
    apply_movement(
        warehouse=wh1, product=p1, quantity=Decimal("5"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )
    apply_movement(
        warehouse=wh1, product=p2, quantity=Decimal("2"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )
    apply_movement(
        warehouse=wh2, product=p2, quantity=Decimal("4"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )

    order = create_order(
        client=routed_clients["my_client"],
        taken_by=distributor,
        lines=[
            OrderLine(product=p1, quantity=Decimal("5"), price=Decimal("25000")),
            OrderLine(product=p2, quantity=Decimal("6"), price=Decimal("14000")),
        ],
        place=True,
        user=distributor,
    ).order
    approve_order(order, user=manager)

    resp = manager_api.post(
        "/api/v1/orders/build-loading/",
        {
            "distributor": str(distributor.id),
            "warehouses": [str(wh1.id), str(wh2.id)],
            "order_ids": [str(order.id)],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    loading_data = resp.data["data"]
    assert set(loading_data["warehouse_names"]) == {wh1.name, wh2.name}

    loading = Loading.objects.get(pk=loading_data["id"])
    assert loading.items.count() == 3

    # Yuborish -> har ikkala omborda bandlanadi
    s_resp = manager_api.post(f"/api/v1/loadings/{loading.id}/send/", format="json")
    assert s_resp.status_code == 200, s_resp.data
    assert Stock.objects.get(warehouse=wh1, product=p1).reserved_quantity == Decimal("5.000")
    assert Stock.objects.get(warehouse=wh1, product=p2).reserved_quantity == Decimal("2.000")
    assert Stock.objects.get(warehouse=wh2, product=p2).reserved_quantity == Decimal("4.000")

    # Tarqatuvchi tasdiqlaydi -> ikkala ombordan chiqim va VanStock oshishi
    c_resp = auth_api.post(f"/api/v1/loadings/{loading.id}/confirm/", format="json")
    assert c_resp.status_code == 200, c_resp.data
    assert c_resp.data["data"]["status"] == LoadingStatus.CONFIRMED

    assert Stock.objects.get(warehouse=wh1, product=p1).quantity == Decimal("0.000")
    assert Stock.objects.get(warehouse=wh1, product=p2).quantity == Decimal("0.000")
    assert Stock.objects.get(warehouse=wh2, product=p2).quantity == Decimal("0.000")
    assert VanStock.objects.get(distributor=distributor, product=p1).quantity == Decimal("5.000")
    assert VanStock.objects.get(distributor=distributor, product=p2).quantity == Decimal("6.000")

    assert StockMovement.objects.filter(
        reference_type="loading", reference_id=str(loading.id), warehouse=wh2, product=p2
    ).exists()
    pdf_bytes = loading_to_pdf(loading)
    assert pdf_bytes.startswith(b"%PDF")
    Order.objects.get(pk=order.id)


@pytest.mark.django_db
def test_build_loading_explicit_allocations_and_cancel_releases_all_warehouses(
    manager_api, distributor, catalog, warehouse, routed_clients, manager
):
    from apps.orders.services.order import OrderLine, approve_order, create_order
    from apps.warehouse.constants import LoadingStatus, MovementType
    from apps.warehouse.models import Loading, Stock, Warehouse
    from apps.warehouse.services import apply_movement, cancel_loading, send_loading

    wh1 = warehouse["warehouse"]
    wh2 = Warehouse.objects.create(name="Ombor 2")
    prod = catalog["product"]

    apply_movement(
        warehouse=wh1, product=prod, quantity=Decimal("4"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )
    apply_movement(
        warehouse=wh2, product=prod, quantity=Decimal("6"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )
    order = create_order(
        client=routed_clients["my_client"],
        taken_by=distributor,
        lines=[OrderLine(product=prod, quantity=Decimal("10"), price=Decimal("25000"))],
        place=True,
        user=distributor,
    ).order
    approve_order(order, user=manager)

    bad = manager_api.post(
        "/api/v1/orders/build-loading/",
        {
            "distributor": str(distributor.id),
            "warehouses": [str(wh1.id), str(wh2.id)],
            "allocations": [{"product": str(prod.id), "warehouse": str(wh1.id), "quantity": "4"}],
            "order_ids": [str(order.id)],
        },
        format="json",
    )
    assert bad.status_code == 409
    assert bad.data["error"]["code"] == "INVALID_ALLOCATION"

    good = manager_api.post(
        "/api/v1/orders/build-loading/",
        {
            "distributor": str(distributor.id),
            "warehouses": [str(wh1.id), str(wh2.id)],
            "allocations": [
                {"product": str(prod.id), "warehouse": str(wh1.id), "quantity": "4"},
                {"product": str(prod.id), "warehouse": str(wh2.id), "quantity": "6"},
            ],
            "order_ids": [str(order.id)],
        },
        format="json",
    )
    assert good.status_code == 201, good.data
    loading = Loading.objects.get(pk=good.data["data"]["id"])

    send_loading(loading, user=manager)
    assert Stock.objects.get(warehouse=wh1, product=prod).reserved_quantity == Decimal("4.000")
    assert Stock.objects.get(warehouse=wh2, product=prod).reserved_quantity == Decimal("6.000")

    cancel_loading(loading, user=manager)
    loading.refresh_from_db()
    assert loading.status == LoadingStatus.DRAFT
    assert Stock.objects.get(warehouse=wh1, product=prod).reserved_quantity == Decimal("0.000")
    assert Stock.objects.get(warehouse=wh2, product=prod).reserved_quantity == Decimal("0.000")


@pytest.mark.django_db
def test_manual_loading_with_per_item_warehouses_via_api(
    manager_api, auth_api, distributor, catalog, warehouse, manager
):
    from apps.core.business_day import business_date
    from apps.warehouse.constants import MovementType
    from apps.warehouse.models import Stock, Warehouse
    from apps.warehouse.services import apply_movement

    wh1 = warehouse["warehouse"]
    wh2 = Warehouse.objects.create(name="Filial ombori B")
    prod = catalog["product"]

    apply_movement(
        warehouse=wh1, product=prod, quantity=Decimal("3"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )
    apply_movement(
        warehouse=wh2, product=prod, quantity=Decimal("7"),
        movement_type=MovementType.IN_PURCHASE, user=manager,
    )

    resp = manager_api.post(
        "/api/v1/loadings/",
        {
            "date": str(business_date()),
            "distributor": str(distributor.id),
            "warehouse": str(wh1.id),
            "items": [
                {"product": str(prod.id), "warehouse": str(wh1.id), "quantity": "3"},
                {"product": str(prod.id), "warehouse": str(wh2.id), "quantity": "7"},
            ],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    lid = resp.data["data"]["id"]
    assert set(resp.data["data"]["warehouse_names"]) == {wh1.name, wh2.name}

    assert manager_api.post(f"/api/v1/loadings/{lid}/send/", format="json").status_code == 200
    assert auth_api.post(f"/api/v1/loadings/{lid}/confirm/", format="json").status_code == 200
    assert Stock.objects.get(warehouse=wh1, product=prod).quantity == Decimal("0.000")
    assert Stock.objects.get(warehouse=wh2, product=prod).quantity == Decimal("0.000")
