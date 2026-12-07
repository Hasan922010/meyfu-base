"""Konteyner birligi (xalta/quti/karopka) bilan pack_quantity > 1 saqlangan tovarlarni tuzatish."""
from decimal import Decimal

from django.db import migrations

CONTAINER_UNITS = {"karopka", "xalta", "quti", "qop", "pachka", "blok"}


def fix_container_unit_products(apps, schema_editor):
    Product = apps.get_model("catalog", "Product")
    Unit = apps.get_model("catalog", "Unit")

    to_fix = []
    for product in Product.objects.select_related("unit").filter(pack_quantity__gt=Decimal("1")):
        unit_short = (getattr(product.unit, "short_name", "") or "").strip()
        unit_key = unit_short.lower()
        pack_type = (product.package_type or "").strip()
        if unit_key in CONTAINER_UNITS and (not pack_type or pack_type.lower() == unit_key):
            to_fix.append((product, unit_key))

    if not to_fix:
        return

    dona_unit = Unit.objects.filter(short_name__iexact="dona").first()
    if dona_unit is None:
        dona_unit, _ = Unit.objects.get_or_create(
            name="Dona", defaults={"short_name": "dona"}
        )

    for product, unit_key in to_fix:
        product.package_type = unit_key
        product.unit = dona_unit
        product.save(update_fields=["package_type", "unit", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0007_product_warehouse"),
    ]

    operations = [
        migrations.RunPython(fix_container_unit_products, migrations.RunPython.noop),
    ]
