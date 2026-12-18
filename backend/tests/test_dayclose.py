"""6-bosqich DoD: bir kun to'liq sikl — yuklash → sotuv → qaytarish → kun yopish."""
from decimal import Decimal

import pytest

from apps.warehouse.models import Loading, Stock, VanStock


def _sale(api, client, product, qty, price="27000", payment="NAQD"):
    return api.post(
        "/api/v1/sales/",
        {
            "client": str(client.id),
            "payment_type": payment,
            "items": [{"product": str(product.id), "quantity": qty, "price": price}],
        },
        format="json",
    )


@pytest.mark.django_db
def test_full_day_cycle(auth_api, admin_api, van_stocked):
    """yuklash → sotuv → qaytarish → kun yopish → tasdiq."""
    client = van_stocked["client"]
    product = van_stocked["product"]
    distributor = van_stocked["distributor"]
    warehouse = van_stocked["warehouse"]

    # --- SOTUV: 3 × 100 dona naqd = 8 100 000 ---
    for _ in range(3):
        assert _sale(auth_api, client, product, "100").status_code == 201

    # --- MIJOZ QAYTARISHI: 10 dona brak emas (restock) ---
    ret = auth_api.post(
        "/api/v1/sale-returns/",
        {
            "client": str(client.id), "reason": "MUDDAT", "restock": True,
            "items": [{"product": str(product.id), "quantity": "10", "price": "27000"}],
        },
        format="json",
    )
    assert ret.status_code == 201

    van = VanStock.objects.get(distributor=distributor, product=product)
    assert van.quantity == Decimal("210.000")  # 500 - 300 + 10

    # --- KUN YOPISH: my-today (jonli hisob) ---
    preview = auth_api.get("/api/v1/day-close/my-today/")
    assert preview.status_code == 200
    p = preview.data["data"]
    assert p["submitted"] is False
    assert p["sold_amount"] == "8100000.00"
    assert p["cash_sales_amount"] == "8100000.00"
    assert p["cash_expected"] == "8100000.00"
    assert p["sales_count"] == 3

    # --- SUBMIT: qolgan 210 dona qaytariladi, naqd to'liq topshiriladi ---
    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(warehouse.id),
            "cash_handed": "8100000",
            "items": [
                {"product": str(product.id), "quantity": "210", "condition": "GOOD"}
            ],
        },
        format="json",
    )
    assert submit.status_code == 201, submit.data
    dc = submit.data["data"]
    assert dc["status"] == "PENDING"
    assert dc["loaded_amount"] == "12500000.00"       # 500 × 25000
    assert dc["returned_amount"] == "5250000.00"      # 210 × 25000
    assert dc["cash_difference"] == "0.00"
    assert dc["stock_difference_qty"] == "0.000"      # 500 - 300 + 10 - 210 = 0
    assert dc["has_difference"] is False

    # --- ADMIN TASDIQLAYDI ---
    confirm = admin_api.post(f"/api/v1/day-close/{dc['id']}/confirm/")
    assert confirm.status_code == 200
    assert confirm.data["data"]["status"] == "CLOSED"
    assert confirm.data["data"]["closed_by"] is not None

    # ombor qoldig'iga 210 dona qaytdi
    wh_stock = Stock.objects.get(warehouse=warehouse, product=product)
    assert wh_stock.quantity == Decimal("210.000")   # 500 kirim - 500 yuklash + 210

    # mashina qoldig'i 0 ga tushdi
    van.refresh_from_db()
    assert van.quantity == Decimal("0.000")

    # yuklama yopildi
    assert Loading.objects.get(pk=van_stocked["loading"].id).status == "CLOSED"


@pytest.mark.django_db
def test_integrity_clean_after_day_close(auth_api, admin_api, van_stocked):
    """Kun yopish tasdiqlangandan keyin tungi butunlik tekshiruvi toza bo'lishi
    kerak: kunlik qaytarishlar mashinadan chiqadi va `van_expected_quantity`
    ularni hisobga oladi (CLAUDE.md 5.2, 15)."""
    from apps.core.services.integrity import run_integrity_check

    client, product = van_stocked["client"], van_stocked["product"]
    assert _sale(auth_api, client, product, "100").status_code == 201

    dc = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "2700000",
            "items": [
                {"product": str(product.id), "quantity": "400", "condition": "GOOD"}
            ],
        },
        format="json",
    ).data["data"]
    assert admin_api.post(f"/api/v1/day-close/{dc['id']}/confirm/").status_code == 200

    result = run_integrity_check()
    assert result["ok"] is True, result["mismatches"]


@pytest.mark.django_db
def test_cash_shortage_flagged(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    _sale(auth_api, client, product, "10", price="27000")  # 270 000

    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "250000",  # 20 000 kam
            "items": [
                {"product": str(product.id), "quantity": "490", "condition": "GOOD"}
            ],
        },
        format="json",
    )
    assert submit.status_code == 201
    dc = submit.data["data"]
    assert dc["cash_difference"] == "-20000.00"       # kamomad
    assert dc["has_difference"] is True

    # farqli kunlar filtri
    admin_list = auth_api.get("/api/v1/day-close/?has_difference=true")
    assert admin_list.data["data"]["count"] == 1


@pytest.mark.django_db
def test_cash_difference_note_is_saved_and_returned(auth_api, van_stocked):
    """UX m5: kassa farqiga tarqatuvchi izohi saqlanadi va admin ko'radi."""
    client, product = van_stocked["client"], van_stocked["product"]
    _sale(auth_api, client, product, "10", price="27000")

    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "255000",
            "items": [
                {"product": str(product.id), "quantity": "490", "condition": "GOOD"}
            ],
            "note": "Baraka do'koni 15 000 ni ertaga beradi",
        },
        format="json",
    )
    assert submit.status_code == 201, submit.data
    dc_id = submit.data["data"]["id"]

    detail = auth_api.get(f"/api/v1/day-close/{dc_id}/")
    assert detail.data["data"]["note"] == "Baraka do'koni 15 000 ni ertaga beradi"


@pytest.mark.django_db
def test_stock_shortage_detected(auth_api, van_stocked):
    client, product = van_stocked["client"], van_stocked["product"]
    _sale(auth_api, client, product, "100")  # sotildi 100

    # 400 qolishi kerak, lekin 395 qaytaradi → 5 dona kamomad
    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "2700000",
            "items": [
                {"product": str(product.id), "quantity": "395", "condition": "GOOD"}
            ],
        },
        format="json",
    )
    dc = submit.data["data"]
    assert dc["stock_difference_qty"] == "5.000"


@pytest.mark.django_db
def test_cannot_submit_twice(auth_api, van_stocked):
    product = van_stocked["product"]
    body = {
        "warehouse": str(van_stocked["warehouse"].id),
        "cash_handed": "0",
        "items": [{"product": str(product.id), "quantity": "500", "condition": "GOOD"}],
    }
    first = auth_api.post("/api/v1/day-close/submit/", body, format="json")
    assert first.status_code == 201
    second = auth_api.post("/api/v1/day-close/submit/", body, format="json")
    assert second.status_code == 409
    assert second.data["error"]["code"] == "ALREADY_SUBMITTED"


@pytest.mark.django_db
def test_distributor_cannot_confirm(auth_api, van_stocked):
    product = van_stocked["product"]
    dc = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "0",
            "items": [
                {"product": str(product.id), "quantity": "500", "condition": "GOOD"}
            ],
        },
        format="json",
    ).data["data"]
    resp = auth_api.post(f"/api/v1/day-close/{dc['id']}/confirm/")
    assert resp.status_code == 403


@pytest.mark.django_db
def test_damaged_goods_written_off(auth_api, admin_api, van_stocked):
    product = van_stocked["product"]
    warehouse = van_stocked["warehouse"]
    _sale(auth_api, van_stocked["client"], product, "100")

    dc = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(warehouse.id),
            "cash_handed": "2700000",
            "items": [
                {"product": str(product.id), "quantity": "390", "condition": "GOOD"},
                {"product": str(product.id), "quantity": "10", "condition": "DAMAGED"},
            ],
        },
        format="json",
    ).data["data"]
    admin_api.post(f"/api/v1/day-close/{dc['id']}/confirm/")

    wh_stock = Stock.objects.get(warehouse=warehouse, product=product)
    # 500 kirim - 500 yuklash + 390 good + (10 return - 10 writeoff) = 390
    assert wh_stock.quantity == Decimal("390.000")


@pytest.mark.django_db
def test_pending_cash_expense_reduces_expected_cash(
    auth_api, van_stocked, expense_categories
):
    """DC-001: hali tasdiqlanmagan qo'ldagi-naqd xarajat ham kutilgan kassadan
    ayiriladi (tarqatuvchi ko'rsatgan pul)."""
    client = van_stocked["client"]
    product = van_stocked["product"]
    assert _sale(auth_api, client, product, "100").status_code == 201  # 2 700 000 naqd

    exp = auth_api.post(
        "/api/v1/expenses/",
        {"category": str(expense_categories["lunch"].id), "amount": "50000",
         "payment_source": "CASH_ON_HAND"},
        format="json",
    )
    assert exp.status_code == 201
    assert exp.data["data"]["status"] == "PENDING"

    p = auth_api.get("/api/v1/day-close/my-today/").data["data"]
    assert p["cash_sales_amount"] == "2700000.00"
    assert p["cash_expected"] == "2650000.00"  # 2 700 000 − 50 000


@pytest.mark.django_db
def test_rejecting_expense_recomputes_closed_day(
    auth_api, admin_api, van_stocked, expense_categories
):
    """DC-001: yopilgan kundan keyin xarajat rad etilsa kassa farqi qayta hisoblanadi."""
    from apps.dayclose.models import DayClose

    client = van_stocked["client"]
    product = van_stocked["product"]
    warehouse = van_stocked["warehouse"]

    assert _sale(auth_api, client, product, "100").status_code == 201  # 2 700 000 naqd
    exp = auth_api.post(
        "/api/v1/expenses/",
        {"category": str(expense_categories["lunch"].id), "amount": "50000",
         "payment_source": "CASH_ON_HAND"},
        format="json",
    ).data["data"]

    # tarqatuvchi 2 650 000 topshiradi (xarajatga 50 000 ushlab qoldi)
    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {"warehouse": str(warehouse.id), "cash_handed": "2650000",
         "items": [{"product": str(product.id), "quantity": "400", "condition": "GOOD"}]},
        format="json",
    )
    assert submit.status_code == 201, submit.data
    dc = submit.data["data"]
    assert dc["cash_difference"] == "0.00"  # xarajat hisobga olindi

    assert admin_api.post(f"/api/v1/day-close/{dc['id']}/confirm/").status_code == 200

    rej = admin_api.post(
        f"/api/v1/expenses/{exp['id']}/reject/", {"reason": "chek yo'q"}, format="json"
    )
    assert rej.status_code == 200

    dc_obj = DayClose.objects.get(pk=dc["id"])
    assert dc_obj.cash_expected == Decimal("2700000.00")  # endi xarajat ayirilmaydi
    assert dc_obj.cash_difference == Decimal("-50000.00")  # kamomad

    from apps.core.models import AuditLog

    assert AuditLog.objects.filter(
        action="dayclose.snapshot_refresh", object_id=str(dc["id"])
    ).exists()


@pytest.mark.django_db
def test_negative_cash_handed_rejected(auth_api, van_stocked):
    product = van_stocked["product"]
    resp = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "-1000",
            "items": [{"product": str(product.id), "quantity": "500", "condition": "GOOD"}],
        },
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["error"]["code"] == "INVALID"

    from django.utils import timezone

    from apps.core.exceptions import BusinessError
    from apps.dayclose.services.close import submit_day_close

    with pytest.raises(BusinessError) as exc:
        submit_day_close(
            distributor=van_stocked["distributor"],
            date=timezone.localdate(),
            warehouse=van_stocked["warehouse"],
            return_rows=[],
            cash_handed=Decimal("-1"),
        )
    assert exc.value.code == "INVALID_AMOUNT"


@pytest.mark.django_db
def test_dayclose_my_today_includes_card_debt_collection(auth_api, van_stocked):
    """Kun yopish preview'da naqd va plastik qarz undiruvi alohida ko'rinadi."""
    from apps.sales.models import Debt

    client, product = van_stocked["client"], van_stocked["product"]
    debt_sale = auth_api.post(
        "/api/v1/sales/",
        {
            "client": str(client.id),
            "payment_type": "QARZ",
            "due_date": "2026-12-01",
            "items": [{"product": str(product.id), "quantity": "10", "price": "27000"}],
        },
        format="json",
    )
    assert debt_sale.status_code == 201
    debt = Debt.objects.get(sale_id=debt_sale.data["data"]["id"])

    assert auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "100000", "payment_type": "NAQD"},
        format="json",
    ).status_code == 201
    assert auth_api.post(
        "/api/v1/debt-payments/",
        {"debt": str(debt.id), "amount": "50000", "payment_type": "PLASTIK"},
        format="json",
    ).status_code == 201

    p = auth_api.get("/api/v1/day-close/my-today/").data["data"]
    assert p["debt_collected_amount"] == "100000.00"
    assert p["debt_collected_card_amount"] == "50000.00"
    assert p["cash_expected"] == "100000.00"


@pytest.mark.django_db
def test_wallet_live_balance_becomes_zero_on_day_close_submit_and_confirm(
    auth_api, admin_api, van_stocked
):
    """Kun yopish yuborilishi bilanoq Qo'limdagi pul (live_balance) 0 bo'ladi va tasdiqdan keyin ham 0 qoladi."""
    client, product = van_stocked["client"], van_stocked["product"]
    assert _sale(auth_api, client, product, "100", price="27000").status_code == 201

    w_before = auth_api.get("/api/v1/wallet/my/").data["data"]
    assert w_before["live_balance"] == "2700000.00"
    assert w_before["pending_handover_amount"] == "0.00"

    submit = auth_api.post(
        "/api/v1/day-close/submit/",
        {
            "warehouse": str(van_stocked["warehouse"].id),
            "cash_handed": "2700000",
            "items": [{"product": str(product.id), "quantity": "400", "condition": "GOOD"}],
        },
        format="json",
    )
    assert submit.status_code == 201, submit.data
    dc_id = submit.data["data"]["id"]

    # Kunni yopish bosilgandan darhol keyin (tasdiq kutilayotganida ham) qo'limdagi pul 0 bo'lishi kerak
    w_pending = auth_api.get("/api/v1/wallet/my/").data["data"]
    assert w_pending["balance"] == "2700000.00"
    assert w_pending["pending_handover_amount"] == "2700000.00"
    assert w_pending["live_balance"] == "0.00"

    # Admin tasdiqlagandan keyin ikki marta ayrilib manfiy bo'lib qolmasligi kerak
    assert admin_api.post(f"/api/v1/day-close/{dc_id}/confirm/").status_code == 200
    w_after = auth_api.get("/api/v1/wallet/my/").data["data"]
    assert w_after["balance"] == "0.00"
    assert w_after["pending_handover_amount"] == "0.00"
    assert w_after["live_balance"] == "0.00"


@pytest.mark.django_db
def test_my_today_includes_full_wallet_live_balance_across_days(
    auth_api, van_stocked
):
    from decimal import Decimal

    from apps.wallet.constants import TransactionType
    from apps.wallet.services import wallet_apply

    distributor = van_stocked["distributor"]
    wallet_apply(
        distributor=distributor,
        transaction_type=TransactionType.OPENING_BALANCE,
        amount=Decimal("1000000.00"),
        note="Oldingi kundan qolgan",
    )
    client, product = van_stocked["client"], van_stocked["product"]
    assert _sale(auth_api, client, product, "10", price="27000").status_code == 201

    p = auth_api.get("/api/v1/day-close/my-today/").data["data"]
    assert p["cash_expected"] == "270000.00"
    assert p["wallet_live_balance"] == "1270000.00"


