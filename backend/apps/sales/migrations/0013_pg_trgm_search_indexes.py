# PostgreSQL uchun qidiruv (icontains) tezlashtiruvchi pg_trgm GIN indekslari.
# SQLite test muhitida xavfsiz o'tkazib yuboriladi; PostgreSQL da CONCURRENTLY ishlaydi.

from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations

_TRGM_INDEXES = (
    ("clients_client_name_trgm_idx", "clients_client", "name"),
    ("clients_client_phone_trgm_idx", "clients_client", "phone"),
    ("catalog_product_name_trgm_idx", "catalog_product", "name"),
    ("sales_sale_number_trgm_idx", "sales_sale", "number"),
)


def _create_trgm_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        for idx_name, table, column in _TRGM_INDEXES:
            cursor.execute(
                f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {idx_name} "
                f"ON {table} USING gin ({column} gin_trgm_ops);"
            )


def _drop_trgm_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        for idx_name, _table, _column in _TRGM_INDEXES:
            cursor.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {idx_name};")


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("catalog", "0001_initial"),
        ("clients", "0009_client_clients_cli_branch__7e7506_idx_and_more"),
        ("sales", "0012_debt_debt_open_status_due_idx_and_more"),
    ]

    operations = [
        TrigramExtension(),
        migrations.RunPython(_create_trgm_indexes, _drop_trgm_indexes),
    ]
