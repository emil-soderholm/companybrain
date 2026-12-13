"""Database queries for loan inventory snapshot records."""

from typing import Any

from psycopg.rows import dict_row

from app.services.database import get_connection

SNAPSHOT_WARNING = (
    "Inventory status reflects the last recorded snapshot. "
    "Confirm live availability and pickup arrangement with the Service Desk "
    "or duty technician before promising a pickup time."
)

LIST_LOAN_INVENTORY_SQL = """
    SELECT
        loan_device_id,
        model,
        pickup_site,
        status,
        last_checked_at
    FROM loan_inventory
    ORDER BY loan_device_id
"""


def list_loan_inventory() -> list[dict[str, Any]]:
    """Return all recorded loan laptop snapshot entries."""
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(LIST_LOAN_INVENTORY_SQL)
            rows = cursor.fetchall()

    return [dict(row) for row in rows]
