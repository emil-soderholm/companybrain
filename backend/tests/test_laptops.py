"""Tests for laptop search endpoints and service."""

from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.laptops import search_laptops


# Laitehaun (/api/laptops?q=...) testit: varmistavat haun toimivuuden, tyhjien hakujen 422-torjunnan,
# 503-virhekäsittelyn ja SQL-injektiota estävän parametrisoinnin.
client = TestClient(app)


LAPTOP_RESULT = {
    "device_id": "LT-1042",
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "manufacturer": "Lenovo",
    "model": "ThinkPad T14",
    "serial_number": "TEST-SERIAL-1042",
    "operating_system": "Windows 11 Pro",
    "site": "West Quay",
    "status": "in_repair",
}


@patch("app.routers.laptops.search_laptops")
def test_laptop_search_returns_matching_device(
    mock_search_laptops,
) -> None:
    """Laptop search should return a matching device and owner."""
    mock_search_laptops.return_value = [LAPTOP_RESULT]

    response = client.get("/api/laptops?q=LT-1042")

    assert response.status_code == 200
    assert response.json() == {
        "items": [LAPTOP_RESULT],
        "count": 1,
    }
    mock_search_laptops.assert_called_once_with("LT-1042")


@patch("app.routers.laptops.search_laptops", return_value=[])
def test_laptop_search_returns_empty_result(
    mock_search_laptops,
) -> None:
    """Unknown devices should return an empty successful result."""
    response = client.get("/api/laptops?q=UNKNOWN")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "count": 0,
    }


def test_laptop_search_requires_query() -> None:
    """Missing query should return a validation error."""
    response = client.get("/api/laptops")

    assert response.status_code == 422


def test_laptop_search_rejects_blank_query() -> None:
    """Whitespace-only query should return a validation error."""
    response = client.get("/api/laptops?q=%20%20")

    assert response.status_code == 422


# Tietoturva: tietokantavirheen raakaviesti ei saa vuotaa API-vastaukseen.
@patch("app.routers.laptops.search_laptops")
def test_laptop_search_returns_503_for_database_error(
    mock_search_laptops,
) -> None:
    """Database failure should return a safe error response."""
    mock_search_laptops.side_effect = psycopg.OperationalError(
        "Connection failed"
    )

    response = client.get("/api/laptops?q=LT-1042")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Laptop data is temporarily unavailable."
    }
    assert "Connection failed" not in response.text


# Varmistaa että kaikki 5 hakukenttää (ID, sarjanumero, valmistaja, malli, tila) sidotaan SQL-parametreina.
@patch("app.services.laptops.get_connection")
def test_laptop_service_uses_parameterised_search(
    mock_get_connection,
) -> None:
    """Laptop service should pass search terms as SQL parameters."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchall.return_value = [LAPTOP_RESULT]

    result = search_laptops("LT-1042")

    assert result[0]["device_id"] == "LT-1042"

    executed_sql, executed_parameters = cursor.execute.call_args.args

    assert "ILIKE %s" in executed_sql
    assert executed_parameters == (
        "%LT-1042%",
        "%LT-1042%",
        "%LT-1042%",
        "%LT-1042%",
        "%LT-1042%",
    )