"""v4 T1 — Buyurtma (zakaz) oqimi va ikki bosqichli maosh.

Qamrov: idempotentlik, fulfill → Sale, qisman yetkazish, order/delivery komissiyasi,
legacy fallback, bekor qilish, rol ruxsatlari.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.business_day import business_date
from apps.orders.constants import OrderStatus
from apps.orders.models import Order
from apps.orders.services import (
    OrderLine,
    approve_order,
    create_order,
    fulfill_order,
)
from apps.orders.services.order import FulfillLine
from apps.payroll.services import calculate_payroll, payroll_matches_formula

DAY = business_date()
PERIOD = DAY.replace(day=1)


@pytest.fixture
def agent(db):
    """Zakaz oluvchi — order foizi 4%, yetkazish foizi 0."""
    from apps.users.models import DistributorProfile, User

    user = User.objects.create_user(
        phone="+998901230000", password="pass12345", full_name="Zakaz Agenti",
        role="DISTRIBUTOR",
    )
    DistributorProfile.objects.create(
        user=user, order_commission_percent="4", delivery_commission_percent="0",
    )
    return user


@pytest.fixture
def deliverer(distributor):
    """van_stocked ichidagi tarqatuvchi — yetkazish 3%, zakaz 1%."""
    p = distributor.distributor_profile
    p.commission_percent = Decimal("0")
    p.order_commission_percent = Decimal("1")
    p.delivery_commission_percent = Decimal("3")
    p.save()
    return distributor


def _product(product):
    from apps.catalog.models import Product

    return Product.objects.select_related("category", "unit").get(pk=product.pk)


def _make_order(client, taken_by, product, qty="10", price="27000", day=DAY):
    return create_order(
        client=client, taken_by=taken_by,
        lines=[OrderLine(product=_product(product), quantity=Decimal(qty),
                         price=Decimal(price))],
        date=day, payment_intent="NAQD", place=True,
    ).order


# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_order_is_idempotent(agent, van_stocked):
    uuid = "11111111-1111-1111-1111-111111111111"
    kw = dict(
        client=van_stocked["client"], taken_by=agent,
        lines=[OrderLine(product=_product(van_stocked["product"]),
                         quantity=Decimal("5"), price=Decimal("27000"))],
        date=DAY, client_uuid=uuid,
    )
    first = create_order(**kw)
    assert first.created and not first.duplicate
    for _ in range(4):
        again = create_order(**kw)
        assert again.duplicate and again.order.id == first.order.id
    assert Order.objects.filter(client_uuid=uuid).count() == 1


@pytest.mark.django_db
def test_fulfill_creates_linked_sale_and_reduces_van_stock(agent, deliverer,
                                                           van_stocked):
    from apps.warehouse.models import VanStock

    order = _make_order(van_stocked["client"], agent, van_stocked["product"], qty="10")
    approve_order(order)

    before = VanStock.objects.get(
        distributor=deliverer, product=van_stocked["product"]
    ).quantity
    result = fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("10"))],
        distributor=deliverer, payment_type="NAQD",
    )
    order.refresh_from_db()
    after = VanStock.objects.get(
        distributor=deliverer, product=van_stocked["product"]
    ).quantity

    assert result.sale.order_id == order.id
    assert result.sale.distributor_id == deliverer.id
    assert before - after == Decimal("10")
    assert order.status == OrderStatus.DELIVERED
    assert order.items.first().delivered_quantity == Decimal("10")


@pytest.mark.django_db
def test_partial_delivery(agent, deliverer, van_stocked):
    order = _make_order(van_stocked["client"], agent, van_stocked["product"], qty="10")
    approve_order(order)
    fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("6"))],
        distributor=deliverer, payment_type="NAQD",
    )
    order.refresh_from_db()
    assert order.status == OrderStatus.PARTIALLY_DELIVERED
    assert order.items.first().delivered_quantity == Decimal("6")


@pytest.mark.django_db
def test_two_stage_commission_split(agent, deliverer, van_stocked):
    """agent zakaz oldi (4%), deliverer yetkazdi (3%). 270 000 so'mlik sotuv."""
    order = _make_order(van_stocked["client"], agent, van_stocked["product"],
                        qty="10", price="27000")
    approve_order(order)
    fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("10"))],
        distributor=deliverer, payment_type="NAQD",
    )

    agent_pr = calculate_payroll(distributor=agent, period=PERIOD)
    assert agent_pr.order_commission_amount == Decimal("10800.00")   # 4% × 270 000
    assert agent_pr.delivery_commission_amount == Decimal("0.00")
    assert agent_pr.commission_amount == Decimal("10800.00")
    assert agent_pr.details.filter(role="ORDER").count() == 1
    assert payroll_matches_formula(agent_pr)

    deliv_pr = calculate_payroll(distributor=deliverer, period=PERIOD)
    assert deliv_pr.delivery_commission_amount == Decimal("8100.00")  # 3% × 270 000
    assert deliv_pr.order_commission_amount == Decimal("0.00")        # zakazni agent oldi
    assert deliv_pr.total_sales == Decimal("270000.00")
    assert payroll_matches_formula(deliv_pr)


@pytest.mark.django_db
def test_direct_sale_pays_both_stages_to_seller(deliverer, van_stocked):
    """Order'siz sotuv — sotuvchi ham zakaz (1%), ham yetkazish (3%) foizini oladi."""
    from apps.sales.services.sale import SaleLine, create_sale

    create_sale(
        distributor=deliverer, client=van_stocked["client"], payment_type="NAQD",
        lines=[SaleLine(product=_product(van_stocked["product"]),
                        quantity=Decimal("10"), price=Decimal("27000"))],
        date=DAY,
    )
    pr = calculate_payroll(distributor=deliverer, period=PERIOD)
    assert pr.order_commission_amount == Decimal("2700.00")     # 1%
    assert pr.delivery_commission_amount == Decimal("8100.00")  # 3%
    assert pr.commission_amount == Decimal("10800.00")
    assert payroll_matches_formula(pr)


@pytest.mark.django_db
def test_legacy_single_percent_still_works(distributor, van_stocked):
    """Yangi foizlar 0, eski commission_percent=5 → faqat yetkazishga qo'llanadi."""
    from apps.sales.services.sale import SaleLine, create_sale

    p = distributor.distributor_profile
    p.commission_percent = Decimal("5")
    p.order_commission_percent = Decimal("0")
    p.delivery_commission_percent = Decimal("0")
    p.save()

    create_sale(
        distributor=distributor, client=van_stocked["client"], payment_type="NAQD",
        lines=[SaleLine(product=_product(van_stocked["product"]),
                        quantity=Decimal("10"), price=Decimal("27000"))],
        date=DAY,
    )
    pr = calculate_payroll(distributor=distributor, period=PERIOD)
    assert pr.delivery_commission_amount == Decimal("13500.00")  # 5% × 270 000
    assert pr.order_commission_amount == Decimal("0.00")
    assert payroll_matches_formula(pr)


@pytest.mark.django_db
def test_cancelled_order_earns_no_commission(agent, deliverer, van_stocked):
    from apps.orders.services import cancel_order

    order = _make_order(van_stocked["client"], agent, van_stocked["product"])
    approve_order(order)
    cancel_order(order, reason="mijoz rad etdi")
    order.refresh_from_db()
    assert order.status == OrderStatus.CANCELLED

    pr = calculate_payroll(distributor=agent, period=PERIOD)
    assert pr.commission_amount == Decimal("0.00")


@pytest.mark.django_db
def test_cannot_cancel_after_sale(agent, deliverer, van_stocked):
    from apps.core.exceptions import BusinessError
    from apps.orders.services import cancel_order

    order = _make_order(van_stocked["client"], agent, van_stocked["product"])
    approve_order(order)
    fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("10"))],
        distributor=deliverer, payment_type="NAQD",
    )
    with pytest.raises(BusinessError):
        cancel_order(order, reason="kech")


# --------------------------------------------------------------------------- #
#  API + rol ruxsatlari
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_distributor_sees_only_related_orders(auth_api, agent, van_stocked,
                                              routed_clients):
    """auth_api = van_stocked tarqatuvchisi. agent olgan buyurtmani ko'rmasligi kerak."""
    _make_order(routed_clients["other_client"], agent, van_stocked["product"])
    resp = auth_api.get("/api/v1/orders/")
    assert resp.status_code == 200
    assert resp.data["data"]["count"] == 0


@pytest.mark.django_db
def test_order_create_and_fulfill_via_api(admin_api, auth_api, agent, deliverer,
                                          van_stocked):
    product = _product(van_stocked["product"])
    create = auth_api.post(
        "/api/v1/orders/",
        {
            "client": str(van_stocked["client"].id),
            "taken_by": str(agent.id),
            "items": [{"product": str(product.id), "quantity": "10", "price": "27000"}],
            "payment_intent": "NAQD",
        },
        format="json",
    )
    assert create.status_code == 201, create.data
    order_id = create.data["data"]["id"]

    admin_api.post(f"/api/v1/orders/{order_id}/approve/")

    order = Order.objects.get(pk=order_id)
    ff = auth_api.post(
        f"/api/v1/orders/{order_id}/fulfill/",
        {
            "lines": [
                {"item": str(order.items.first().id), "delivered_quantity": "10"}
            ],
            "distributor": str(deliverer.id),
            "payment_type": "NAQD",
        },
        format="json",
    )
    assert ff.status_code == 201, ff.data
    assert str(ff.data["data"]["sale"]["order"]) == str(order_id)


# --------------------------------------------------------------------------- #
#  v4-5 integratsiya — 360°, integrity, telegram
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_360_card_has_orders_and_commission_split(admin_api, agent, deliverer,
                                                  van_stocked):
    from apps.core.business_day import business_date

    today = business_date()
    period_start = today.replace(day=1)
    order = _make_order(van_stocked["client"], agent, van_stocked["product"],
                        qty="10", price="27000", day=today)
    approve_order(order)
    fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("10"))],
        distributor=deliverer, payment_type="NAQD",
    )
    calculate_payroll(distributor=deliverer, period=period_start)

    resp = admin_api.get(
        f"/api/v1/reports/distributor/{deliverer.id}/full/?preset=month"
    )
    assert resp.status_code == 200, resp.data
    data = resp.data["data"]
    assert "orders" in data
    assert data["orders"]["delivered_count"] == 1
    assert data["payroll"]["delivery_commission"] == "8100.00"
    assert data["payroll"]["order_commission"] == "0.00"

    agent_card = admin_api.get(
        f"/api/v1/reports/distributor/{agent.id}/full/?preset=month"
    )
    assert agent_card.data["data"]["orders"]["taken_count"] == 1


@pytest.mark.django_db
def test_order_total_integrity_check_and_fix(agent, van_stocked):
    from apps.core.services.integrity import (
        apply_integrity_fix,
        run_integrity_check,
    )

    order = _make_order(van_stocked["client"], agent, van_stocked["product"])
    Order.objects.filter(pk=order.pk).update(total_amount=Decimal("999999"))

    result = run_integrity_check()
    order_mm = [m for m in result["mismatches"] if m["kind"] == "order_total"]
    assert len(order_mm) == 1
    apply_integrity_fix(order_mm[0])

    order.refresh_from_db()
    assert order.total_amount == Decimal("270000.00")  # 10 × 27000
    assert run_integrity_check()["ok"]


@pytest.mark.django_db
def test_telegram_digest_includes_orders(agent, van_stocked):
    from apps.telegram_bot.services.digest import build_today_summary

    order = _make_order(van_stocked["client"], agent, van_stocked["product"])
    approve_order(order)
    text = build_today_summary(day=DAY)
    assert "Buyurtmalar:" in text


# --------------------------------------------------------------------------- #
#  Offline outbox (bulk-sync)
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_offline_order_create_and_fulfill(auth_api, deliverer, van_stocked):
    product = _product(van_stocked["product"])
    uuid = "22222222-2222-2222-2222-222222222222"
    resp = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {"operations": [{
            "type": "order_create", "client_uuid": uuid,
            "payload": {
                "client": str(van_stocked["client"].id),
                "payment_intent": "NAQD",
                "items": [{"product": str(product.id), "quantity": "10",
                           "price": "27000"}],
            },
        }]},
        format="json",
    )
    assert resp.status_code == 200, resp.data
    r0 = resp.data["data"]["results"][0]
    assert r0["status"] == "SENT"
    order_id = r0["server_id"]

    # dublikat — jimgina DUPLICATE
    dup = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {"operations": [{"type": "order_create", "client_uuid": uuid,
                         "payload": {"client": str(van_stocked["client"].id),
                                     "items": []}}]},
        format="json",
    )
    assert dup.data["data"]["results"][0]["status"] == "DUPLICATE"
    assert Order.objects.filter(client_uuid=uuid).count() == 1

    order = Order.objects.get(pk=order_id)
    approve_order(order)

    sale_uuid = "33333333-3333-3333-3333-333333333333"
    ff = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {"operations": [{
            "type": "order_fulfill", "client_uuid": sale_uuid,
            "payload": {
                "order": order_id,
                "payment_type": "NAQD",
                "lines": [{"item": str(order.items.first().id),
                           "delivered_quantity": "10"}],
            },
        }]},
        format="json",
    )
    assert ff.status_code == 200, ff.data
    assert ff.data["data"]["results"][0]["status"] == "SENT"
    order.refresh_from_db()
    assert order.status == OrderStatus.DELIVERED


@pytest.mark.django_db
def test_fulfill_distributor_override_ignored_for_distributor(
    admin_api, auth_api, agent, distributor, van_stocked, routed_clients
):
    """H2 regressiya: tarqatuvchi `fulfill` da begona `distributor` yuborsa,
    u e'tiborsiz qoldiriladi va sotuv chaqiruvchining o'ziga bog'lanadi —
    aks holda boshqa tarqatuvchining qoldig'i/hamyoni manipulyatsiya qilinardi."""
    from apps.sales.models import Sale

    product = _product(van_stocked["product"])
    create = auth_api.post(
        "/api/v1/orders/",
        {
            "client": str(van_stocked["client"].id),
            "taken_by": str(agent.id),
            "items": [{"product": str(product.id), "quantity": "5", "price": "27000"}],
            "payment_intent": "NAQD",
        },
        format="json",
    )
    assert create.status_code == 201, create.data
    order_id = create.data["data"]["id"]
    admin_api.post(f"/api/v1/orders/{order_id}/approve/")

    order = Order.objects.get(pk=order_id)
    ff = auth_api.post(
        f"/api/v1/orders/{order_id}/fulfill/",
        {
            "lines": [
                {"item": str(order.items.first().id), "delivered_quantity": "5"}
            ],
            "distributor": str(routed_clients["other_distributor"].id),
            "payment_type": "NAQD",
        },
        format="json",
    )
    assert ff.status_code == 201, ff.data
    sale = Sale.objects.get(order_id=order_id)
    assert sale.distributor_id == distributor.id
    assert sale.distributor_id != routed_clients["other_distributor"].id


@pytest.mark.django_db
def test_distributor_cannot_order_for_client_off_own_route(
    auth_api, van_stocked, routed_clients
):
    product = _product(van_stocked["product"])
    resp = auth_api.post(
        "/api/v1/orders/",
        {
            "client": str(routed_clients["other_client"].id),
            "items": [{"product": str(product.id), "quantity": "5", "price": "27000"}],
            "payment_intent": "NAQD",
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "CLIENT_NOT_ON_ROUTE"


@pytest.mark.django_db
def test_warehouse_can_create_order_and_sale(client, van_stocked):
    """Omborchi buyurtma olish va tarqatish (sotuv) qila olishi tekshiruvi."""
    from rest_framework.test import APIClient

    from apps.users.models import User

    warehouse_user = User.objects.create_user(
        phone="+998909990001", password="pass12345", full_name="Omborchi Akrom",
        role="WAREHOUSE",
    )
    wh_api = APIClient()
    wh_api.force_authenticate(user=warehouse_user)

    product = _product(van_stocked["product"])
    # 1. Omborchi buyurtma yaratadi
    resp_order = wh_api.post(
        "/api/v1/orders/",
        {
            "client": str(van_stocked["client"].id),
            "items": [{"product": str(product.id), "quantity": "3", "price": "25000"}],
            "payment_intent": "NAQD",
        },
        format="json",
    )
    assert resp_order.status_code == 201, resp_order.data
    order_data = resp_order.data["data"]
    assert order_data["taken_by_name"] == "Omborchi Akrom"

    # 2. Omborchi o'z buyurtmalarini ko'radi
    resp_my = wh_api.get("/api/v1/orders/my-to-take/")
    assert resp_my.status_code == 200
    assert len(resp_my.data["data"]) >= 1


@pytest.mark.django_db
def test_order_fulfill_rejects_unknown_line_id(admin_api, auth_api, distributor, van_stocked):
    import uuid

    order = _make_order(van_stocked["client"], distributor, van_stocked["product"], qty="5")
    approve_order(order)

    bad_item_id = str(uuid.uuid4())
    resp = auth_api.post(
        f"/api/v1/orders/{order.id}/fulfill/",
        {
            "lines": [{"item": bad_item_id, "delivered_quantity": "5"}],
            "payment_type": "NAQD",
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.data["error"]["code"] == "ORDER_LINE_NOT_FOUND"

    sync_resp = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {
            "operations": [
                {
                    "type": "order_fulfill",
                    "client_uuid": str(uuid.uuid4()),
                    "payload": {
                        "order": str(order.id),
                        "payment_type": "NAQD",
                        "lines": [{"item": bad_item_id, "delivered_quantity": "5"}],
                    },
                }
            ]
        },
        format="json",
    )
    assert sync_resp.status_code == 200
    res = sync_resp.data["data"]["results"][0]
    assert res["status"] == "FAILED"
    assert res["error"]["code"] == "ORDER_LINE_NOT_FOUND"


@pytest.mark.django_db
def test_order_fulfill_conflict_and_resolve_flow(admin_api, auth_api, distributor, van_stocked):
    import uuid

    from apps.warehouse.models import VanStock

    # 600 dona buyurtma, mashinada esa 500 dona bor -> CONFLICT
    order1 = _make_order(van_stocked["client"], distributor, van_stocked["product"], qty="600")
    approve_order(order1)
    sync1 = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {
            "operations": [
                {
                    "type": "order_fulfill",
                    "client_uuid": str(uuid.uuid4()),
                    "payload": {
                        "order": str(order1.id),
                        "payment_type": "NAQD",
                        "lines": [
                            {"item": str(order1.items.first().id), "delivered_quantity": "600"}
                        ],
                    },
                }
            ]
        },
        format="json",
    )
    r1 = sync1.data["data"]["results"][0]
    assert r1["status"] == "CONFLICT"
    order1.refresh_from_db()
    assert order1.status == OrderStatus.APPROVED
    assert order1.items.first().delivered_quantity == Decimal("0")

    # Rad etilganda ham buyurtma yetkazilmaganicha qoladi
    rej = admin_api.post(f"/api/v1/sales/{r1['server_id']}/resolve/", {"accept": False}, format="json")
    assert rej.status_code == 200
    order1.refresh_from_db()
    assert order1.status == OrderStatus.APPROVED
    assert order1.items.first().delivered_quantity == Decimal("0")

    # 2-buyurtma: konflikt, keyin mashina qoldig'i to'ldirilib tasdiqlanadi (accept=True)
    order2 = _make_order(van_stocked["client"], distributor, van_stocked["product"], qty="600")
    approve_order(order2)
    sync2 = auth_api.post(
        "/api/v1/sales/bulk-sync/",
        {
            "operations": [
                {
                    "type": "order_fulfill",
                    "client_uuid": str(uuid.uuid4()),
                    "payload": {
                        "order": str(order2.id),
                        "payment_type": "NAQD",
                        "lines": [
                            {"item": str(order2.items.first().id), "delivered_quantity": "600"}
                        ],
                    },
                }
            ]
        },
        format="json",
    )
    r2 = sync2.data["data"]["results"][0]
    assert r2["status"] == "CONFLICT"

    VanStock.objects.filter(
        distributor=distributor, product=van_stocked["product"]
    ).update(quantity=Decimal("700"))
    acc = admin_api.post(f"/api/v1/sales/{r2['server_id']}/resolve/", {"accept": True}, format="json")
    assert acc.status_code == 200
    order2.refresh_from_db()
    assert order2.status == OrderStatus.DELIVERED
    assert order2.items.first().delivered_quantity == Decimal("600.000")


@pytest.mark.django_db
def test_cancel_delivered_order_sale_reverts_order_status_and_qty(
    admin_api, distributor, van_stocked
):
    order = _make_order(van_stocked["client"], distributor, van_stocked["product"], qty="10")
    approve_order(order)
    res = fulfill_order(
        order,
        [FulfillLine(item=order.items.first(), delivered_quantity=Decimal("10"))],
        distributor=distributor,
        payment_type="NAQD",
    )
    order.refresh_from_db()
    assert order.status == OrderStatus.DELIVERED
    assert order.items.first().delivered_quantity == Decimal("10.000")

    cancel_resp = admin_api.post(
        f"/api/v1/sales/{res.sale.id}/cancel/", {"reason": "Noto'g'ri yetkazildi"}, format="json"
    )
    assert cancel_resp.status_code == 200
    order.refresh_from_db()
    assert order.status == OrderStatus.APPROVED
    assert order.items.first().delivered_quantity == Decimal("0.000")


@pytest.mark.django_db
def test_warehouse_order_place_and_cancel_ownership(admin_api, van_stocked):
    from rest_framework.test import APIClient

    from apps.users.models import User

    wh1 = User.objects.create_user(
        phone="+998907770011", password="pass12345", full_name="Ombor 1", role="WAREHOUSE"
    )
    wh2 = User.objects.create_user(
        phone="+998907770012", password="pass12345", full_name="Ombor 2", role="WAREHOUSE"
    )
    api1, api2 = APIClient(), APIClient()
    api1.force_authenticate(user=wh1)
    api2.force_authenticate(user=wh2)

    product = _product(van_stocked["product"])
    created = api1.post(
        "/api/v1/orders/",
        {
            "client": str(van_stocked["client"].id),
            "items": [{"product": str(product.id), "quantity": "2", "price": "27000"}],
            "payment_intent": "NAQD",
            "place": False,
        },
        format="json",
    )
    assert created.status_code == 201
    oid = created.data["data"]["id"]

    # Boshqa omborchi begona buyurtmani yubora olmaydi ham, bekor qila olmaydi ham
    assert api2.post(f"/api/v1/orders/{oid}/place/").status_code == 403
    assert api2.post(f"/api/v1/orders/{oid}/cancel/", {}, format="json").status_code == 403

    # O'zi yuboradi -> admin tasdiqlaydi -> endi omborchi tasdiqlangan buyurtmani bekor qila olmaydi
    assert api1.post(f"/api/v1/orders/{oid}/place/").status_code == 200
    assert admin_api.post(f"/api/v1/orders/{oid}/approve/").status_code == 200
    too_late = api1.post(f"/api/v1/orders/{oid}/cancel/", {}, format="json")
    assert too_late.status_code == 400
    assert too_late.data["error"]["code"] == "ORDER_CANNOT_BE_CANCELLED"

    # Tarqatuvchi esa o'ziga biriktirilgan APPROVED buyurtmani bekor qila oladi
    order = Order.objects.get(pk=oid)
    order.assigned_to = van_stocked["distributor"]
    order.save(update_fields=["assigned_to"])
    dist_api = APIClient()
    dist_api.force_authenticate(user=van_stocked["distributor"])
    dist_cancel = dist_api.post(f"/api/v1/orders/{oid}/cancel/", {"reason": "Bekor"}, format="json")
    assert dist_cancel.status_code == 200
    assert dist_cancel.data["data"]["status"] == "CANCELLED"


@pytest.mark.django_db
def test_give_order_on_debt_adds_client_debt(van_stocked):
    """Buyurtmani berish bosilganda buyurtma summasi mijoz qarziga qo'shiladi."""
    from rest_framework.test import APIClient

    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.models import Stock
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770099", password="pass12345", full_name="Agent 99",
        role="ORDER_TAKER", can_sell_on_debt=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    client, product = van_stocked["client"], _product(van_stocked["product"])
    apply_movement(
        warehouse=van_stocked["warehouse"], product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=agent,
    )
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])
    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "3", "price": "27000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201
    oid = created.data["data"]["id"]

    given = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert given.status_code == 200
    assert given.data["data"]["status"] == "DELIVERED"

    client.refresh_from_db()
    assert client.current_debt == Decimal("81000.00")
    st = Stock.objects.get(warehouse=van_stocked["warehouse"], product=product)
    assert st.quantity == Decimal("7.000")
    assert st.reserved_quantity == Decimal("0.000")

    from apps.reports.services.product_movement import product_movement_report
    from apps.sales.models import Debt, Sale
    from apps.sales.services.sale import cancel_sale
    from apps.warehouse.models import StockMovement, VanStock

    sale = Sale.objects.get(order_id=oid)
    assert sale.total_amount == Decimal("81000.00")
    assert sale.debt_amount == Decimal("81000.00")
    debt = Debt.objects.get(sale=sale)
    assert debt.due_date is not None

    # Ombor harakati jurnali va Tovar harakati hisobotida ko'rinadi
    assert StockMovement.objects.filter(
        reference_type="order", reference_id=str(oid), movement_type=MovementType.OUT_SALE
    ).exists()
    pm = product_movement_report(date_from=sale.date, date_to=sale.date, product_id=str(product.id))
    assert len(pm["rows"]) == 1
    assert Decimal(pm["rows"][0]["sold_qty"]) == Decimal("3.000")

    # Sotuv bekor qilinsa tovar VanStock ga emas, omborga qaytadi
    van_before = VanStock.objects.get(distributor=van_stocked["distributor"], product=product).quantity
    cancel_sale(sale, user=agent, reason="Test bekor")
    st.refresh_from_db()
    assert st.quantity == Decimal("10.000")
    assert VanStock.objects.get(distributor=van_stocked["distributor"], product=product).quantity == van_before

    # Qayta berilib ikkinchi marta bekor qilinsa ham omborga faqat 1x (3 dona) qaytadi
    assert agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/").status_code == 200
    sale2 = Sale.objects.filter(order_id=oid, status="COMPLETED").get()
    cancel_sale(sale2, user=agent, reason="Test bekor 2")
    st.refresh_from_db()
    assert st.quantity == Decimal("10.000")


@pytest.mark.django_db
def test_give_order_on_debt_enforces_guards_and_uses_advance(van_stocked):
    """give_order_on_debt bloklangan mijoz, qarz limiti, ruxsat va avansni tekshiradi."""
    from rest_framework.test import APIClient

    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770098", password="pass12345", full_name="Agent 98",
        role="ORDER_TAKER", can_sell_on_debt=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    client, product = van_stocked["client"], _product(van_stocked["product"])
    apply_movement(
        warehouse=van_stocked["warehouse"], product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=agent,
    )
    client.assigned_to = agent
    client.debt_limit = Decimal("50000")
    client.save(update_fields=["assigned_to", "debt_limit"])

    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "3", "price": "27000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201
    oid = created.data["data"]["id"]

    # 1. Qarz limiti oshib ketishi -> 409 DEBT_LIMIT_EXCEEDED
    r_limit = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_limit.status_code == 409
    assert r_limit.data["error"]["code"] == "DEBT_LIMIT_EXCEEDED"

    # 2. Bloklangan mijoz -> 409 CLIENT_BLOCKED
    client.debt_limit = Decimal("500000")
    client.is_blocked = True
    client.save(update_fields=["debt_limit", "is_blocked"])
    r_blocked = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_blocked.status_code == 409
    assert r_blocked.data["error"]["code"] == "CLIENT_BLOCKED"

    # 3. can_sell_on_debt=False -> 403 DEBT_SALE_FORBIDDEN
    client.is_blocked = False
    client.advance_balance = Decimal("30000")
    client.save(update_fields=["is_blocked", "advance_balance"])
    agent.can_sell_on_debt = False
    agent.save(update_fields=["can_sell_on_debt"])
    r_perm = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_perm.status_code == 403
    assert r_perm.data["error"]["code"] == "DEBT_SALE_FORBIDDEN"

    # 4. Ruxsat tiklanganda avval avans (30 000) yechilib, qolgani (51 000) qarzga yoziladi
    agent.can_sell_on_debt = True
    agent.save(update_fields=["can_sell_on_debt"])
    r_ok = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_ok.status_code == 200
    client.refresh_from_db()
    assert client.advance_balance == Decimal("0.00")
    assert client.current_debt == Decimal("51000.00")


@pytest.mark.django_db
def test_give_order_on_debt_allows_unset_zero_debt_limit(van_stocked):
    """debt_limit=0 (limit belgilanmagan mijoz) uchun give_order_on_debt ruxsat beradi."""
    from rest_framework.test import APIClient

    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770097", password="pass12345", full_name="Agent 97",
        role="ORDER_TAKER", can_sell_on_debt=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    client, product = van_stocked["client"], _product(van_stocked["product"])
    apply_movement(
        warehouse=van_stocked["warehouse"], product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=agent,
    )
    client.assigned_to = agent
    client.debt_limit = Decimal("0")
    client.save(update_fields=["assigned_to", "debt_limit"])

    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "2", "price": "25000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201
    oid = created.data["data"]["id"]

    r_ok = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_ok.status_code == 200
    client.refresh_from_db()
    assert client.current_debt == Decimal("50000.00")


@pytest.mark.django_db
def test_give_order_on_debt_completes_loaded_and_default_order_taker(van_stocked):
    """LOADED va standart ORDER_TAKER buyurtmalari ham give-on-debt bosilganda tasdiqlanadi (DELIVERED)."""
    from rest_framework.test import APIClient

    from apps.orders.constants import OrderStatus
    from apps.orders.models import Order
    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.stock import apply_movement

    # Standart ORDER_TAKER yaratilganda can_sell_on_debt=True bo'lishi kerak
    agent = User.objects.create_user(
        phone="+998907770096", password="pass12345", full_name="Agent 96",
        role="ORDER_TAKER",
    )
    assert agent.can_sell_on_debt is True
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    client, product = van_stocked["client"], _product(van_stocked["product"])
    apply_movement(
        warehouse=van_stocked["warehouse"], product=product,
        quantity=Decimal("5"), movement_type=MovementType.IN_PURCHASE, user=agent,
    )
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])

    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "1", "price": "25000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201
    oid = created.data["data"]["id"]
    Order.objects.filter(pk=oid).update(status=OrderStatus.LOADED)

    r_loaded = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_loaded.status_code == 200, r_loaded.data
    assert r_loaded.data["data"]["status"] == OrderStatus.DELIVERED
    client.refresh_from_db()
    assert client.current_debt == Decimal("25000.00")

    # DELIVERED buyurtma qayta berilsa 409 qaytaradi
    r_again = agent_api.post(f"/api/v1/orders/{oid}/give-on-debt/")
    assert r_again.status_code == 409


@pytest.mark.django_db
def test_order_reserves_stock_and_give_on_debt_deducts_warehouse(van_stocked):
    """Buyurtma yaratilganda ombor zaxirasini band qiladi, bekor qilinsa bo'shatadi, berilsa ombordan ayiradi."""
    from rest_framework.test import APIClient

    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.models import Stock
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770095", password="pass12345", full_name="Agent 95",
        role="ORDER_TAKER", can_sell_on_debt=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    wh = van_stocked["warehouse"]
    client, product = van_stocked["client"], _product(van_stocked["product"])
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])

    apply_movement(
        warehouse=wh, product=product, quantity=Decimal("10"),
        movement_type=MovementType.IN_PURCHASE, user=agent,
    )

    # 1. Buyurtma (4 dona) -> omborda 4 dona band qilinadi
    r1 = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "4", "price": "25000"}],
            "place": True,
        },
        format="json",
    )
    assert r1.status_code == 201
    oid1 = r1.data["data"]["id"]
    st = Stock.objects.get(warehouse=wh, product=product)
    assert st.quantity == Decimal("10.000")
    assert st.reserved_quantity == Decimal("4.000")

    # 2. Bekor qilinsa band bo'shatiladi
    assert agent_api.post(f"/api/v1/orders/{oid1}/cancel/", {"reason": "Test"}, format="json").status_code == 200
    st.refresh_from_db()
    assert st.reserved_quantity == Decimal("0.000")

    # 3. Yangi buyurtma (4 dona) -> give-on-debt -> ombordan 4 dona chiqim bo'ladi (6 qoladi)
    r2 = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "4", "price": "25000"}],
            "place": True,
        },
        format="json",
    )
    assert r2.status_code == 201
    oid2 = r2.data["data"]["id"]
    assert agent_api.post(f"/api/v1/orders/{oid2}/give-on-debt/").status_code == 200
    st.refresh_from_db()
    assert st.quantity == Decimal("6.000")
    assert st.reserved_quantity == Decimal("0.000")

    # 4. Omborda yetarli bo'lmasa (10 > 6) -> 409 INSUFFICIENT_STOCK
    r3 = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "10", "price": "25000"}],
            "place": True,
        },
        format="json",
    )
    assert r3.status_code == 201
    oid3 = r3.data["data"]["id"]
    r_fail = agent_api.post(f"/api/v1/orders/{oid3}/give-on-debt/")
    assert r_fail.status_code == 409
    assert r_fail.data["error"]["code"] == "INSUFFICIENT_STOCK"


@pytest.mark.django_db
def test_give_order_on_debt_rejects_draft_loading_and_allows_after_cancel(van_stocked):
    """DRAFT yuklamadagi buyurtma qarzga berilmaydi (2x chiqim oldini olish); yuklama bekor qilingach beriladi."""
    from rest_framework.test import APIClient

    from apps.orders.models import Order
    from apps.orders.services.order import approve_order, build_loading_from_orders
    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.models import Stock
    from apps.warehouse.services.loading import cancel_loading
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770094", password="pass12345", full_name="Agent 94",
        role="ORDER_TAKER", can_sell_on_debt=True,
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    wh = van_stocked["warehouse"]
    client, product = van_stocked["client"], _product(van_stocked["product"])
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])

    apply_movement(
        warehouse=wh, product=product, quantity=Decimal("10"),
        movement_type=MovementType.IN_PURCHASE, user=agent,
    )

    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "3", "price": "25000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201
    order = Order.objects.get(pk=created.data["data"]["id"])
    order = approve_order(order, user=agent)
    loading = build_loading_from_orders(
        distributor=van_stocked["distributor"], warehouse=wh, orders=[order], user=agent,
    )

    r_blocked = agent_api.post(f"/api/v1/orders/{order.id}/give-on-debt/")
    assert r_blocked.status_code == 409
    assert r_blocked.data["error"]["code"] == "LOADING_NOT_CONFIRMED"
    st = Stock.objects.get(warehouse=wh, product=product)
    assert st.quantity == Decimal("10.000")

    # DRAFT yuklama bekor qilingach (is_deleted=True), buyurtmani ombordan berish ishlaydi
    cancel_loading(loading, user=agent)
    r_ok = agent_api.post(f"/api/v1/orders/{order.id}/give-on-debt/")
    assert r_ok.status_code == 200
    st.refresh_from_db()
    assert st.quantity == Decimal("7.000")


@pytest.mark.django_db
def test_approve_and_fulfill_order_allows_low_price_without_min_price(van_stocked):
    from apps.orders.services.order import (
        FulfillLine,
        OrderLine,
        approve_order,
        create_order,
        fulfill_order,
    )

    client = van_stocked["client"]
    product = van_stocked["product"]
    dist = van_stocked["distributor"]
    order = create_order(
        client=client,
        taken_by=dist,
        lines=[OrderLine(product=product, quantity=Decimal("2"), price=Decimal("1000"))],
        payment_intent="NAQD",
        place=True,
        user=dist,
    ).order
    approve_order(order, user=dist)
    item = order.items.first()
    res = fulfill_order(
        order,
        [FulfillLine(item=item, delivered_quantity=Decimal("2"), price=Decimal("1000"))],
        distributor=dist,
        payment_type="NAQD",
        user=dist,
    )
    assert res.sale.total_amount == Decimal("2000.00")
    assert res.sale.flagged is False


@pytest.mark.django_db
def test_give_order_on_debt_ignores_route_check_on_confirmed_loading(
    van_stocked, routed_clients, manager
):
    """Olganlarimda 'Buyurtmani berish' bosilganda marshrut tekshiruvi ishlamaydi."""
    from rest_framework.test import APIClient

    from apps.orders.constants import OrderStatus
    from apps.orders.models import Order
    from apps.orders.services.order import approve_order, build_loading_from_orders
    from apps.users.models import User
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.loading import confirm_loading, send_loading
    from apps.warehouse.services.stock import apply_movement

    agent = User.objects.create_user(
        phone="+998907770097", password="pass12345", full_name="Agent 97",
        role="ORDER_TAKER",
    )
    agent_api = APIClient()
    agent_api.force_authenticate(user=agent)

    # Mijoz `my_route` da (`distributor`), lekin tasdiqlangan yuklama `other_distributor` ga biriktiriladi
    client = routed_clients["my_client"]
    client.assigned_to = agent
    client.save(update_fields=["assigned_to"])
    product = _product(van_stocked["product"])
    wh = van_stocked["warehouse"]
    apply_movement(
        warehouse=wh, product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=manager,
    )

    created = agent_api.post(
        "/api/v1/orders/",
        {
            "client": str(client.id),
            "items": [{"product": str(product.id), "quantity": "2", "price": "25000"}],
            "payment_intent": "QARZ",
            "place": True,
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    order = Order.objects.get(pk=created.data["data"]["id"])
    approve_order(order, user=manager)

    loading = build_loading_from_orders(
        distributor=routed_clients["other_distributor"],
        warehouse=wh,
        orders=[order],
        user=manager,
    )
    send_loading(loading)
    confirm_loading(loading, user=routed_clients["other_distributor"])

    r_give = agent_api.post(f"/api/v1/orders/{order.id}/give-on-debt/")
    assert r_give.status_code == 200, r_give.data
    assert r_give.data["data"]["status"] == OrderStatus.DELIVERED
    client.refresh_from_db()
    assert client.current_debt == Decimal("50000.00")

    from apps.core.models import AuditLog
    from apps.notifications.models import Notification

    assert AuditLog.objects.filter(
        action="order.given_on_debt_loaded", object_id=str(order.id)
    ).exists()
    assert Notification.objects.filter(
        user=routed_clients["other_distributor"], type="order.delivered"
    ).exists()


@pytest.mark.django_db
def test_fulfill_order_ignores_route_check_for_assigned_driver(
    van_stocked, routed_clients, manager
):
    """Yetkazishim (fulfill) bosilganda boshqa marshrut haydovchisida ham marshrut xatosi chiqmaydi."""
    from rest_framework.test import APIClient

    from apps.orders.constants import OrderStatus
    from apps.orders.services.order import (
        OrderLine,
        approve_order,
        build_loading_from_orders,
        create_order,
    )
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.loading import confirm_loading, send_loading
    from apps.warehouse.services.stock import apply_movement

    client = routed_clients["my_client"]
    other_dist = routed_clients["other_distributor"]
    product = _product(van_stocked["product"])
    wh = van_stocked["warehouse"]
    apply_movement(
        warehouse=wh, product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=manager,
    )

    order = create_order(
        client=client,
        taken_by=manager,
        lines=[OrderLine(product=product, quantity=Decimal("2"), price=Decimal("25000"))],
        payment_intent="NAQD",
        place=True,
        user=manager,
    ).order
    approve_order(order, user=manager)
    loading = build_loading_from_orders(
        distributor=other_dist, warehouse=wh, orders=[order], user=manager,
    )
    send_loading(loading)
    confirm_loading(loading, user=other_dist)

    other_api = APIClient()
    other_api.force_authenticate(user=other_dist)
    item = order.items.first()
    r_fulfill = other_api.post(
        f"/api/v1/orders/{order.id}/fulfill/",
        {
            "lines": [{"item": str(item.id), "delivered_quantity": "2", "price": "25000"}],
            "payment_type": "NAQD",
        },
        format="json",
    )
    assert r_fulfill.status_code == 201, r_fulfill.data
    assert r_fulfill.data["data"]["order"]["status"] == OrderStatus.DELIVERED
    assert r_fulfill.data["data"]["sale"]["flagged"] is False


@pytest.mark.django_db
def test_off_route_delivered_order_allows_debt_payment_and_return_and_blocks_draft_loading(
    van_stocked, routed_clients, manager
):
    """DRAFT yuklamali buyurtma fulfill'ni bloklaydi; tasdiqlangan buyurtmada qarz/qaytarish ochiladi."""
    from rest_framework.test import APIClient

    from apps.orders.services.order import (
        OrderLine,
        approve_order,
        build_loading_from_orders,
        create_order,
    )
    from apps.sales.models import Debt
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services.loading import confirm_loading, send_loading
    from apps.warehouse.services.stock import apply_movement

    client = routed_clients["my_client"]
    other_dist = routed_clients["other_distributor"]
    product = _product(van_stocked["product"])
    wh = van_stocked["warehouse"]
    apply_movement(
        warehouse=wh, product=product,
        quantity=Decimal("10"), movement_type=MovementType.IN_PURCHASE, user=manager,
    )

    order = create_order(
        client=client,
        taken_by=manager,
        lines=[OrderLine(product=product, quantity=Decimal("3"), price=Decimal("25000"))],
        payment_intent="QARZ",
        place=True,
        user=manager,
    ).order
    approve_order(order, user=manager)
    loading = build_loading_from_orders(
        distributor=other_dist, warehouse=wh, orders=[order], user=manager,
    )
    other_api = APIClient()
    other_api.force_authenticate(user=other_dist)
    item = order.items.first()

    # 1. Tasdiqlanmagan (DRAFT) yuklamali buyurtmani fulfill qilish -> 409 LOADING_NOT_CONFIRMED
    r_draft = other_api.post(
        f"/api/v1/orders/{order.id}/fulfill/",
        {"lines": [{"item": str(item.id), "delivered_quantity": "3"}], "payment_type": "QARZ"},
        format="json",
    )
    assert r_draft.status_code == 409
    assert r_draft.data["error"]["code"] == "LOADING_NOT_CONFIRMED"

    # 2. Yuklama tasdiqlangach qarzga yetkaziladi va haydovchi o'sha qarzni undira + qaytara oladi
    send_loading(loading)
    confirm_loading(loading, user=other_dist)
    r_ok = other_api.post(
        f"/api/v1/orders/{order.id}/fulfill/",
        {"lines": [{"item": str(item.id), "delivered_quantity": "3"}], "payment_type": "QARZ"},
        format="json",
    )
    assert r_ok.status_code == 201, r_ok.data
    debt = Debt.objects.get(sale_id=r_ok.data["data"]["sale"]["id"])

    r_pay = other_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "25000", "payment_type": "NAQD"},
        format="json",
    )
    assert r_pay.status_code == 201, r_pay.data

    r_ret = other_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id),
            "reason": "MUDDAT",
            "restock": True,
            "items": [{"product": str(product.id), "quantity": "1", "price": "25000"}],
        },
        format="json",
    )
    assert r_ret.status_code == 201, r_ret.data



