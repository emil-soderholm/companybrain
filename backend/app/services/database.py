"""PostgreSQL connection utilities for the Company Brain backend."""

import psycopg
from psycopg import Connection

from app.config import get_settings


# Avataan uusi PostgreSQL-yhteys keskitetysti asetuksista haetulla DATABASE_URL:lla.
# Lyhyt 3 sekunnin connect_timeout estää API-pyyntöjä jumiutumasta pitkäksi aikaa,
# jos LXC 3 -tietokantakontti on tilapäisesti tavoittamattomissa.
def get_connection() -> Connection:
    """Open and return a PostgreSQL connection.

    The caller is responsible for closing the returned connection.
    """
    settings = get_settings()

    return psycopg.connect(
        settings.database_url,
        connect_timeout=3,
    )


# Terveystarkistus ajaa mahdollisimman kevyen SELECT 1 -kyselyn.
# Jos tietokanta epäonnistuu, poikkeuksen yksityiskohtia ei vuodeta ulos (niissä voi
# näkyä salasanoja tai verkkotopologiaa), vaan palautetaan vain False -> HTTP 503.
def check_database_connection() -> bool:
    """Return whether PostgreSQL accepts a simple health-check query.

    Exception details are intentionally not returned because database
    errors may contain internal connection information.
    """
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                result = cursor.fetchone()

        return result == (1,)
    except psycopg.Error:
        return False