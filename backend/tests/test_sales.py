"""5-bosqich: Sotuv yadrosi + biznes qoidalari + offline (CLAUDE.md 5, 7, 4.6)."""
import re
import uuid
from decimal import Decimal

import pytest

from apps.sales.models import Debt, Sale
from apps.warehouse.models import VanStock
from apps.warehouse.services.van import van_matches_loadings


def _sale_body(client, product, qty="10", price="27000", payment="NAQD", **extra):
    body = {
        "client": str(client.id),
        "payment_type": payment,
        "items": [{"product": str(product.id), "quantity": qty, "price": price}],
    }
    body.update(extra)
    return body


# ---------- Online sotuv ----------

@pytest.mark.django_db
def test_cash_sale_decrements_van_stock(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post("/api/v1/sales/", _sale_body(client, product), format="json")
    assert resp.status_code == 201, resp.data
    d = resp.data["data"]
    assert re.match(r"SOT-\d{4}-", d["number"])
    assert d["total_amount"] == "270000.00"
    assert d["debt_amount"] == "0.00"
    assert d["status"] == "COMPLETED"

    van = VanStock.objects.get(distributor=van_stocked["distributor"], product=product)
    assert van.quantity == Decimal("490.000")


@pytest.mark.django_db
def test_credit_sale_creates_debt(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, payment="QARZ", due_date="2026-10-01"),
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["data"]["debt_amount"] == "270000.00"

    debt = Debt.objects.get(sale__id=resp.data["data"]["id"])
    assert debt.remaining == Decimal("270000.00")
    client.refresh_from_db()
    assert client.current_debt == Decimal("270000.00")


@pytest.mark.django_db
def test_card_sale_no_debt_no_wallet_cash(auth_api, van_stocked):
    """PLASTIK — to'liq to'langan, qarz yo'q, qo'ldagi naqdga TUSHMAYDI."""
    from apps.wallet.models import WalletTransaction

    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, payment="PLASTIK"),
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["data"]["debt_amount"] == "0.00"
    assert resp.data["data"]["paid_amount"] == "270000.00"
    assert not WalletTransaction.objects.filter(
        reference_id=resp.data["data"]["id"], transaction_type="SALE_CASH"
    ).exists()


@pytest.mark.django_db
def test_mixed_sale_splits_cash_and_debt(auth_api, van_stocked):
    """ARALASH — naqd qismi qo'ldagi naqdga, qolgani qarzga."""
    from apps.wallet.models import WalletTransaction

    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(
            client, product, payment="ARALASH", paid_amount="100000",
            due_date="2026-10-01",
        ),
        format="json",
    )
    assert resp.status_code == 201, resp.data
    d = resp.data["data"]
    assert d["paid_amount"] == "100000.00"
    assert d["debt_amount"] == "170000.00"

    debt = Debt.objects.get(sale__id=d["id"])
    assert debt.remaining == Decimal("170000.00")
    tx = WalletTransaction.objects.get(
        reference_id=d["id"], transaction_type="SALE_CASH"
    )
    assert tx.amount == Decimal("100000.00")


@pytest.mark.django_db
def test_sale_allows_any_nonnegative_price_without_min_price(auth_api, van_stocked):
    """Minimal narx tekshiruvi olib tashlangan — har qanday manfiy bo'lmagan narx qabul qilinadi."""
    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, price="1000"), format="json"
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["data"]["status"] == "COMPLETED"
    assert resp.data["data"]["flagged"] is False


@pytest.mark.django_db
def test_insufficient_van_stock_rejected(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, qty="9999"), format="json"
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "INSUFFICIENT_STOCK"


@pytest.mark.django_db
def test_debt_limit_exceeded(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    client.debt_limit = Decimal("100000")
    client.save()
    body = _sale_body(client, product, qty="10", price="27000", payment="QARZ")

    blocked = auth_api.post("/api/v1/sales/", body, format="json")
    assert blocked.status_code == 409
    assert blocked.data["error"]["code"] == "DEBT_LIMIT_EXCEEDED"

    forced = auth_api.post("/api/v1/sales/?force=true", body, format="json")
    assert forced.status_code == 201
    assert forced.data["data"]["flagged"] is True


@pytest.mark.django_db
def test_blocked_client_credit_rejected(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    client.is_blocked = True
    client.save()
    resp = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, payment="QARZ"), format="json"
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "CLIENT_BLOCKED"


@pytest.mark.django_db
def test_idempotent_client_uuid_online(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    cu = str(uuid.uuid4())
    body = _sale_body(client, product, client_uuid=cu)

    first = auth_api.post("/api/v1/sales/", body, format="json")
    assert first.status_code == 201
    second = auth_api.post("/api/v1/sales/", body, format="json")
    assert second.status_code == 200  # duplicate — jimgina qabul

    assert Sale.objects.filter(client_uuid=cu).count() == 1
    van = VanStock.objects.get(distributor=van_stocked["distributor"], product=product)
    assert van.quantity == Decimal("490.000")  # bir marta kamaydi


@pytest.mark.django_db
def test_cancel_sale_restores_stock_and_debt(auth_api, admin_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    sale = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, payment="QARZ"), format="json"
    ).data["data"]

    resp = admin_api.post(f"/api/v1/sales/{sale['id']}/cancel/", {}, format="json")
    assert resp.status_code == 200
    assert resp.data["data"]["status"] == "CANCELLED"

    van = VanStock.objects.get(distributor=van_stocked["distributor"], product=product)
    assert van.quantity == Decimal("500.000")
    client.refresh_from_db()
    assert client.current_debt == Decimal("0.00")
    assert not Debt.objects.filter(sale__id=sale["id"]).exists()


# ---------- Offline / bulk-sync (CLAUDE.md 4.6) ----------

@pytest.mark.django_db
def test_offline_acceptance_20_sales(auth_api, van_stocked):
    """4.6: 20 ta offline sotuv → bulk-sync → qayta yuborish → dublikat yo'q."""
    client, product = van_stocked["client"], van_stocked["product"]
    distributor = van_stocked["distributor"]

    operations = []
    for _i in range(20):
        cu = str(uuid.uuid4())
        operations.append({
            "type": "sale",
            "client_uuid": cu,
            "payload": {
                "client": str(client.id),
                "payment_type": "NAQD",
                "date": "2026-09-06",
                "device_time": "2026-09-06T09:15:00Z",
                "items": [
                    {"product": str(product.id), "quantity": "10", "price": "27000"}
                ],
            },
        })

    resp = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": operations}, format="json"
    )
    assert resp.status_code == 200, resp.data
    results = resp.data["data"]["results"]
    assert len(results) == 20
    assert all(r["status"] == "SENT" for r in results), results

    assert Sale.objects.filter(distributor=distributor).count() == 20
    van = VanStock.objects.get(distributor=distributor, product=product)
    assert van.quantity == Decimal("300.000")  # 500 - 20*10

    # Qayta yuborish — hammasi DUPLICATE, qoldiq o'zgarmaydi
    again = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": operations}, format="json"
    )
    assert all(r["status"] == "DUPLICATE" for r in again.data["data"]["results"])
    assert Sale.objects.filter(distributor=distributor).count() == 20
    van.refresh_from_db()
    assert van.quantity == Decimal("300.000")

    assert van_matches_loadings(distributor, product) is True


@pytest.mark.django_db
def test_bulk_sync_conflict_when_stock_short(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    distributor = van_stocked["distributor"]
    op = {
        "type": "sale",
        "client_uuid": str(uuid.uuid4()),
        "payload": {
            "client": str(client.id),
            "payment_type": "NAQD",
            "items": [
                {"product": str(product.id), "quantity": "600", "price": "27000"}
            ],
        },
    }
    resp = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": [op]}, format="json"
    )
    r = resp.data["data"]["results"][0]
    assert r["status"] == "CONFLICT"

    sale = Sale.objects.get(id=r["server_id"])
    assert sale.status == "CONFLICT"
    van = VanStock.objects.get(distributor=distributor, product=product)
    assert van.quantity == Decimal("500.000")  # tegilmadi


@pytest.mark.django_db
def test_debt_payment_bulk_sync_idempotent(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    sale = auth_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, payment="QARZ"),
        format="json",
    ).data["data"]
    debt = Debt.objects.get(sale__id=sale["id"])

    cu = str(uuid.uuid4())
    op = {
        "type": "debt_payment",
        "client_uuid": cu,
        "payload": {"debt": str(debt.id), "amount": "100000", "payment_type": "NAQD"},
    }
    first = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": [op]}, format="json"
    )
    assert first.data["data"]["results"][0]["status"] == "SENT"
    second = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": [op]}, format="json"
    )
    assert second.data["data"]["results"][0]["status"] == "DUPLICATE"

    debt.refresh_from_db()
    assert debt.paid_amount == Decimal("100000.00")
    assert debt.status == "PARTIAL"
    client.refresh_from_db()
    assert client.current_debt == Decimal("170000.00")


@pytest.mark.django_db
def test_debt_payment_bulk_sync_overpay_clamped(auth_api, van_stocked):
    """Offline to'lov qarz qoldig'idan katta bo'lsa — FAILED emas, qoldiqqa
    moslashtiriladi (yo'qolgan pul bo'lmasin)."""
    client, product = van_stocked["client"], van_stocked["product"]
    sale = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, payment="QARZ"),
        format="json",
    ).data["data"]
    debt = Debt.objects.get(sale__id=sale["id"])  # qoldiq 270000

    op = {
        "type": "debt_payment",
        "client_uuid": str(uuid.uuid4()),
        "payload": {"debt": str(debt.id), "amount": "500000", "payment_type": "NAQD"},
    }
    resp = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": [op]}, format="json"
    )
    assert resp.data["data"]["results"][0]["status"] == "SENT"

    debt.refresh_from_db()
    assert debt.remaining == Decimal("0.00")
    assert debt.status == "PAID"


@pytest.mark.django_db
def test_sale_return_restocks_van(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    distributor = van_stocked["distributor"]
    auth_api.post("/api/v1/sales/", _sale_body(client, product, qty="10"), format="json")

    resp = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id),
            "reason": "MUDDAT",
            "restock": True,
            "items": [{"product": str(product.id), "quantity": "3", "price": "27000"}],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    van = VanStock.objects.get(distributor=distributor, product=product)
    assert van.quantity == Decimal("493.000")  # 500 - 10 + 3


@pytest.mark.django_db
def test_distributor_sees_only_own_sales(auth_api, van_stocked, routed_clients):
    client, product = van_stocked["client"], van_stocked["product"]
    auth_api.post("/api/v1/sales/", _sale_body(client, product), format="json")

    from tests.conftest import _bearer

    other = _bearer("+998905554433")
    assert other.get("/api/v1/sales/").data["data"]["count"] == 0
    assert auth_api.get("/api/v1/sales/").data["data"]["count"] == 1


@pytest.mark.django_db
def test_sale_to_other_route_client_rejected(auth_api, van_stocked, routed_clients):
    """Tarqatuvchi boshqa marshrutdagi mijozga sota olmaydi (online)."""
    resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(routed_clients["other_client"], van_stocked["product"]),
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "CLIENT_NOT_ON_ROUTE"


@pytest.mark.django_db
def test_sale_to_other_route_client_offline_flagged(
    auth_api, van_stocked, routed_clients
):
    """Offline (bulk-sync) — rad etilmaydi, belgilanadi (CLAUDE.md 4.4)."""
    op = {
        "type": "sale",
        "client_uuid": str(uuid.uuid4()),
        "payload": {
            "client": str(routed_clients["other_client"].id),
            "payment_type": "NAQD",
            "items": [
                {"product": str(van_stocked["product"].id),
                 "quantity": "2", "price": "27000"}
            ],
        },
    }
    resp = auth_api.post(
        "/api/v1/sales/bulk-sync/", {"operations": [op]}, format="json"
    )
    assert resp.status_code == 200
    res = resp.data["data"]["results"][0]
    assert res["status"] in ("SENT", "CONFLICT")
    assert "CLIENT_NOT_ON_ROUTE" in res["flags"]


@pytest.mark.django_db
def test_debt_payment_other_route_rejected(auth_api, van_stocked, routed_clients):
    """Boshqa marshrutdagi qarzni undirib bo'lmaydi."""
    debt = Debt.objects.create(
        client=routed_clients["other_client"], amount=Decimal("100000"),
        created_by=routed_clients["other_distributor"],
    )
    debt.recalc()
    debt.save()

    resp = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "50000", "payment_type": "NAQD"},
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "DEBT_NOT_ON_ROUTE"


@pytest.mark.django_db
def test_return_more_than_sold_rejected(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    auth_api.post("/api/v1/sales/", _sale_body(client, product, qty="5"), format="json")

    resp = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id), "reason": "MUDDAT", "restock": True,
            "items": [{"product": str(product.id), "quantity": "8", "price": "27000"}],
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "RETURN_EXCEEDS_SOLD"


@pytest.mark.django_db
def test_return_other_route_client_rejected(auth_api, van_stocked, routed_clients):
    """H1 regressiya: tarqatuvchi begona marshrut mijozidan qaytarish qabul
    qila olmaydi — aks holda o'z mashina qoldig'ini soxta qaytarish bilan
    shishira olardi (create_sale / debt-payment bilan bir xil himoya)."""
    resp = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(routed_clients["other_client"].id),
            "reason": "MUDDAT",
            "restock": True,
            "items": [
                {"product": str(van_stocked["product"].id),
                 "quantity": "1", "price": "27000"}
            ],
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "CLIENT_NOT_ON_ROUTE"


@pytest.mark.django_db
def test_warehouse_can_make_sale_and_distribution(van_stocked):
    """Omborchi tarqatish/sotuv qila olishi tekshiruvi."""
    from rest_framework.test import APIClient

    from apps.users.models import User
    from apps.warehouse.models import VanStock

    wh_user = User.objects.create_user(
        phone="+998909990002", password="pass12345", full_name="Omborchi Tarqatuvchi",
        role="WAREHOUSE",
    )
    product = van_stocked["product"]
    client = van_stocked["client"]
    VanStock.objects.create(distributor=wh_user, product=product, quantity=Decimal("50"))

    wh_api = APIClient()
    wh_api.force_authenticate(user=wh_user)

    resp = wh_api.post(
        "/api/v1/sales/",
        {
            "client": str(client.id),
            "payment_type": "NAQD",
            "items": [{"product": str(product.id), "quantity": "5", "price": "25000"}],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    sale_data = resp.data["data"]
    assert sale_data["distributor_name"] == "Omborchi Tarqatuvchi"
    assert sale_data["total_amount"] == "125000.00"

    # Bugungi sotuvlari ro'yxatini ko'ra oladi
    resp_today = wh_api.get("/api/v1/sales/my-today/")
    assert resp_today.status_code == 200
    assert len(resp_today.data["data"]) >= 1


@pytest.mark.django_db
def test_bulk_sync_visit_enforces_scope_and_ownership(auth_api, van_stocked, routed_clients):
    from apps.clients.models import Client
    from apps.warehouse.models import Warehouse

    dist = van_stocked["distributor"]
    own_direct = Client.objects.create(name="Shaxsiy Mijoz", assigned_to=dist)
    branch = Warehouse.objects.create(name="Boshqa Filial", is_branch=True)
    branch_client = Client.objects.create(name="Filial Mijoz", branch=branch, assigned_to=dist)

    ops = [
        {"type": "visit", "client_uuid": str(uuid.uuid4()), "payload": {"client": str(routed_clients["other_client"].id), "result": "SOTUV"}},
        {"type": "visit", "client_uuid": str(uuid.uuid4()), "payload": {"client": str(branch_client.id), "result": "SOTUV"}},
        {"type": "visit", "client_uuid": str(uuid.uuid4()), "payload": {"client": str(own_direct.id), "result": "SOTUVSIZ"}},
    ]
    resp = auth_api.post("/api/v1/sales/bulk-sync/", {"operations": ops}, format="json")
    assert resp.status_code == 200, resp.data
    results = resp.data["data"]["results"]
    assert results[0]["status"] == "FAILED"
    assert results[0]["error"]["code"] == "CLIENT_NOT_ON_ROUTE"
    assert results[1]["status"] == "FAILED"
    assert results[1]["error"]["code"] == "BRANCH_MISMATCH"
    assert results[2]["status"] == "SENT"


@pytest.mark.django_db
def test_bulk_sync_off_route_debt_payment_and_return_not_dropped(
    auth_api, van_stocked, routed_clients
):
    """Offline bulk-sync da marshrut o'zgargan bo'lsa ham qarz to'lovi va qaytarish qabul qilinadi."""
    from apps.core.models import AuditLog
    from apps.sales.models import Sale, SaleItem

    other_client = routed_clients["other_client"]
    other_dist = routed_clients["other_distributor"]
    product = van_stocked["product"]
    # Mijozda oldinroq boshqa sotuv + qarz bo'lgan deb faraz qilamiz
    sale = Sale.objects.create(
        number="SOT-OFF-1",
        date="2026-12-13",
        distributor=other_dist,
        client=other_client,
        payment_type="QARZ",
        total_amount=Decimal("50000"),
        debt_amount=Decimal("50000"),
        status="COMPLETED",
        is_synced=True,
    )
    SaleItem.objects.create(
        sale=sale, product=product, quantity=Decimal("2"), price=Decimal("25000"),
        cost_price=Decimal("20000"), amount=Decimal("50000"),
    )
    debt = Debt.objects.create(
        client=other_client, sale=sale, amount=Decimal("50000"),
        remaining=Decimal("50000"), created_by=other_dist,
    )

    ops = [
        {
            "type": "debt_payment",
            "client_uuid": str(uuid.uuid4()),
            "payload": {"debt": str(debt.id), "amount": "20000", "payment_type": "NAQD"},
        },
        {
            "type": "sale_return",
            "client_uuid": str(uuid.uuid4()),
            "payload": {
                "client": str(other_client.id),
                "reason": "MUDDAT",
                "restock": True,
                "items": [{"product": str(product.id), "quantity": "1", "price": "25000"}],
            },
        },
    ]
    resp = auth_api.post("/api/v1/sales/bulk-sync/", {"operations": ops}, format="json")
    assert resp.status_code == 200, resp.data
    results = resp.data["data"]["results"]
    assert results[0]["status"] == "SENT", results
    assert results[1]["status"] == "SENT", results
    assert AuditLog.objects.filter(action="debt_payment.off_route_sync").exists()
    assert AuditLog.objects.filter(action="sale_return.off_route_sync").exists()


@pytest.mark.django_db
def test_debts_and_payments_expose_and_search_by_client_phone(
    auth_api, manager_api, van_stocked, routed_clients
):
    from apps.clients.models import Client

    dist = van_stocked["distributor"]
    product = van_stocked["product"]
    c1 = Client.objects.create(
        name="Bir Xil Do'kon",
        phone="+998901110001",
        debt_limit="1000000",
        assigned_to=dist,
        route=routed_clients["my_route"],
    )
    c2 = Client.objects.create(
        name="Bir Xil Do'kon",
        phone="+998902220002",
        debt_limit="1000000",
        assigned_to=dist,
        route=routed_clients["my_route"],
    )

    assert auth_api.post(
        "/api/v1/sales/",
        {
            "client": str(c1.id),
            "payment_type": "QARZ",
            "due_date": "2026-12-01",
            "items": [{"product": str(product.id), "quantity": "2", "price": "25000"}],
        },
        format="json",
    ).status_code == 201
    assert auth_api.post(
        "/api/v1/sales/",
        {
            "client": str(c2.id),
            "payment_type": "QARZ",
            "due_date": "2026-12-01",
            "items": [{"product": str(product.id), "quantity": "3", "price": "25000"}],
        },
        format="json",
    ).status_code == 201

    debts_resp = manager_api.get("/api/v1/debts/", {"search": "902220002"})
    assert debts_resp.status_code == 200
    results = debts_resp.json()["data"]["results"]
    assert len(results) == 1
    assert results[0]["client"] == str(c2.id)
    assert results[0]["client_phone"] == "+998902220002"

    my_resp = auth_api.get("/api/v1/debts/my/")
    assert my_resp.status_code == 200
    phones = {d["client_phone"] for d in my_resp.data["data"]}
    assert {"+998901110001", "+998902220002"} <= phones

    debt_c2 = Debt.objects.get(client=c2)
    pay = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt_c2.id), "amount": "25000", "payment_type": "NAQD"},
        format="json",
    )
    assert pay.status_code == 201
    assert pay.data["data"]["client_phone"] == "+998902220002"

    pay_list = manager_api.get("/api/v1/debt-payments/", {"search": "902220002"})
    assert pay_list.status_code == 200
    pay_rows = pay_list.data["data"]["results"]
    assert len(pay_rows) == 1
    assert pay_rows[0]["client_phone"] == "+998902220002"


@pytest.mark.django_db
def test_cancel_sale_blocked_when_linked_or_unlinked_return_exists(
    auth_api, manager_api, van_stocked
):
    from apps.clients.models import Client

    client, product = van_stocked["client"], van_stocked["product"]
    distributor = van_stocked["distributor"]

    sale1 = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, qty="10"), format="json"
    ).data["data"]
    ret1 = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id),
            "sale": sale1["id"],
            "reason": "MUDDAT",
            "restock": True,
            "items": [{"product": str(product.id), "quantity": "4", "price": "27000"}],
        },
        format="json",
    )
    assert ret1.status_code == 201

    cancel1 = manager_api.post(f"/api/v1/sales/{sale1['id']}/cancel/", {}, format="json")
    assert cancel1.status_code == 409
    assert cancel1.data["error"]["code"] == "SALE_HAS_RETURNS"
    assert VanStock.objects.get(distributor=distributor, product=product).quantity == Decimal(
        "494.000"
    )

    # Bog'lanmagan (sale=None) qaytarish ham shu mahsulotdagi yagona sotuvni bekor qilishni to'xtatadi
    client2 = Client.objects.create(
        name="Boshqa Do'kon 2", phone="+998903334455", assigned_to=distributor
    )
    sale2 = auth_api.post(
        "/api/v1/sales/", _sale_body(client2, product, qty="6"), format="json"
    ).data["data"]
    ret2 = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client2.id),
            "reason": "BRAK",
            "restock": True,
            "items": [{"product": str(product.id), "quantity": "2", "price": "27000"}],
        },
        format="json",
    )
    assert ret2.status_code == 201
    cancel2 = manager_api.post(f"/api/v1/sales/{sale2['id']}/cancel/", {}, format="json")
    assert cancel2.status_code == 409
    assert cancel2.data["error"]["code"] == "SALE_HAS_RETURNS"


@pytest.mark.django_db
def test_van_expected_quantity_excludes_cancelled_sale_return(auth_api, van_stocked):
    from apps.warehouse.services.van import van_expected_quantity

    client, product = van_stocked["client"], van_stocked["product"]
    distributor = van_stocked["distributor"]

    sale = auth_api.post(
        "/api/v1/sales/", _sale_body(client, product, qty="10"), format="json"
    ).data["data"]
    ret = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id),
            "sale": sale["id"],
            "reason": "MUDDAT",
            "restock": True,
            "items": [{"product": str(product.id), "quantity": "3", "price": "27000"}],
        },
        format="json",
    )
    assert ret.status_code == 201
    assert van_expected_quantity(distributor, product) == Decimal("493.000")

    # Bekor qilingan sotuvga bog'liq qaytarish kutilgan qoldiqqa qo'shilmaydi
    Sale.objects.filter(pk=sale["id"]).update(status="CANCELLED")
    assert van_expected_quantity(distributor, product) == Decimal("500.000")


@pytest.mark.django_db
def test_warehouse_role_permissions_and_self_only_isolation(van_stocked, expense_categories):
    from rest_framework.test import APIClient

    from apps.users.models import User

    product = van_stocked["product"]
    client = van_stocked["client"]
    wh1 = User.objects.create_user(
        phone="+998908880001", password="pass12345", full_name="Omborchi 1", role="WAREHOUSE"
    )
    wh2 = User.objects.create_user(
        phone="+998908880002", password="pass12345", full_name="Omborchi 2", role="WAREHOUSE"
    )
    VanStock.objects.create(distributor=wh1, product=product, quantity=Decimal("40"))
    VanStock.objects.create(distributor=wh2, product=product, quantity=Decimal("40"))

    api1, api2 = APIClient(), APIClient()
    api1.force_authenticate(user=wh1)
    api2.force_authenticate(user=wh2)

    # Omborchida sukut bo'yicha can_record_expenses=False -> 403 qaytaradi
    assert (
        api1.post(
            "/api/v1/expenses/",
            {
                "category": str(expense_categories["lunch"].id),
                "amount": "15000",
                "payment_source": "CASH_ON_HAND",
            },
            format="json",
        ).status_code
        == 403
    )

    # Admin can_record_expenses yoqqanda xarajat ham yozadi va self-only ajratiladi
    for wh in (wh1, wh2):
        wh.can_record_expenses = True
        wh.save(update_fields=["can_record_expenses"])

    for api_c in (api1, api2):
        sale_resp = api_c.post(
            "/api/v1/sales/",
            _sale_body(client, product, qty="5", payment="QARZ", due_date="2026-12-01"),
            format="json",
        )
        assert sale_resp.status_code == 201
        debt = Debt.objects.get(sale_id=sale_resp.data["data"]["id"])
        assert (
            api_c.post(
                "/api/v1/debt-payments/",
                {"debt": str(debt.id), "amount": "10000", "payment_type": "NAQD"},
                format="json",
            ).status_code
            == 201
        )
        assert (
            api_c.post(
                "/api/v1/sale-returns/",
                {
                    "client": str(client.id),
                    "reason": "MUDDAT",
                    "restock": True,
                    "items": [{"product": str(product.id), "quantity": "1", "price": "27000"}],
                },
                format="json",
            ).status_code
            == 201
        )
        assert (
            api_c.post(
                "/api/v1/expenses/",
                {
                    "category": str(expense_categories["lunch"].id),
                    "amount": "15000",
                    "payment_source": "CASH_ON_HAND",
                },
                format="json",
            ).status_code
            == 201
        )
        assert (
            api_c.post(
                "/api/v1/day-close/submit/",
                {
                    "warehouse": str(van_stocked["warehouse"].id),
                    "items": [],
                    "cash_handed": "0",
                },
                format="json",
            ).status_code
            == 201
        )

    assert api1.get("/api/v1/sales/").data["data"]["count"] == 1
    assert api1.get("/api/v1/debt-payments/").data["data"]["count"] == 1
    assert api1.get("/api/v1/sale-returns/").data["data"]["count"] == 1
    assert api1.get("/api/v1/expenses/").data["data"]["count"] == 1
    assert api1.get("/api/v1/wallet/").data["data"]["count"] == 1
    assert api1.get("/api/v1/day-close/").data["data"]["count"] == 1
    assert str(api1.get("/api/v1/sales/").data["data"]["results"][0]["distributor"]) == str(wh1.id)


@pytest.mark.django_db
def test_bulk_sync_enforces_granular_permissions(auth_api, van_stocked, expense_categories):
    dist = van_stocked["distributor"]
    dist.can_make_sales = False
    dist.can_record_expenses = False
    dist.can_take_orders = False
    dist.save(update_fields=["can_make_sales", "can_record_expenses", "can_take_orders"])

    ops = [
        {
            "type": "sale",
            "client_uuid": str(uuid.uuid4()),
            "payload": {
                "client": str(van_stocked["client"].id),
                "payment_type": "NAQD",
                "items": [{"product": str(van_stocked["product"].id), "quantity": "1", "price": "27000"}],
            },
        },
        {
            "type": "expense",
            "client_uuid": str(uuid.uuid4()),
            "payload": {
                "category": str(expense_categories["lunch"].id),
                "amount": "15000",
                "payment_source": "CASH_ON_HAND",
            },
        },
        {
            "type": "order_create",
            "client_uuid": str(uuid.uuid4()),
            "payload": {
                "client": str(van_stocked["client"].id),
                "payment_intent": "NAQD",
                "items": [{"product": str(van_stocked["product"].id), "quantity": "1", "price": "27000"}],
            },
        },
        {
            "type": "sale_return",
            "client_uuid": str(uuid.uuid4()),
            "payload": {
                "client": str(van_stocked["client"].id),
                "reason": "MUDDAT",
                "restock": True,
                "items": [{"product": str(van_stocked["product"].id), "quantity": "1", "price": "27000"}],
            },
        },
    ]
    resp = auth_api.post("/api/v1/sales/bulk-sync/", {"operations": ops}, format="json")
    assert resp.status_code == 200
    codes = [r["error"]["code"] for r in resp.data["data"]["results"]]
    assert all(r["status"] == "FAILED" for r in resp.data["data"]["results"])
    assert codes == [
        "SALES_FORBIDDEN",
        "EXPENSE_RECORDING_FORBIDDEN",
        "ORDER_TAKING_FORBIDDEN",
        "SALES_FORBIDDEN",
    ]


@pytest.mark.django_db
def test_recalc_debt_and_client_after_payment_removal(auth_api, van_stocked):
    """DebtPayment o'chirilganda recalc_debt_and_client qarz va mijoz balansini akt-sverkaga moslaydi."""
    from apps.sales.models import DebtPayment
    from apps.sales.services.debt import recalc_debt_and_client

    client, product = van_stocked["client"], van_stocked["product"]
    sale_resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, qty="10", payment="QARZ"),
        format="json",
    )
    assert sale_resp.status_code == 201
    debt = Debt.objects.get(sale_id=sale_resp.data["data"]["id"])

    # Ikki xil summada to'lov kiritildi
    r1 = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "50000", "payment_type": "NAQD"},
        format="json",
    )
    r2 = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "70000", "payment_type": "NAQD"},
        format="json",
    )
    assert r1.status_code == 201 and r2.status_code == 201

    # Ikkinchi to'lov o'chirildi (masalan django-admin orqali) -> avval qarz mos emas, recalc dan keyin mos
    DebtPayment.all_objects.filter(pk=r2.data["data"]["id"]).delete()
    debt.refresh_from_db()
    recalc_debt_and_client(debt)

    debt.refresh_from_db()
    client.refresh_from_db()
    assert debt.paid_amount == Decimal("50000")
    assert debt.remaining == debt.amount - Decimal("50000")
    assert client.current_debt == debt.remaining


@pytest.mark.django_db
def test_warehouse_client_advance_and_settlement_on_sale(van_stocked):
    """Omborchi mijozdan avans (ortiqcha to'lov) oladi va sotuvda undan avtomatik yechiladi."""
    from rest_framework.test import APIClient

    from apps.clients.statement import client_statement
    from apps.core.business_day import business_date
    from apps.users.constants import Role
    from apps.users.models import User

    wh = User.objects.create_user(
        phone="+998907771122", password="pass12345", full_name="Omborchi Adv", role=Role.WAREHOUSE
    )
    wh_api = APIClient()
    wh_api.force_authenticate(user=wh)

    client, product = van_stocked["client"], van_stocked["product"]
    # 1. Omborchi mijozdan 100 000 avans oladi
    adv = wh_api.post(
        f"/api/v1/clients/{client.id}/advance/",
        {"amount": "100000", "payment_type": "NAQD", "note": "Oldindan pul"},
        format="json",
    )
    assert adv.status_code == 201
    assert adv.data["data"]["advance_balance"] == "100000.00"

    # 2. Mijoz 135 000 ga mahsulot oladi (5 * 27 000) -> 100 000 avansdan, 35 000 naqd
    dist_api = APIClient()
    dist_api.force_authenticate(user=van_stocked["distributor"])
    sale_resp = dist_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, qty="5", payment="NAQD"),
        format="json",
    )
    assert sale_resp.status_code == 201
    sale_data = sale_resp.data["data"]
    assert sale_data["advance_used"] == "100000.00"
    assert sale_data["paid_amount"] == "35000.00"
    assert sale_data["debt_amount"] == "0.00"

    client.refresh_from_db()
    assert client.advance_balance == Decimal("0.00")

    today = business_date()
    stmt = client_statement(client, date_from=today, date_to=today)
    assert Decimal(stmt["closing_balance"]) == Decimal("0.00")


@pytest.mark.django_db
def test_mobile_staff_can_record_opening_debt(van_stocked):
    """Mobil xodimlar (omborchi/tarqatuvchi/zakaz oluvchi) mijozga eski qarz kirita oladi."""
    from rest_framework.test import APIClient

    from apps.users.constants import Role
    from apps.users.models import User

    agent = User.objects.create_user(
        phone="+998907773344", password="pass12345", full_name="Agent Debt", role=Role.ORDER_TAKER
    )
    api = APIClient()
    api.force_authenticate(user=agent)

    client = van_stocked["client"]
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])
    resp = api.post(
        "/api/v1/clients/opening-balance/",
        {"client": str(client.id), "amount": "75000", "note": "Eski qarz"},
        format="json",
    )
    assert resp.status_code == 201
    client.refresh_from_db()
    assert client.current_debt == Decimal("75000.00")


@pytest.mark.django_db
def test_super_admin_cancels_debt_payment_within_24h_and_restores_debt(auth_api, manager_api, van_stocked):
    """SuperAdmin 24 soat ichidagi qarz to'lovini bekor qilib mijoz qarzini tiklaydi; 24 soatdan keyin bloklanadi."""
    from datetime import timedelta

    from django.utils import timezone
    from rest_framework.test import APIClient

    from apps.sales.models import Debt, DebtPayment
    from apps.users.constants import Role
    from apps.users.models import User
    from apps.wallet.models import DistributorWallet

    client, product = van_stocked["client"], van_stocked["product"]
    sale_resp = auth_api.post(
        "/api/v1/sales/",
        _sale_body(client, product, qty="2", price="50000", payment="QARZ"),
        format="json",
    )
    assert sale_resp.status_code == 201
    debt = Debt.objects.get(client=client)
    assert debt.remaining == Decimal("100000.00")

    pay_resp = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "60000", "payment_type": "NAQD", "note": "Xato"},
        format="json",
    )
    assert pay_resp.status_code == 201
    pid = pay_resp.data["data"]["id"]

    client.refresh_from_db()
    debt.refresh_from_db()
    wallet = DistributorWallet.objects.get(distributor=van_stocked["distributor"])
    assert client.current_debt == Decimal("40000.00")
    assert debt.remaining == Decimal("40000.00")
    assert debt.status == "PARTIAL"
    assert wallet.balance == Decimal("60000.00")

    # Manager / Distributor bekor qila olmaydi -> 403
    assert manager_api.post(f"/api/v1/debt-payments/{pid}/cancel/").status_code == 403
    assert auth_api.post(f"/api/v1/debt-payments/{pid}/cancel/").status_code == 403

    # SuperAdmin 24 soat ichida bekor qiladi -> qarz va hamyon avvalgi holiga qaytadi
    sa = User.objects.create_user(
        phone="+998900000099", password="pass12345", full_name="SA", role=Role.SUPER_ADMIN
    )
    sa_api = APIClient()
    sa_api.force_authenticate(user=sa)

    cancel_resp = sa_api.post(f"/api/v1/debt-payments/{pid}/cancel/", {"reason": "Xato kiritilgan"}, format="json")
    assert cancel_resp.status_code == 200

    client.refresh_from_db()
    debt.refresh_from_db()
    wallet.refresh_from_db()
    assert client.current_debt == Decimal("100000.00")
    assert debt.remaining == Decimal("100000.00")
    assert debt.paid_amount == Decimal("0.00")
    assert debt.status == "ACTIVE"
    assert wallet.balance == Decimal("0.00")

    # 24 soatdan o'tgan to'lov bekor qilinmaydi -> 409 CANCEL_WINDOW_EXPIRED
    pay2 = auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "20000", "payment_type": "PLASTIK"},
        format="json",
    )
    assert pay2.status_code == 201
    p2_id = pay2.data["data"]["id"]
    DebtPayment.objects.filter(pk=p2_id).update(created_at=timezone.now() - timedelta(hours=25))

    expired = sa_api.post(f"/api/v1/debt-payments/{p2_id}/cancel/")
    assert expired.status_code == 409
    assert expired.data["error"]["code"] == "CANCEL_WINDOW_EXPIRED"


@pytest.mark.django_db
def test_debts_by_client_aggregates_and_fifo_payment(auth_api, manager_api, van_stocked):
    import uuid
    from decimal import Decimal

    from apps.sales.models import Debt
    from apps.sales.services.debt import create_opening_debt

    client, product = van_stocked["client"], van_stocked["product"]
    user = van_stocked["distributor"]

    create_opening_debt(
        client=client, amount=Decimal("100000"), note="Eski qarz", user=user
    )
    sale_resp = auth_api.post(
        "/api/v1/sales/",
        {
            "client": str(client.id),
            "payment_type": "QARZ",
            "due_date": "2026-12-01",
            "items": [{"product": str(product.id), "quantity": "2", "price": "25000"}],
        },
        format="json",
    )
    assert sale_resp.status_code == 201

    agg_resp = manager_api.get("/api/v1/debts/by-client/", {"search": client.name})
    assert agg_resp.status_code == 200
    rows = agg_resp.data["data"]["results"]
    assert len(rows) == 1
    assert rows[0]["client"] == str(client.id)
    assert rows[0]["debt_count"] == 2
    assert Decimal(rows[0]["remaining"]) == Decimal("150000.00")

    pay_uuid = str(uuid.uuid4())
    pay_resp = auth_api.post(
        "/api/v1/debt-payments/",
        {
            "client": str(client.id),
            "amount": "120000",
            "payment_type": "NAQD",
            "client_uuid": pay_uuid,
        },
        format="json",
    )
    assert pay_resp.status_code == 201

    # Idempotency check
    dup_resp = auth_api.post(
        "/api/v1/debt-payments/",
        {
            "client": str(client.id),
            "amount": "120000",
            "payment_type": "NAQD",
            "client_uuid": pay_uuid,
        },
        format="json",
    )
    assert dup_resp.status_code == 200

    client.refresh_from_db()
    assert client.current_debt == Decimal("30000.00")
    assert Debt.objects.filter(client=client, remaining__gt=0).count() == 1


@pytest.mark.django_db
def test_cancel_client_debt_payment_reverses_all_split_rows(auth_api, van_stocked):
    """Mijoz qarzi bir nechta qatorga bo'lib to'langanda bekor qilish barcha qatorlarni qaytaradi."""
    import uuid
    from decimal import Decimal

    from rest_framework.test import APIClient

    from apps.sales.models import DebtPayment
    from apps.sales.services.debt import collect_client_debt_payment, create_opening_debt
    from apps.users.constants import Role
    from apps.users.models import User
    from apps.wallet.models import DistributorWallet

    client = van_stocked["client"]
    dist = van_stocked["distributor"]

    d1 = create_opening_debt(client=client, amount=Decimal("100000"), note="Qarz 1", user=dist)
    d2 = create_opening_debt(client=client, amount=Decimal("50000"), note="Qarz 2", user=dist)

    res = collect_client_debt_payment(
        client=client,
        amount=Decimal("120000"),
        collected_by=dist,
        payment_type="NAQD",
        client_uuid=str(uuid.uuid4()),
    )
    assert res.total_amount == Decimal("120000")
    assert DebtPayment.objects.filter(collection_id=res.payment.collection_id).count() == 2

    wallet = DistributorWallet.objects.get(distributor=dist)
    assert wallet.balance == Decimal("120000.00")

    sa = User.objects.create_user(
        phone="+998900000098", password="pass12345", full_name="SA 98", role=Role.SUPER_ADMIN
    )
    sa_api = APIClient()
    sa_api.force_authenticate(user=sa)
    cancel_resp = sa_api.post(
        f"/api/v1/debt-payments/{res.payment.id}/cancel/",
        {"reason": "Ikki qator bekor"},
        format="json",
    )
    assert cancel_resp.status_code == 200

    client.refresh_from_db()
    d1.refresh_from_db()
    d2.refresh_from_db()
    wallet.refresh_from_db()
    assert client.current_debt == Decimal("150000.00")
    assert d1.remaining == Decimal("100000.00")
    assert d2.remaining == Decimal("50000.00")
    assert wallet.balance == Decimal("0.00")
    assert DebtPayment.objects.filter(collection_id=res.payment.collection_id).count() == 0


@pytest.mark.django_db
def test_bulk_sync_order_create_missing_product_returns_not_found(van_stocked):
    """bulk-sync order_create o'chirilgan/noma'lum mahsulotda INTERNAL emas, NOT_FOUND qaytaradi."""
    import uuid

    from rest_framework.test import APIClient

    from apps.users.models import User

    agent = User.objects.create_user(
        phone="+998907770093", password="pass12345", full_name="Agent 93",
        role="ORDER_TAKER", can_take_orders=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)
    client = van_stocked["client"]
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])

    resp = agent_api.post(
        "/api/v1/sales/bulk-sync/",
        {
            "operations": [
                {
                    "type": "order_create",
                    "client_uuid": str(uuid.uuid4()),
                    "payload": {
                        "client": str(client.id),
                        "items": [{"product": str(uuid.uuid4()), "quantity": "1", "price": "1000"}],
                    },
                }
            ]
        },
        format="json",
    )
    assert resp.status_code == 200
    result = resp.data["data"]["results"][0]
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "NOT_FOUND"


@pytest.mark.django_db
def test_debts_by_client_sql_pagination_ordering_and_filters(manager_api, van_stocked):
    """by_client SQL guruhlash, status filtri, null muddat tartibi va sahifalashni saqlaydi."""
    from datetime import date
    from decimal import Decimal

    from apps.clients.models import Client
    from apps.sales.models import Debt

    dist = van_stocked["distributor"]
    c_alpha = Client.objects.create(name="Alpha Shop", assigned_to=dist)
    c_beta = Client.objects.create(name="Beta Shop", assigned_to=dist)
    c_paid = Client.objects.create(name="Paid Shop", assigned_to=dist)

    d_alpha = Debt.objects.create(
        client=c_alpha, amount=Decimal("100000"), remaining=Decimal("100000"),
        due_date=None, status="ACTIVE",
    )
    Debt.objects.create(
        client=c_beta, amount=Decimal("200000"), paid_amount=Decimal("50000"),
        remaining=Decimal("150000"), due_date=date(2026, 10, 1), status="OVERDUE",
    )
    Debt.objects.create(
        client=c_paid, amount=Decimal("80000"), paid_amount=Decimal("80000"),
        remaining=Decimal("0"), due_date=date(2026, 9, 15), status="PAID",
    )

    page1 = manager_api.get("/api/v1/debts/by-client/", {"only_open": "1", "page_size": 1, "page": 1})
    assert page1.status_code == 200
    assert page1.data["data"]["count"] == 2
    assert page1.data["data"]["results"][0]["client_name"] == "Beta Shop"
    assert page1.data["data"]["results"][0]["status"] == "OVERDUE"

    page2 = manager_api.get("/api/v1/debts/by-client/", {"only_open": "1", "page_size": 1, "page": 2})
    assert page2.status_code == 200
    assert page2.data["data"]["results"][0]["client_name"] == "Alpha Shop"
    assert page2.data["data"]["results"][0]["due_date"] is None
    assert page2.data["data"]["results"][0]["primary_debt_id"] == str(d_alpha.id)

    paid_only = manager_api.get("/api/v1/debts/by-client/", {"status": "PAID"})
    assert [r["client_name"] for r in paid_only.data["data"]["results"]] == ["Paid Shop"]


@pytest.mark.django_db
def test_resolve_conflict_deducts_client_advance(van_stocked):
    """CONFLICT sotuv qabul qilinganda mijozning mavjud avansidan yechiladi."""
    from decimal import Decimal

    from apps.clients.services import record_client_advance
    from apps.sales.constants import PaymentType, SaleStatus
    from apps.sales.services.sale import SaleLine, create_sale, resolve_conflict
    from apps.warehouse.services.van import van_apply

    client, product = van_stocked["client"], van_stocked["product"]
    product.refresh_from_db()
    dist = van_stocked["distributor"]

    record_client_advance(
        client=client, amount=Decimal("100000"), payment_type="NAQD", user=dist
    )

    # Mashinada 10 dona qoldirib, 12 dona sotamiz -> offline sotuv CONFLICT (avval avans yechilmaydi)
    van_apply(distributor=dist, product=product, quantity=Decimal("-490"))
    res = create_sale(
        distributor=dist,
        client=client,
        payment_type=PaymentType.DEBT,
        lines=[SaleLine(product=product, quantity=Decimal("12"), price=Decimal("25000"))],
        strict=False,
    )
    assert res.sale.status == SaleStatus.CONFLICT
    assert res.sale.advance_used == Decimal("0")
    client.refresh_from_db()
    assert client.advance_balance == Decimal("100000.00")

    # Mashina to'ldirilgach admin ziddiyatni qabul qiladi -> 100 000 avans + 200 000 qarz
    van_apply(distributor=dist, product=product, quantity=Decimal("20"))
    resolved = resolve_conflict(res.sale, accept=True, user=dist)
    assert resolved.advance_used == Decimal("100000.00")
    assert resolved.debt_amount == Decimal("200000.00")
    client.refresh_from_db()
    assert client.advance_balance == Decimal("0.00")
    assert client.current_debt == Decimal("200000.00")


@pytest.mark.django_db
def test_collect_debt_payment_avoids_outer_join_on_select_for_update(auth_api, van_stocked):
    """PostgreSQL da `Debt.select_for_update` nullable `sale` outer join qilmasin."""
    import uuid

    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.sales.services.debt import create_opening_debt

    client = van_stocked["client"]
    dist = van_stocked["distributor"]
    create_opening_debt(client=client, amount=Decimal("100000"), user=dist)

    with CaptureQueriesContext(connection) as ctx:
        resp = auth_api.post(
            "/api/v1/sales/bulk-sync/",
            {
                "operations": [
                    {
                        "type": "debt_payment",
                        "client_uuid": str(uuid.uuid4()),
                        "payload": {
                            "client": str(client.id),
                            "amount": "40000",
                            "payment_type": "NAQD",
                        },
                    }
                ]
            },
            format="json",
        )
    assert resp.status_code == 200
    result = resp.data["data"]["results"][0]
    assert result["status"] == "SENT", result
    client.refresh_from_db()
    assert client.current_debt == Decimal("60000.00")

    debt_queries = [
        q["sql"] for q in ctx.captured_queries if 'FROM "sales_debt"' in q["sql"]
    ]
    assert debt_queries
    assert not any("LEFT OUTER JOIN" in sql for sql in debt_queries)


@pytest.mark.django_db
def test_bulk_sync_validation_and_concurrent_duplicate(auth_api, van_stocked):
    """Yetishmayotgan payload maydoni VALIDATION_ERROR, parallel IntegrityError esa DUPLICATE beradi."""
    import uuid
    from unittest.mock import patch

    from django.db import IntegrityError

    from apps.sales.models import Sale
    from apps.sales.services.sale import SaleLine, create_sale

    # 1. Yetishmayotgan maydon -> INTERNAL emas, VALIDATION_ERROR
    bad_resp = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {"operations": [{"type": "sale", "client_uuid": str(uuid.uuid4()), "payload": {}}]},
        format="json",
    )
    assert bad_resp.status_code == 200
    assert bad_resp.data["data"]["results"][0]["status"] == "FAILED"
    assert bad_resp.data["data"]["results"][0]["error"]["code"] == "VALIDATION_ERROR"

    # 2. Parallel worker IntegrityError -> DUPLICATE
    dup_uuid = str(uuid.uuid4())
    existing = create_sale(
        distributor=van_stocked["distributor"],
        client=van_stocked["client"],
        payment_type="NAQD",
        lines=[SaleLine(product=van_stocked["product"], quantity=Decimal("1"), price=Decimal("25000"))],
        client_uuid=dup_uuid,
    ).sale
    def _raise_dup(*_args, **_kwargs):
        raise IntegrityError("duplicate")

    with patch.dict("apps.sales.services.sync._HANDLERS", {"sale": _raise_dup}):
        dup_resp = auth_api.post(
            "/api/v1/sales/bulk-sync/",
            {"operations": [{"type": "sale", "client_uuid": dup_uuid, "payload": {}}]},
            format="json",
        )
    assert dup_resp.status_code == 200
    assert dup_resp.data["data"]["results"][0] == {
        "client_uuid": dup_uuid,
        "status": "DUPLICATE",
        "server_id": str(existing.id),
    }
    assert Sale.objects.filter(client_uuid=dup_uuid).count() == 1




