"""Ombor modellari (CLAUDE.md 6 — Ombor [MVP], 5.1/5.2 jurnallar)."""
from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Product
from apps.core.models import AppendOnlyModel, BaseModel

from .constants import (
    InventoryStatus,
    LoadingStatus,
    MovementType,
    PurchaseSource,
    PurchaseStatus,
    SupplierTxType,
    TransferStatus,
)

_ZERO = Decimal("0")
_MONEY = {"max_digits": 14, "decimal_places": 2}
_QTY = {"max_digits": 14, "decimal_places": 3}


class Warehouse(BaseModel):
    name = models.CharField(_("nomi"), max_length=128)
    address = models.CharField(_("manzil"), max_length=255, blank=True)
    is_active = models.BooleanField(_("faol"), default=True)
    # Filial — asosiy ombordan tovar oladigan alohida ombor (Filiallar bo'limi)
    is_branch = models.BooleanField(
        _("filial"), default=False, db_default=False, db_index=True
    )
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="managed_warehouses", verbose_name=_("mas'ul"),
    )
    phone = models.CharField(_("telefon"), max_length=20, blank=True, db_default="")
    is_opening_locked = models.BooleanField(
        _("boshlang'ich qoldiq tasdiqlangan"), default=False, db_default=False, db_index=True
    )
    opening_confirmed_at = models.DateTimeField(
        _("tasdiqlangan vaqt"), null=True, blank=True
    )
    opening_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="confirmed_warehouse_openings", verbose_name=_("tasdiqlagan admin"),
    )

    class Meta:
        verbose_name = _("ombor")
        verbose_name_plural = _("omborlar")
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class Supplier(BaseModel):
    name = models.CharField(_("nomi"), max_length=255)
    phone = models.CharField(_("telefon"), max_length=20, blank=True)
    inn = models.CharField(_("INN / STIR"), max_length=20, blank=True)
    address = models.CharField(_("manzil"), max_length=255, blank=True)
    note = models.CharField(_("izoh"), max_length=255, blank=True)
    is_active = models.BooleanField(_("faol"), default=True)
    # Denormalized — haqiqat manbai SupplierTransaction (CLAUDE.md 5.2).
    # Faqat boshlang'ich qoldiq uchun — xaridlar/to'lovlar bu balansga
    # avtomatik ta'sir qilmaydi (CLAUDE.md — Boshlang'ich qoldiqlar bo'limi).
    balance = models.DecimalField(
        _("balans"), **_MONEY, default=_ZERO, db_default=_ZERO
    )

    class Meta:
        verbose_name = _("yetkazib beruvchi")
        verbose_name_plural = _("yetkazib beruvchilar")
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class SupplierTransaction(AppendOnlyModel):
    """Ta'minotchi balansi jurnali — append-only (CLAUDE.md 5.1, 5.2).

    `amount` ishorali. balance == SUM(SupplierTransaction.amount) (butunlik).
    """

    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="transactions",
        verbose_name=_("yetkazib beruvchi"),
    )
    date = models.DateField(_("sana"))
    transaction_type = models.CharField(
        _("turi"), max_length=16, choices=SupplierTxType.choices, db_index=True
    )
    amount = models.DecimalField(_("summa (ishorali)"), **_MONEY)
    balance_after = models.DecimalField(_("keyingi balans"), **_MONEY)
    note = models.CharField(_("izoh"), max_length=255, blank=True)

    class Meta(AppendOnlyModel.Meta):
        verbose_name = _("ta'minotchi tranzaksiyasi")
        verbose_name_plural = _("ta'minotchi tranzaksiyalari")
        indexes = [models.Index(fields=["supplier", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.supplier.name}: {self.amount:+}"


class Stock(BaseModel):
    """Ombordagi joriy qoldiq. Denormalized — haqiqat manbai StockMovement (5.2)."""

    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="stocks",
        verbose_name=_("ombor"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="stocks",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(_("qoldiq"), **_QTY, default=_ZERO)
    reserved_quantity = models.DecimalField(
        _("band qilingan"), **_QTY, default=_ZERO
    )

    class Meta:
        verbose_name = _("qoldiq")
        verbose_name_plural = _("qoldiqlar")
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product"], name="uniq_stock_warehouse_product"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="stock_quantity_non_negative"
            ),
        ]
        indexes = [
            models.Index(
                fields=["product", "warehouse"],
                condition=models.Q(is_deleted=False),
                name="stock_active_prod_wh_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.sku} @ {self.warehouse.name}: {self.quantity}"

    @property
    def available_quantity(self) -> Decimal:
        return self.quantity - self.reserved_quantity


class StockMovement(AppendOnlyModel):
    """Tovar harakati jurnali — append-only (CLAUDE.md 5.1).

    `quantity` ishorali: musbat = kirim, manfiy = chiqim.
    Har ombor+mahsulot uchun: Stock.quantity == SUM(StockMovement.quantity).
    """

    movement_type = models.CharField(
        _("turi"), max_length=16, choices=MovementType.choices, db_index=True
    )
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="movements",
        verbose_name=_("ombor"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="movements",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(_("miqdor (ishorali)"), **_QTY)
    balance_after = models.DecimalField(_("harakatdan keyingi qoldiq"), **_QTY)

    from_location = models.CharField(_("qayerdan"), max_length=128, blank=True)
    to_location = models.CharField(_("qayerga"), max_length=128, blank=True)

    reference_type = models.CharField(_("havola turi"), max_length=32, blank=True)
    reference_id = models.CharField(_("havola ID"), max_length=64, blank=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="stock_movements", verbose_name=_("kim"),
    )
    note = models.CharField(_("izoh"), max_length=255, blank=True)

    class Meta(AppendOnlyModel.Meta):
        verbose_name = _("tovar harakati")
        verbose_name_plural = _("tovar harakati jurnali")
        indexes = [
            models.Index(fields=["warehouse", "product", "-created_at"]),
            models.Index(fields=["reference_type", "reference_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_movement_type_display()} {self.product.sku} {self.quantity:+}"


class Purchase(BaseModel):
    """Yetkazib beruvchidan tovar qabuli (CLAUDE.md 6, 7.12)."""

    number = models.CharField(_("raqam"), max_length=32, unique=True, blank=True)
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="purchases",
        verbose_name=_("yetkazib beruvchi"),
    )
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="purchases",
        verbose_name=_("ombor"),
    )
    invoice_number = models.CharField(_("nakladnoy raqami"), max_length=64, blank=True)
    date = models.DateField(_("sana"))

    total_amount = models.DecimalField(
        _("umumiy summa"), **_MONEY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    paid_amount = models.DecimalField(
        _("to'langan"), **_MONEY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    debt_amount = models.DecimalField(_("qarz"), **_MONEY, default=_ZERO)

    source = models.CharField(
        _("manba"), max_length=8, choices=PurchaseSource.choices,
        default=PurchaseSource.MANUAL,
    )
    status = models.CharField(
        _("holat"), max_length=10, choices=PurchaseStatus.choices,
        default=PurchaseStatus.DRAFT, db_index=True,
    )
    confirmed_at = models.DateTimeField(_("tasdiqlangan vaqti"), null=True, blank=True)
    note = models.CharField(_("izoh"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("tovar qabuli")
        verbose_name_plural = _("tovar qabullari")
        ordering = ("-date", "-created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "invoice_number"],
                condition=~models.Q(invoice_number=""),
                name="uniq_purchase_supplier_invoice",
            )
        ]
        indexes = [
            models.Index(fields=["warehouse", "status", "-date"]),
        ]

    def __str__(self) -> str:
        return self.number or f"Qabul {self.pk}"

    def recalc_totals(self) -> None:
        agg = self.items.aggregate(s=models.Sum("amount"))
        self.total_amount = agg["s"] or _ZERO
        self.debt_amount = self.total_amount - self.paid_amount


class PurchaseItem(BaseModel):
    purchase = models.ForeignKey(
        Purchase, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("qabul"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="purchase_items",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(
        _("miqdor"), **_QTY, validators=[MinValueValidator(Decimal("0.001"))]
    )
    cost_price = models.DecimalField(
        _("dona narxi"), **_MONEY, validators=[MinValueValidator(_ZERO)]
    )
    amount = models.DecimalField(_("summa"), **_MONEY, default=_ZERO)

    class Meta:
        verbose_name = _("qabul qatori")
        verbose_name_plural = _("qabul qatorlari")
        ordering = ("created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="purchase_item_quantity_gt_zero",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_price__gte=0),
                name="purchase_item_cost_price_gte_zero",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.sku} × {self.quantity}"

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity <= _ZERO:
            raise ValidationError({"quantity": _("Miqdor noldan katta bo'lishi kerak.")})
        if self.cost_price is not None and self.cost_price < _ZERO:
            raise ValidationError({"cost_price": _("Narx manfiy bo'lishi mumkin emas.")})

    def save(self, *args, **kwargs):
        if self.quantity is not None and self.quantity <= _ZERO:
            from apps.core.exceptions import BusinessError
            raise BusinessError(
                message="Qabul miqdori noldan katta bo'lishi kerak.",
                code="INVALID_QUANTITY",
            )
        if self.cost_price is not None and self.cost_price < _ZERO:
            from apps.core.exceptions import BusinessError
            raise BusinessError(
                message="Qabul narxi manfiy bo'lishi mumkin emas.",
                code="INVALID_PRICE",
            )
        self.amount = (self.quantity or _ZERO) * (self.cost_price or _ZERO)
        super().save(*args, **kwargs)


class VanStock(BaseModel):
    """Tarqatuvchi mashinasidagi qoldiq (CLAUDE.md 6, 5.2).

    quantity == (tasdiqlangan yuklamalar) − (sotuvlar) − (qaytarishlar).
    """

    distributor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="van_stocks",
        verbose_name=_("tarqatuvchi"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="van_stocks",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(_("qoldiq"), **_QTY, default=_ZERO)

    class Meta:
        verbose_name = _("mashina qoldig'i")
        verbose_name_plural = _("mashina qoldiqlari")
        ordering = ("product__name",)
        constraints = [
            models.UniqueConstraint(
                fields=["distributor", "product"],
                name="uniq_vanstock_distributor_product",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0),
                name="vanstock_quantity_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.sku} @ {self.distributor.full_name}: {self.quantity}"


class Loading(BaseModel):
    """Ombordan tarqatuvchiga yuklash (CLAUDE.md 1, 6)."""

    number = models.CharField(_("raqam"), max_length=32, unique=True, blank=True)
    date = models.DateField(_("sana"))
    distributor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loadings",
        verbose_name=_("tarqatuvchi"),
    )
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="loadings",
        verbose_name=_("ombor"),
    )
    status = models.CharField(
        _("holat"), max_length=10, choices=LoadingStatus.choices,
        default=LoadingStatus.DRAFT, db_index=True,
    )
    total_amount = models.DecimalField(_("umumiy summa"), **_MONEY, default=_ZERO)
    sent_at = models.DateTimeField(_("yuborilgan vaqti"), null=True, blank=True)
    confirmed_at = models.DateTimeField(_("tasdiqlangan vaqti"), null=True, blank=True)
    note = models.CharField(_("izoh"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("yuklama")
        verbose_name_plural = _("yuklamalar")
        ordering = ("-date", "-created_at")
        indexes = [
            models.Index(fields=["distributor", "-date"]),
            models.Index(fields=["warehouse", "status", "-date"]),
        ]

    def __str__(self) -> str:
        return self.number or f"Yuklama {self.pk}"

    def recalc_total(self) -> None:
        agg = self.items.aggregate(s=models.Sum("amount"))
        self.total_amount = agg["s"] or _ZERO


class LoadingItem(BaseModel):
    loading = models.ForeignKey(
        Loading, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("yuklama"),
    )
    # Qator qaysi ombordan chiqim qilinishi — bo'sh bo'lsa Loading.warehouse (ko'p omborli yuklama)
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, null=True, blank=True,
        related_name="loading_items", verbose_name=_("ombor"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="loading_items",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(
        _("miqdor"), **_QTY, validators=[MinValueValidator(Decimal("0.001"))]
    )
    price = models.DecimalField(
        _("narx"), **_MONEY, validators=[MinValueValidator(_ZERO)]
    )
    amount = models.DecimalField(_("summa"), **_MONEY, default=_ZERO)

    class Meta:
        verbose_name = _("yuklama qatori")
        verbose_name_plural = _("yuklama qatorlari")
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"{self.product.sku} × {self.quantity}"

    def save(self, *args, **kwargs):
        self.amount = (self.quantity or _ZERO) * (self.price or _ZERO)
        super().save(*args, **kwargs)


class InventoryCount(BaseModel):
    """Inventarizatsiya hujjati — sanalgan qoldiq bilan hisobdagini solishtirish.

    Tasdiqlanganda farq `ADJUSTMENT` harakati bilan yoziladi (5.1 — jurnal
    o'zgartirilmaydi, faqat tuzatuvchi yozuv qo'shiladi).
    """

    number = models.CharField(_("raqam"), max_length=32, unique=True, blank=True)
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="inventory_counts",
        verbose_name=_("ombor"),
    )
    date = models.DateField(_("sana"))
    status = models.CharField(
        _("holat"), max_length=10, choices=InventoryStatus.choices,
        default=InventoryStatus.DRAFT, db_index=True,
    )
    note = models.CharField(_("izoh"), max_length=255, blank=True)
    confirmed_at = models.DateTimeField(_("tasdiqlangan vaqti"), null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="confirmed_inventory_counts", verbose_name=_("kim tasdiqladi"),
    )

    class Meta:
        verbose_name = _("inventarizatsiya")
        verbose_name_plural = _("inventarizatsiyalar")
        ordering = ("-date", "-created_at")

    def __str__(self) -> str:
        return self.number or f"Inventarizatsiya {self.pk}"


class InventoryCountItem(BaseModel):
    """Bitta tovar qatori. `actual_qty` bo'sh — hali sanalmagan."""

    count = models.ForeignKey(
        InventoryCount, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("inventarizatsiya"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="inventory_items",
        verbose_name=_("mahsulot"),
    )
    # To'ldirilgan paytdagi hisob qoldig'i — tasdiqlashda joriy qoldiq bilan
    # solishtiriladi (orada harakat bo'lsa, qayta to'ldirish so'raladi).
    expected_qty = models.DecimalField(_("hisobda"), **_QTY, default=_ZERO)
    actual_qty = models.DecimalField(
        _("haqiqiy"), **_QTY, null=True, blank=True,
        validators=[MinValueValidator(_ZERO)],
    )
    cost_price = models.DecimalField(_("tannarx"), **_MONEY, default=_ZERO)
    note = models.CharField(_("izoh"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("inventarizatsiya qatori")
        verbose_name_plural = _("inventarizatsiya qatorlari")
        ordering = ("product__name",)
        constraints = [
            models.UniqueConstraint(
                fields=["count", "product"], name="uniq_inventory_item_product"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.sku}: {self.expected_qty} → {self.actual_qty}"

    @property
    def difference(self) -> Decimal | None:
        if self.actual_qty is None:
            return None
        return self.actual_qty - self.expected_qty


class Transfer(BaseModel):
    """Omborlar (filiallar) orasida ko'chirish — ikki bosqichli.

    SENT: manba ombordan TRANSFER chiqimi (tovar "yo'lda").
    RECEIVED: qabul qilingan miqdor qabul qiluvchi omborga TRANSFER kirimi.
    Jo'natilgan va qabul qilingan farqi hujjatda qoladi (izoh bilan).
    """

    number = models.CharField(_("raqam"), max_length=32, unique=True, blank=True)
    from_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="transfers_out",
        verbose_name=_("qayerdan"),
    )
    to_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="transfers_in",
        verbose_name=_("qayerga"),
    )
    date = models.DateField(_("sana"))
    status = models.CharField(
        _("holat"), max_length=10, choices=TransferStatus.choices,
        default=TransferStatus.DRAFT, db_index=True,
    )
    note = models.CharField(_("izoh"), max_length=255, blank=True)
    receive_note = models.CharField(_("qabul izohi"), max_length=255, blank=True)
    sent_at = models.DateTimeField(_("yuborilgan vaqti"), null=True, blank=True)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="transfers_sent", verbose_name=_("yuborgan"),
    )
    received_at = models.DateTimeField(_("qabul vaqti"), null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="transfers_received", verbose_name=_("qabul qilgan"),
    )

    class Meta:
        verbose_name = _("ko'chirish")
        verbose_name_plural = _("ko'chirishlar")
        ordering = ("-date", "-created_at")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(from_warehouse=models.F("to_warehouse")),
                name="transfer_distinct_warehouses",
            ),
        ]
        indexes = [
            models.Index(fields=["from_warehouse", "status", "-date"]),
            models.Index(fields=["to_warehouse", "status", "-date"]),
        ]

    def __str__(self) -> str:
        return self.number or f"Ko'chirish {self.pk}"


class TransferItem(BaseModel):
    transfer = models.ForeignKey(
        Transfer, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("ko'chirish"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="transfer_items",
        verbose_name=_("mahsulot"),
    )
    quantity = models.DecimalField(
        _("jo'natilgan"), **_QTY, validators=[MinValueValidator(Decimal("0.001"))]
    )
    received_quantity = models.DecimalField(
        _("qabul qilingan"), **_QTY, null=True, blank=True,
        validators=[MinValueValidator(_ZERO)],
    )
    # Hisobot summasi uchun jo'natilgan paytdagi tannarx (CLAUDE.md 7.10)
    cost_price = models.DecimalField(_("tannarx"), **_MONEY, default=_ZERO)

    class Meta:
        verbose_name = _("ko'chirish qatori")
        verbose_name_plural = _("ko'chirish qatorlari")
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "product"], name="uniq_transfer_item_product"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.sku} × {self.quantity}"

    @property
    def difference(self) -> Decimal | None:
        if self.received_quantity is None:
            return None
        return self.received_quantity - self.quantity
