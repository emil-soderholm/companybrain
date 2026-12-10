"""Database queries for customer records."""

from psycopg.rows import dict_row

from app.services.database import get_connection


CUSTOMER_SEARCH_SQL = """
    SELECT
        customer_id,
        organisation_name,
        support_email,
        site
    FROM customers
    WHERE customer_id ILIKE %s
       OR organisation_name ILIKE %s
    ORDER BY organisation_name, customer_id
    LIMIT 50
"""


def search_customers(query: str) -> list[dict[str, str]]:
    """Search customers by ID or organisation name."""
    search_pattern = f"%{query.strip()}%"

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                CUSTOMER_SEARCH_SQL,
                (search_pattern, search_pattern),
            )
            rows = cursor.fetchall()

    return [dict(row) for row in rows]