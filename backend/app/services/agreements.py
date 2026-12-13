"""Database queries and validity logic for support agreements."""

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row

from app.services.database import get_connection

HELSINKI_TZ = ZoneInfo("Europe/Helsinki")

AGREEMENT_DETAILS_SQL = """
    SELECT
        agreements.agreement_id,
        agreements.customer_id,
        customers.organisation_name,
        agreements.title,
        agreements.support_plan,
        agreements.valid_from,
        agreements.valid_until,
        agreements.pdf_filename
    FROM agreements
    JOIN customers
        ON customers.customer_id = agreements.customer_id
    WHERE agreements.agreement_id = %s
"""

AGREEMENT_PDF_SQL = """
    SELECT
        agreement_id,
        pdf_filename,
        pdf_bytes
    FROM agreements
    WHERE agreement_id = %s
"""


def compute_agreement_status(
    valid_from: date,
    valid_until: date,
    reference_date: date | None = None,
) -> str:
    """Return Current, Upcoming, or Expired using inclusive end dates."""
    target_date = reference_date or datetime.now(HELSINKI_TZ).date()
    if target_date < valid_from:
        return "Upcoming"
    if target_date <= valid_until:
        return "Current"
    return "Expired"


def get_agreement_details(
    agreement_id: str,
    as_of: date | None = None,
) -> dict[str, Any] | None:
    """Return agreement metadata and computed validity status."""
    normalized_id = agreement_id.strip().upper()
    reference_date = as_of or datetime.now(HELSINKI_TZ).date()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(AGREEMENT_DETAILS_SQL, (normalized_id,))
            row = cursor.fetchone()

    if row is None:
        return None

    result = dict(row)
    result["status"] = compute_agreement_status(
        result["valid_from"],
        result["valid_until"],
        reference_date,
    )
    result["pdf_url"] = f"/api/agreements/{result['agreement_id']}/pdf"
    return result


def get_agreement_pdf(agreement_id: str) -> dict[str, Any] | None:
    """Return raw PDF bytes and filename for an agreement."""
    normalized_id = agreement_id.strip().upper()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(AGREEMENT_PDF_SQL, (normalized_id,))
            row = cursor.fetchone()

    if row is None:
        return None

    result = dict(row)
    result["pdf_bytes"] = bytes(result["pdf_bytes"])
    return result
