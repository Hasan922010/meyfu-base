"""Clean code va backend xavfsizlik/barqarorlik tuzatishlari uchun testlar."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_purchase_pay_rejects_overpayment_and_audits(manager_api, catalog, warehouse):
    from apps.core.business_day import business_date
    from apps.core.models import AuditLog
    from apps.warehouse.models import Purchase, PurchaseItem

    purchase = Purchase.objects.create(
        date=business_date(),
        supplier=warehouse["supplier"],
        warehouse=warehouse["warehouse"],
        number="KIR-TEST-1",
    )
    PurchaseItem.objects.create(
        purchase=purchase,
        product=catalog["product"],
        quantity=Decimal("10"),
        cost_price=Decimal("20000"),
        amount=Decimal("200000"),
    )
    purchase.recalc_totals()
    purchase.save()

    over = manager_api.post(
        f"/api/v1/purchases/{purchase.id}/pay/",
        {"paid_amount": "250000"},
        format="json",
    )
    assert over.status_code == 409
    assert over.data["error"]["code"] == "OVERPAYMENT"

    ok_resp = manager_api.post(
        f"/api/v1/purchases/{purchase.id}/pay/",
        {"paid_amount": "150000"},
        format="json",
    )
    assert ok_resp.status_code == 200
    assert Decimal(ok_resp.data["data"]["debt_amount"]) == Decimal("50000")
    assert AuditLog.objects.filter(
        action="purchase.paid", object_id=str(purchase.id)
    ).exists()


@pytest.mark.django_db
def test_branch_manager_can_confirm_branch_loading(stocked, distributor):
    from rest_framework.test import APIClient

    from apps.core.business_day import business_date
    from apps.warehouse.constants import LoadingStatus
    from apps.warehouse.models import Loading, LoadingItem, Warehouse
    from apps.warehouse.services import send_loading
    from apps.warehouse.services.loading import assign_number

    branch = Warehouse.objects.create(name="Farg'ona filiali", is_branch=True)
    distributor.warehouse = branch
    distributor.save(update_fields=["warehouse"])
    branch_mgr = User.objects.create_user(
        phone="+998903334455",
        password="pass12345",
        full_name="Filial Rahbar",
        role="BRANCH_MANAGER",
        warehouse=branch,
    )
    from apps.warehouse.constants import MovementType
    from apps.warehouse.services import apply_movement

    apply_movement(
        warehouse=branch,
        product=stocked["product"],
        quantity=Decimal("20"),
        movement_type=MovementType.OPENING_BALANCE,
        user=branch_mgr,
    )
    loading = Loading.objects.create(
        date=business_date(), distributor=distributor, warehouse=branch
    )
    LoadingItem.objects.create(
        loading=loading,
        product=stocked["product"],
        quantity=Decimal("5"),
        price=Decimal("25000"),
        amount=Decimal("125000"),
    )
    assign_number(loading)
    loading.recalc_total()
    loading.save()
    send_loading(loading)

    api = APIClient()
    api.force_authenticate(user=branch_mgr)
    resp = api.post(f"/api/v1/loadings/{loading.id}/confirm/", format="json")
    assert resp.status_code == 200
    assert resp.data["data"]["status"] == LoadingStatus.CONFIRMED


@pytest.mark.django_db
def test_sale_and_order_create_missing_product_returns_404(auth_api, van_stocked):
    missing = str(uuid.uuid4())
    client_id = str(van_stocked["client"].id)

    sale_resp = auth_api.post(
        "/api/v1/sales/",
        {
            "client": client_id,
            "payment_type": "NAQD",
            "items": [{"product": missing, "quantity": "1", "price": "25000"}],
        },
        format="json",
    )
    assert sale_resp.status_code == 404
    assert sale_resp.data["error"]["code"] == "NOT_FOUND"

    order_resp = auth_api.post(
        "/api/v1/orders/",
        {
            "client": client_id,
            "items": [{"product": missing, "quantity": "1", "price": "25000"}],
        },
        format="json",
    )
    assert order_resp.status_code == 404
    assert order_resp.data["error"]["code"] == "NOT_FOUND"


def test_restore_backup_validates_engine_before_safety_backup(tmp_path, monkeypatch):
    import gzip

    from apps.core.services import backup as backup_mod

    monkeypatch.setattr(backup_mod, "get_backup_dir", lambda: tmp_path)
    monkeypatch.setattr(backup_mod.shutil, "which", lambda _name: None)

    sql_gz = tmp_path / "db_pg.sql.gz"
    with gzip.open(sql_gz, "wb") as gz:
        gz.write(b"SELECT 1;\n")

    called = {"safety": False}

    def fake_create_backup(**_kwargs):
        called["safety"] = True
        return {}

    monkeypatch.setattr(backup_mod, "create_backup", fake_create_backup)

    with pytest.raises(backup_mod.RestoreError):
        backup_mod.restore_backup("db_pg.sql.gz", create_safety=True)

    assert called["safety"] is False


@pytest.mark.django_db
def test_client_advance_uses_service_and_updates_wallet(van_stocked):
    from rest_framework.test import APIClient

    from apps.clients.models import ClientAdvance
    from apps.wallet.models import DistributorWallet

    wh_user = User.objects.create_user(
        phone="+998904445566", password="pass12345", full_name="Omborchi", role="WAREHOUSE"
    )
    api = APIClient()
    api.force_authenticate(user=wh_user)

    client = van_stocked["client"]
    resp = api.post(
        f"/api/v1/clients/{client.id}/advance/",
        {"amount": "45000", "payment_type": "NAQD", "note": "Avans test"},
        format="json",
    )
    assert resp.status_code == 201
    assert Decimal(resp.data["data"]["advance_balance"]) == Decimal("45000")
    assert ClientAdvance.objects.filter(client=client).count() == 1
    wallet = DistributorWallet.objects.get(distributor=wh_user)
    assert wallet.balance == Decimal("45000")
