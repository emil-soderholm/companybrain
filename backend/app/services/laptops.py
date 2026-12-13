"""Database queries for laptop records."""

from typing import Any

from psycopg.rows import dict_row

from app.services.database import get_connection


# Laitehaku liittää mukaan omistavan asiakkaan nimen JOIN-lauseella yhdellä kyselyllä,
# jotta hakutulos näyttää heti kenelle kannettava kuuluu ilman ylimääräisiä N+1-kutsuja.
# LIMIT 50 suojaa käyttöliittymää ja muistia liian suurilta tulosjoukoilta.
LAPTOP_SEARCH_SQL = """
    SELECT
        laptops.device_id,
        laptops.customer_id,
        customers.organisation_name,
        laptops.manufacturer,
        laptops.model,
        laptops.serial_number,
        laptops.operating_system,
        laptops.site,
        laptops.status
    FROM laptops
    JOIN customers
        ON customers.customer_id = laptops.customer_id
    WHERE laptops.device_id ILIKE %s
       OR laptops.serial_number ILIKE %s
       OR laptops.manufacturer ILIKE %s
       OR laptops.model ILIKE %s
       OR laptops.status ILIKE %s
    ORDER BY laptops.device_id
    LIMIT 50
"""
# Yksittäisen laitteen perustietokysely tarkalla ensiöavaimella (device_id).
LAPTOP_DETAILS_SQL = """
    SELECT
        laptops.device_id,
        laptops.customer_id,
        customers.organisation_name,
        laptops.manufacturer,
        laptops.model,
        laptops.serial_number,
        laptops.operating_system,
        laptops.site,
        laptops.status
    FROM laptops
    JOIN customers
        ON customers.customer_id = laptops.customer_id
    WHERE laptops.device_id = %s
"""


# Laitteeseen linkitetyt tiketit haetaan erillisellä kyselyllä uusimmasta vanhimpaan,
# jotta useat tiketit eivät monista saman laitteen ja asiakkaan rivejä SQL-liitoksessa.
LAPTOP_TICKETS_SQL = """
    SELECT
        ticket_id,
        opened_at,
        title,
        status,
        resolution
    FROM support_tickets
    WHERE device_id = %s
    ORDER BY opened_at DESC
"""

def search_laptops(query: str) -> list[dict[str, Any]]:
    """Search laptops and include their owning customer."""
    # Ympäröidään hakutermi prosenttimerkeillä osittaista ILIKE-osumaakin varten.
    search_pattern = f"%{query.strip()}%"

    # dict_row muuntaa tulosrivit suoraan Pydantic-skeeman hyväksymiksi sanakirjoiksi.
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                LAPTOP_SEARCH_SQL,
                (
                    search_pattern,
                    search_pattern,
                    search_pattern,
                    search_pattern,
                    search_pattern,
                ),
            )
            rows = cursor.fetchall()

    return [dict(row) for row in rows]

def get_laptop_details(device_id: str) -> dict[str, Any] | None:
    """Return one laptop, its customer, and its linked tickets."""
    # Normalisoidaan laitetunnus isoiksi kirjaimiksi (esim. lt-1042 -> LT-1042),
    # jotta teknikko löytää laitteen myös pienillä kirjaimilla haettuna.
    normalized_device_id = device_id.strip().upper()

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                LAPTOP_DETAILS_SQL,
                (normalized_device_id,),
            )
            laptop = cursor.fetchone()

            if laptop is None:
                return None

            cursor.execute(
                LAPTOP_TICKETS_SQL,
                (normalized_device_id,),
            )
            tickets = cursor.fetchall()

    result = dict(laptop)
    result["tickets"] = [dict(ticket) for ticket in tickets]

    return result