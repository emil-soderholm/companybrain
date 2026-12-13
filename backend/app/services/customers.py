"""Database queries for customer records."""

from datetime import date, datetime
from typing import Any

from psycopg.rows import dict_row

from app.services.agreements import HELSINKI_TZ, compute_agreement_status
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

CUSTOMER_DETAILS_SQL = """
    SELECT
        customer_id,
        organisation_name,
        support_email,
        site
    FROM customers
    WHERE customer_id = %s
"""

CUSTOMER_AGREEMENTS_SQL = """
    SELECT
        agreement_id,
        title,
        support_plan,
        valid_from,
        valid_until,
        pdf_filename
    FROM agreements
    WHERE customer_id = %s
    ORDER BY valid_until DESC, agreement_id ASC
"""

CUSTOMER_LAPTOPS_SQL = """
    SELECT
        device_id,
        manufacturer,
        model,
        serial_number,
        operating_system,
        site,
        status
    FROM laptops
    WHERE customer_id = %s
    ORDER BY device_id
"""

CUSTOMER_TICKETS_SQL = """
    SELECT
        ticket_id,
        device_id,
        opened_at,
        title,
        description,
        status,
        resolution
    FROM support_tickets
    WHERE customer_id = %s
    ORDER BY opened_at DESC
"""

_STATUS_SORT_ORDER = {"Current": 0, "Upcoming": 1, "Expired": 2}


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


def get_customer_details(
    customer_id: str,
    as_of: date | None = None,
) -> dict[str, Any] | None:
    """Return a customer record with agreements, registered laptops, and tickets."""
    normalized_customer_id = customer_id.strip().upper()
    reference_date = as_of or datetime.now(HELSINKI_TZ).date()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(CUSTOMER_DETAILS_SQL, (normalized_customer_id,))
            customer = cursor.fetchone()

            if customer is None:
                return None

            cursor.execute(CUSTOMER_AGREEMENTS_SQL, (normalized_customer_id,))
            agreement_rows = cursor.fetchall()

            cursor.execute(CUSTOMER_LAPTOPS_SQL, (normalized_customer_id,))
            laptop_rows = cursor.fetchall()

            cursor.execute(CUSTOMER_TICKETS_SQL, (normalized_customer_id,))
            ticket_rows = cursor.fetchall()

    agreements: list[dict[str, Any]] = []
    for row in agreement_rows:
        item = dict(row)
        item["status"] = compute_agreement_status(
            item["valid_from"],
            item["valid_until"],
            reference_date,
        )
        item["pdf_url"] = f"/api/agreements/{item['agreement_id']}/pdf"
        agreements.append(item)

    agreements.sort(
        key=lambda item: (
            _STATUS_SORT_ORDER.get(item["status"], 99),
            -item["valid_until"].toordinal(),
            item["agreement_id"],
        )
    )

    result = dict(customer)
    result["agreements"] = agreements
    result["laptops"] = [dict(row) for row in laptop_rows]
    result["tickets"] = [dict(row) for row in ticket_rows]
    return result
