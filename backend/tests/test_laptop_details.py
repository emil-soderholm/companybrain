"""Tests for the laptop details endpoint and service."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.laptops import get_laptop_details


# Laitetietokortin (/api/laptops/{device_id}) yksikkötestit: varmistavat demoskenaario 1:n
# (LT-1042 näyttää omistajan CUST-002 ja linkitetyn tiketin HD-230) sekä virhetilat 404 ja 503.
client = TestClient(app)


LAPTOP_DETAILS_RESULT = {
    "device_id": "LT-1042",
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "manufacturer": "Lenovo",
    "model": "ThinkPad T14",
    "serial_number": "TEST-SERIAL-1042",
    "operating_system": "Windows 11 Pro",
    "site": "West Quay",
    "status": "in_repair",
    "tickets": [
        {
            "ticket_id": "HD-230",
            "opened_at": datetime(
                2026,
                11,
                20,
                17,
                30,
                tzinfo=timezone.utc,
            ),
            "title": "Laptop will not start",
            "status": "open",
            "resolution": None,
        }
    ],
}


@patch("app.routers.laptops.get_laptop_details")
def test_laptop_details_returns_device_customer_and_tickets(
    mock_get_laptop_details,
) -> None:
    mock_get_laptop_details.return_value = LAPTOP_DETAILS_RESULT

    response = client.get("/api/laptops/LT-1042")

    assert response.status_code == 200
    assert response.json()["device_id"] == "LT-1042"
    assert response.json()["customer_id"] == "CUST-002"
    assert response.json()["tickets"][0]["ticket_id"] == "HD-230"
    mock_get_laptop_details.assert_called_once_with("LT-1042")


@patch(
    "app.routers.laptops.get_laptop_details",
    return_value=None,
)
def test_laptop_details_returns_404_for_unknown_device(
    mock_get_laptop_details,
) -> None:
    response = client.get("/api/laptops/LT-9999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Laptop not found."}
    mock_get_laptop_details.assert_called_once_with("LT-9999")


# Varmistaa että myös uusi tai viaton laite ilman tikettejä palauttaa siistin tyhjän listan ([]).
@patch("app.routers.laptops.get_laptop_details")
def test_laptop_details_supports_empty_ticket_list(
    mock_get_laptop_details,
) -> None:
    mock_get_laptop_details.return_value = {
        **LAPTOP_DETAILS_RESULT,
        "tickets": [],
    }

    response = client.get("/api/laptops/LT-1042")

    assert response.status_code == 200
    assert response.json()["tickets"] == []


@patch("app.routers.laptops.get_laptop_details")
def test_laptop_details_returns_503_for_database_error(
    mock_get_laptop_details,
) -> None:
    mock_get_laptop_details.side_effect = psycopg.OperationalError(
        "Connection failed"
    )

    response = client.get("/api/laptops/LT-1042")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Laptop data is temporarily unavailable.",
    }
    assert "Connection failed" not in response.text


# Testaa palvelukerrosta pienen kirjainkoon syötteellä ("lt-1042") varmistaen normalisoinnin ("LT-1042")
# sekä molempien parametrisoitujen SQL-kyselyiden suorittamisen.
@patch("app.services.laptops.get_connection")
def test_laptop_details_service_uses_parameterised_queries(
    mock_get_connection,
) -> None:
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    laptop_row = {
        key: value
        for key, value in LAPTOP_DETAILS_RESULT.items()
        if key != "tickets"
    }
    cursor.fetchone.return_value = laptop_row
    cursor.fetchall.return_value = LAPTOP_DETAILS_RESULT["tickets"]

    result = get_laptop_details("lt-1042")

    assert result is not None
    assert result["device_id"] == "LT-1042"
    assert result["tickets"][0]["ticket_id"] == "HD-230"
    assert cursor.execute.call_count == 2

    laptop_call = cursor.execute.call_args_list[0]
    ticket_call = cursor.execute.call_args_list[1]

    assert laptop_call.args[1] == ("LT-1042",)
    assert ticket_call.args[1] == ("LT-1042",)


# Puuttuvalla laitteella toista tikettikyselyä ei suoriteta turhaan (call_count == 1).
@patch("app.services.laptops.get_connection")
def test_laptop_details_service_returns_none_for_unknown_device(
    mock_get_connection,
) -> None:
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = None

    result = get_laptop_details("LT-9999")

    assert result is None
    assert cursor.execute.call_count == 1