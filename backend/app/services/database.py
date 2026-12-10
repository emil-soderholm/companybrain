"""PostgreSQL connection utilities for the Company Brain backend."""

import psycopg
from psycopg import Connection

from app.config import get_settings


def get_connection() -> Connection:
    """Open and return a PostgreSQL connection.

    The caller is responsible for closing the returned connection.
    """
    settings = get_settings()

    return psycopg.connect(
        settings.database_url,
        connect_timeout=3,
    )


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