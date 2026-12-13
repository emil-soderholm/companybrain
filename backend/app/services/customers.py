"""Asiakastietojen hakeminen PostgreSQL-tietokannasta.

Tietokantakyselyt pidetään erillään API-reiteistä, jotta
tietojen käsittelyä voidaan testata ja muuttaa itsenäisesti.
"""

from datetime import date, datetime
from typing import Any

from psycopg.rows import dict_row

# Keskitetty apuri HELSINKI_TZ takaa, että päivämäärän vaihtuminen ja sopimusten
# voimassaolotarkistukset vastaavat aina Ember Island IT Servicesin aikavyöhykettä.
from app.services.agreements import HELSINKI_TZ, compute_agreement_status
from app.services.database import get_connection


# ILIKE mahdollistaa kirjainkoosta riippumattoman haun.
# SQL-parametrit estävät käyttäjän syötteen suorittamisen SQL-koodina.
# LIMIT 50 rajaa kerralla palautettavien asiakkaiden määrää.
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


# Asiakas haetaan yksilöivällä tunnisteella.
CUSTOMER_DETAILS_SQL = """
    SELECT
        customer_id,
        organisation_name,
        support_email,
        site
    FROM customers
    WHERE customer_id = %s
"""


# Sopimuksista haetaan vain metatiedot.
# PDF-sisältö palautetaan erillisellä endpointilla.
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


# Laitteet yhdistetään asiakkaaseen customer_id-viiteavaimella.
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


# Kaikki asiakkaan tiketit haetaan, myös ilman laitetunnistetta.
# Uusimmat tiketit palautetaan ensimmäisinä.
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


# Voimassa olevat sopimukset näytetään ensin,
# sitten tulevat ja lopuksi päättyneet sopimukset.
_STATUS_SORT_ORDER = {
    "Current": 0,
    "Upcoming": 1,
    "Expired": 2,
}


def search_customers(query: str) -> list[dict[str, str]]:
    """Hakee asiakkaita tunnisteella tai organisaation nimellä."""

    # Prosenttimerkit mahdollistavat myös osittaiset hakutulokset.
    search_pattern = f"%{query.strip()}%"

    # Yhteinen tietokantafunktio käyttää DATABASE_URL-asetusta.
    # dict_row palauttaa rivit sanakirjoina JSON-vastausta varten.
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
    """Palauttaa asiakkaan tiedot, sopimukset, laitteet ja tiketit."""

    # Tunniste normalisoidaan vastaamaan tietokannan tunnisteita.
    normalized_customer_id = customer_id.strip().upper()

    # as_of mahdollistaa sopimusten tarkastelun myös menneeltä päivältä.
    # Oletuksena käytetään Suomen aikavyöhykkeen mukaista päivää.
    reference_date = as_of or datetime.now(HELSINKI_TZ).date()

    # Neljä erillistä kyselyä välttää suuren JOIN-kyselyn,
    # jossa laitteet, sopimukset ja tiketit monistaisivat rivejä.
    # Kaikki kyselyt suoritetaan samalla tietokantayhteydellä.
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:

            cursor.execute(
                CUSTOMER_DETAILS_SQL,
                (normalized_customer_id,),
            )
            customer = cursor.fetchone()

            # Puuttuvasta asiakkaasta palautetaan None.
            # API-router muuttaa sen HTTP 404 -vastaukseksi.
            if customer is None:
                return None

            cursor.execute(
                CUSTOMER_AGREEMENTS_SQL,
                (normalized_customer_id,),
            )
            agreement_rows = cursor.fetchall()

            cursor.execute(
                CUSTOMER_LAPTOPS_SQL,
                (normalized_customer_id,),
            )
            laptop_rows = cursor.fetchall()

            cursor.execute(
                CUSTOMER_TICKETS_SQL,
                (normalized_customer_id,),
            )
            ticket_rows = cursor.fetchall()

    agreements: list[dict[str, Any]] = []

    for row in agreement_rows:
        item = dict(row)

        # Käytetään yhteistä sopimuspalvelua, jotta voimassaolo
        # lasketaan samalla tavalla kaikissa API-endpointeissa.
        item["status"] = compute_agreement_status(
            item["valid_from"],
            item["valid_until"],
            reference_date,
        )

        # Frontend voi avata PDF:n tämän API-osoitteen kautta.
        # PDF:n binäärisisältöä ei sisällytetä asiakasvastaukseen.
        item["pdf_url"] = (
            f"/api/agreements/{item['agreement_id']}/pdf"
        )

        agreements.append(item)

    # Sopimukset järjestetään ensin tilan ja sitten
    # päättymispäivän perusteella.
    agreements.sort(
        key=lambda item: (
            _STATUS_SORT_ORDER.get(item["status"], 99),
            -item["valid_until"].toordinal(),
            item["agreement_id"],
        )
    )

    # Kaikki asiakastiedot palautetaan yhdellä API-kutsulla.
    # Erilliset listat helpottavat frontendin näkymien toteutusta.
    result = dict(customer)
    result["agreements"] = agreements
    result["laptops"] = [dict(row) for row in laptop_rows]
    result["tickets"] = [dict(row) for row in ticket_rows]

    return result