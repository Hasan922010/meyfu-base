"""ORM-001 — ro'yxat endpointlarida so'rovlar soni ma'lumot hajmiga bog'liq
bo'lmasligi kerak (N+1 regressiyasini ushlaydi).

`django_assert_max_num_queries` chegara qiymati ataylab bir oz bo'sh — maqsad
"qatorlar ko'paysa so'rovlar ko'paymasin" ekanini kafolatlash.
"""
from decimal import Decimal

import pytest


def _make_sales(api, van_stocked, count: int, payment: str = "NAQD") -> None:
    body = {
        "client": str(van_stocked["client"].id),
        "payment_type": payment,
        "items": [
            {
                "product": str(van_stocked["product"].id),
                "quantity": "1",
                "price": "27000",
            }
        ],
    }
    for _ in range(count):
        resp = api.post("/api/v1/sales/", body, format="json")
        assert resp.status_code == 201, resp.data


@pytest.mark.django_db
def test_sales_list_query_count_is_bounded(
    auth_api, van_stocked, django_assert_max_num_queries
):
    _make_sales(auth_api, van_stocked, 8)
    with django_assert_max_num_queries(15):
        resp = auth_api.get("/api/v1/sales/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_sales_list_does_not_scale_with_rows(auth_api, van_stocked):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    _make_sales(auth_api, van_stocked, 3)
    with CaptureQueriesContext(connection) as few:
        auth_api.get("/api/v1/sales/")
    _make_sales(auth_api, van_stocked, 7)
    with CaptureQueriesContext(connection) as many:
        auth_api.get("/api/v1/sales/")
    # 3 vs 10 sotuv — so'rovlar soni deyarli o'zgarmasligi kerak
    assert len(many.captured_queries) <= len(few.captured_queries) + 2


@pytest.mark.django_db
def test_clients_list_query_count_is_bounded(
    admin_api, routed_clients, django_assert_max_num_queries
):
    from apps.clients.models import Client

    Client.objects.bulk_create(
        Client(name=f"Do'kon {i}", route=routed_clients["my_route"])
        for i in range(20)
    )
    with django_assert_max_num_queries(12):
        resp = admin_api.get("/api/v1/clients/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_van_stock_my_query_count_is_bounded(
    auth_api, van_stocked, catalog, django_assert_max_num_queries
):
    from apps.catalog.models import Product
    from apps.warehouse.models import VanStock

    for i in range(10):
        p = Product.objects.create(
            name=f"Mahsulot {i}", sku=f"SKU-{i}", category=catalog["category"],
            unit=catalog["unit"], cost_price="1000", wholesale_price="1500",
            retail_price="2000",
        )
        VanStock.objects.create(
            distributor=van_stocked["distributor"], product=p, quantity=Decimal("5")
        )
    with django_assert_max_num_queries(15):
        resp = auth_api.get("/api/v1/van-stock/my/")
    assert resp.status_code == 200
    assert len(resp.data["data"]) >= 10  # 10+ mahsulot bitta so'rovda


@pytest.mark.django_db
def test_debts_list_query_count_is_bounded(
    auth_api, van_stocked, django_assert_max_num_queries
):
    _make_sales(auth_api, van_stocked, 6, payment="QARZ")
    with django_assert_max_num_queries(15):
        resp = auth_api.get("/api/v1/debts/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_dashboard_query_count_is_bounded(
    auth_api, admin_api, van_stocked, django_assert_max_num_queries
):
    _make_sales(auth_api, van_stocked, 5)
    with django_assert_max_num_queries(40):
        resp = admin_api.get("/api/v1/reports/dashboard/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_integrity_check_post_query_count_is_bounded(
    admin_api, van_stocked, catalog, distributor, django_assert_max_num_queries
):
    from apps.catalog.models import Product
    from apps.wallet.models import DistributorWallet
    from apps.warehouse.models import VanStock

    # Ko'p tovar va VanStock farqlari bo'lsa ham N+1 so'rovga aylanmasin
    for i in range(8):
        p = Product.objects.create(
            name=f"Int P{i}",
            sku=f"INT-{i}",
            category=catalog["category"],
            unit=catalog["unit"],
            cost_price="1000",
            wholesale_price="1500",
            retail_price="2000",
        )
        VanStock.objects.create(distributor=distributor, product=p, quantity=Decimal("5"))
    DistributorWallet.objects.get_or_create(distributor=distributor, defaults={"balance": Decimal("1")})

    with django_assert_max_num_queries(35):
        resp = admin_api.post("/api/v1/system/integrity/")
    assert resp.status_code == 200
    assert resp.data["data"]["ok"] is True


@pytest.mark.django_db
def test_distributor_comparison_query_count_is_bounded(
    auth_api, manager_api, van_stocked, django_assert_max_num_queries
):
    from django.contrib.auth import get_user_model

    User = get_user_model()
    for i in range(6):
        User.objects.create_user(
            phone=f"+99890666000{i}",
            password="pass12345",
            full_name=f"Solishtirma Dist {i}",
            role="DISTRIBUTOR",
        )
    _make_sales(auth_api, van_stocked, 3)

    with django_assert_max_num_queries(15):
        resp = manager_api.get("/api/v1/reports/distributor-comparison/")
    assert resp.status_code == 200
    assert len(resp.data["data"]["rows"]) >= 7


@pytest.mark.django_db
def test_branch_comparison_query_count_is_bounded(
    manager_api, django_assert_max_num_queries
):
    from apps.warehouse.models import Warehouse

    for i in range(6):
        Warehouse.objects.create(name=f"Filial Benchmark {i}", is_branch=True)

    with django_assert_max_num_queries(15):
        resp = manager_api.get("/api/v1/reports/branches/comparison/")
    assert resp.status_code == 200
    assert len(resp.data["data"]["rows"]) >= 6


@pytest.mark.django_db
def test_debt_aging_buckets_and_query_count(
    manager_api, routed_clients, django_assert_max_num_queries
):
    from datetime import timedelta

    from django.utils import timezone

    from apps.sales.models import Debt

    today = timezone.localdate()
    c = routed_clients["my_client"]
    # Barcha muddat chelaklari: current, d1_30, d31_60, d61_90, d90_plus
    buckets = ((5, "100"), (-10, "200"), (-45, "300"), (-75, "400"), (-120, "500"))
    for offset, amt in buckets:
        Debt.objects.create(
            client=c, amount=Decimal(amt), remaining=Decimal(amt),
            due_date=today + timedelta(days=offset), status="ACTIVE",
        )

    with django_assert_max_num_queries(8):
        resp = manager_api.get("/api/v1/reports/debt-aging/")
    assert resp.status_code == 200
    d = resp.data["data"]
    assert d["total_outstanding"] == "1500.00"
    assert d["overdue_total"] == "1400.00"
    assert d["buckets"] == {
        "current": "100.00",
        "d1_30": "200.00",
        "d31_60": "300.00",
        "d61_90": "400.00",
        "d90_plus": "500.00",
    }
    assert d["overdue_clients"][0]["amount"] == "1400.00"
    assert d["overdue_clients"][0]["max_days"] >= 119

