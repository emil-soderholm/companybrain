"""Database queries for support ticket records."""

from typing import Any

from psycopg.rows import dict_row

from app.services.database import get_connection

# Huomaa LEFT JOIN laptops: osa tiketeistä (kuten HD-210 ja HD-221) koskee käyttäjätilejä
# tai MFA:ta eikä niillä ole laitetunnusta (device_id IS NULL). Tavallinen INNER JOIN
# pudottaisi nämä tiketit kokonaan pois tuloksista, joten LEFT JOIN on välttämätön.
TICKET_DETAILS_SQL = """
    SELECT
        support_tickets.ticket_id,
        support_tickets.customer_id,
        customers.organisation_name,
        support_tickets.device_id,
        laptops.manufacturer AS device_manufacturer,
        laptops.model AS device_model_name,
        laptops.status AS device_status,
        support_tickets.opened_at,
        support_tickets.title,
        support_tickets.description,
        support_tickets.status,
        support_tickets.resolution
    FROM support_tickets
    JOIN customers
        ON customers.customer_id = support_tickets.customer_id
    LEFT JOIN laptops
        ON laptops.device_id = support_tickets.device_id
    WHERE support_tickets.ticket_id = %s
"""

# Vuoronvaihtomuistiot haetaan erikseen aikajärjestyksessä (uusin ensin), jotta
# päivystäjän viimeisimmät huomiot (esim. HD-230 17:55) näkyvät ylimpänä.
TICKET_HANDOVERS_SQL = """
    SELECT
        source_filename,
        recorded_at,
        note_text
    FROM shift_handovers
    WHERE ticket_id = %s
    ORDER BY recorded_at DESC
"""


def get_ticket_details(ticket_id: str) -> dict[str, Any] | None:
    """Return ticket details, optional device info, and linked shift handovers."""
    # Tunnisteen normalisointi takaa että sekä "hd-230" että "HD-230" osuvat ensiöavaimeen.
    normalized_ticket_id = ticket_id.strip().upper()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(TICKET_DETAILS_SQL, (normalized_ticket_id,))
            row = cursor.fetchone()

            if row is None:
                return None

            cursor.execute(TICKET_HANDOVERS_SQL, (normalized_ticket_id,))
            handovers = cursor.fetchall()

    # Yhdistetään valmistaja ja malli luettavaksi laitenimeksi (esim. "Dell Latitude 5450");
    # laitteettomilla tiketeillä molemmat ovat None, jolloin device_model jää siististi Noneksi.
    ticket = dict(row)
    manufacturer = ticket.pop("device_manufacturer", None)
    model_name = ticket.pop("device_model_name", None)
    if manufacturer and model_name:
        ticket["device_model"] = f"{manufacturer} {model_name}"
    else:
        ticket["device_model"] = model_name

    ticket["handovers"] = [dict(handover) for handover in handovers]
    return ticket
