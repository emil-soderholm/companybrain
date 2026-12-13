"""Tests for Company Brain PostgreSQL utilities."""

from unittest.mock import MagicMock, patch

import psycopg

from app.services.database import check_database_connection


# Mockataan get_connection(), jotta tietokantayhteyden terveystarkistusta voidaan testata
# luotettavasti CI/kehityskoneella myös ilman pyörivää PostgreSQL-palvelinta.
@patch("app.services.database.get_connection")
def test_database_check_returns_true_for_select_one(
    mock_get_connection,
) -> None:
    """Database check should succeed when SELECT 1 returns one."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = (1,)

    result = check_database_connection()

    assert result is True
    cursor.execute.assert_called_once_with("SELECT 1")
    cursor.fetchone.assert_called_once_with()


# Varmistaa että poikkeava tai tyhjä kyselytulos tulkitaan epäonnistumiseksi (False).
@patch("app.services.database.get_connection")
def test_database_check_returns_false_for_unexpected_result(
    mock_get_connection,
) -> None:
    """Database check should fail for an unexpected query result."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = None

    result = check_database_connection()

    assert result is False
    cursor.execute.assert_called_once_with("SELECT 1")
    cursor.fetchone.assert_called_once_with()


# Varmistaa että psycopg.OperationalError ei kaada API-käsittelijää eikä paljasta salasanaa/IP:tä,
# vaan palauttaa turvallisesti False.
@patch("app.services.database.get_connection")
def test_database_check_returns_false_for_psycopg_error(
    mock_get_connection,
) -> None:
    """Database errors should produce a safe unavailable result."""
    mock_get_connection.side_effect = psycopg.OperationalError(
        "Database unavailable"
    )

    result = check_database_connection()

    assert result is False