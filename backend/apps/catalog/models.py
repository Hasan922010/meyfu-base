"""Katalog modellari (CLAUDE.md 6 — Katalog [MVP])."""
from __future__ import annotations

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel

_ZERO = Decimal("0")
_MONEY = {"max_digits": 14, "decimal_places": 2}
_QTY = {"max_digits": 14, "decimal_places": 3}


class Category(BaseModel):
    name = models.CharField(_("nomi"), max_length=128)
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True,
        related_name="children", verbose_name=_("bo'lim"),
    )
    is_active = models.BooleanField(_("faol"), default=True)

    class Meta:
        verbose_name = _("kategoriya")
        verbose_name_plural = _("kategoriyalar")
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class Brand(BaseModel):
    name = models.CharField(_("nomi"), max_length=128)
    is_active = models.BooleanField(_("faol"), default=True)

    class Meta:
        verbose_name = _("brend")
        verbose_name_plural = _("brendlar")
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(is_deleted=False),
                name="uniq_active_brand_name",
            )
        ]

    def __str__(self) -> str:
        return self.name


class Unit(BaseModel):
    name = models.CharField(_("nomi"), max_length=64)
    short_name = models.CharField(_("qisqa nomi"), max_length=16)

    class Meta:
        verbose_name = _("o'lchov birligi")
        verbose_name_plural = _("o'lchov birliklari")
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(is_deleted=False),
                name="uniq_active_unit_name",
            )
        ]

    def __str__(self) -> str:
        return self.short_name


class Product(BaseModel):
    name = models.CharField(_("nomi"), max_length=255)
    sku = models.CharField(_("artikul (SKU)"), max_length=64)
    barcode = models.CharField(
        _("shtrix-kod"), max_length=64, blank=True, db_index=True
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products",
        verbose_name=_("kategoriya"),
    )
    brand = models.ForeignKey(
        Brand, on_delete=models.PROTECT, null=True, blank=True,
        related_name="products", verbose_name=_("brend"),
    )
    unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, related_name="products",
        verbose_name=_("o'lchov birligi"),
    )
    warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
        verbose_name=_("ombor"),
    )
    image = models.ImageField(
        _("rasm"), upload_to="products/", null=True, blank=True
    )

    cost_price = models.DecimalField(
        _("tannarx"), **_MONEY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    wholesale_price = models.DecimalField(
        _("optom narx"), **_MONEY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    retail_price = models.DecimalField(
        _("chakana narx"), **_MONEY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )

    pack_quantity = models.DecimalField(
        _("qadoqdagi soni"), **_QTY, default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    package_type = models.CharField(
        _("qadoq turi"), max_length=64, blank=True, default="",
        help_text=_("Masalan: qop, xalta, pachka, karopka, blok"),
    )

    # Alohida buyurtma va tarqatish foizlari (tovar bo'yicha)
    order_commission_rate = models.DecimalField(
        _("buyurtma komissiya foizi"), max_digits=5, decimal_places=2, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    delivery_commission_rate = models.DecimalField(
        _("tarqatish komissiya foizi"), max_digits=5, decimal_places=2, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )

    # Bonus tizimi
    has_bonus = models.BooleanField(_("bonus mavjud"), default=False)
    bonus_trigger_qty = models.DecimalField(
        _("bonus berilishi uchun minimal xarid miqdori"), **_QTY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    bonus_reward_qty = models.DecimalField(
        _("bonus beriladigan miqdor"), **_QTY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    bonus_product = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="bonus_parent_products", verbose_name=_("bonus tovar (bo'sh bo'lsa o'zidan)"),
    )

    # Tannarx va sotuv narxi farqini hisobotda kuzatish (Kamomad / Ortiqcha)
    track_variance = models.BooleanField(
        _("tannarxdan farqni hisobotda kuzatish"), default=False, db_index=True,
    )

    commission_percent = models.DecimalField(
        _("komissiya foizi (umumiy)"), max_digits=5, decimal_places=2, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    min_stock_alert = models.DecimalField(
        _("kam qoldiq ogohlantirishi"), **_QTY, default=_ZERO,
        validators=[MinValueValidator(_ZERO)],
    )
    is_active = models.BooleanField(_("faol"), default=True, db_index=True)

    PRICE_FIELDS = (
        "cost_price", "wholesale_price", "retail_price",
        "commission_percent",
        "order_commission_rate", "delivery_commission_rate",
    )

    class Meta:
        verbose_name = _("mahsulot")
        verbose_name_plural = _("mahsulotlar")
        ordering = ("name",)
        indexes = [models.Index(fields=["is_active", "name"])]
        constraints = [
            models.UniqueConstraint(
                fields=["sku"],
                condition=Q(is_deleted=False),
                name="uniq_active_product_sku",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.sku})"


class ProductImage(BaseModel):
    """Mahsulot rasmlari galereyasi (v4 T2 — adashib ketmaslik uchun).

    `is_primary=True` bo'lgan rasm `Product.image` bilan sinxronlanadi (backward compat).
    Har mahsulotda bittadan ortiq asosiy rasm bo'lmaydi (unique constraint).
    """

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images",
        verbose_name=_("mahsulot"),
    )
    image = models.ImageField(_("rasm"), upload_to="products/gallery/")
    thumbnail = models.ImageField(
        _("eskiz"), upload_to="products/gallery/thumb/", null=True, blank=True
    )
    sort_order = models.PositiveIntegerField(_("tartib"), default=0)
    is_primary = models.BooleanField(_("asosiy"), default=False)

    class Meta:
        verbose_name = _("mahsulot rasmi")
        verbose_name_plural = _("mahsulot rasmlari")
        ordering = ("sort_order", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["product"],
                condition=Q(is_primary=True, is_deleted=False),
                name="uniq_primary_image_per_product",
            )
        ]

    def __str__(self) -> str:
        return f"{self.product.sku} rasm #{self.sort_order}"


class ProductPrice(BaseModel):
    """Narx tarixi (CLAUDE.md 6). Har narx o'zgarishida yangi yozuv."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="price_history",
        verbose_name=_("mahsulot"),
    )
    cost_price = models.DecimalField(_("tannarx"), **_MONEY)
    wholesale_price = models.DecimalField(_("optom narx"), **_MONEY)
    retail_price = models.DecimalField(_("chakana narx"), **_MONEY)
    effective_from = models.DateTimeField(_("amal qila boshlagan sana"))
    reason = models.CharField(_("sababi"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("narx tarixi")
        verbose_name_plural = _("narx tarixi")
        ordering = ("-effective_from",)

    def __str__(self) -> str:
        return f"{self.product.sku} @ {self.effective_from:%Y-%m-%d}"


class BranchPrice(BaseModel):
    """Filialga xos narx (v5: A7). Yo'q bo'lsa — mahsulotning umumiy narxi amal qiladi.

    Narxni faqat markaz belgilaydi (masalan, viloyat filiali uchun transport ustamasi).
    """

    branch = models.ForeignKey(
        "warehouse.Warehouse", on_delete=models.CASCADE, related_name="prices",
        verbose_name=_("filial"),
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="branch_prices",
        verbose_name=_("mahsulot"),
    )
    wholesale_price = models.DecimalField(_("optom narx"), **_MONEY)
    retail_price = models.DecimalField(_("chakana narx"), **_MONEY)

    class Meta:
        verbose_name = _("filial narxi")
        verbose_name_plural = _("filial narxlari")
        ordering = ("product__name",)
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "product"], name="uniq_branch_price_per_product",
            )
        ]

    def __str__(self) -> str:
        return f"{self.branch_id} · {self.product_id}"


class ProductAlias(BaseModel):
    """Naklit skanida uchraydigan nomlar (CLAUDE.md 6, 9 — OCR o'rganishi)."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="aliases",
        verbose_name=_("mahsulot"),
    )
    alias_text = models.CharField(_("nom"), max_length=255)
    supplier = models.ForeignKey(
        "warehouse.Supplier", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="product_aliases", verbose_name=_("yetkazib beruvchi"),
    )
    hit_count = models.PositiveIntegerField(_("ishlatilgan"), default=1)

    class Meta:
        verbose_name = _("mahsulot nomi (alias)")
        verbose_name_plural = _("mahsulot nomlari (alias)")
        ordering = ("-hit_count",)
        constraints = [
            models.UniqueConstraint(
                fields=["product", "alias_text", "supplier"],
                name="uniq_alias_product_text_supplier",
            )
        ]

    def __str__(self) -> str:
        return f"{self.alias_text} → {self.product.sku}"
