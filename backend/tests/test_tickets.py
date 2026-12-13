"""Tests for the support ticket details endpoint and service."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.tickets import get_ticket_details

# Tikettien (/api/tickets/{id}) yksikkötestit: kattavat erityisesti demoskenaarion 4 (laitteeton
# tiketti HD-210) ja demoskenaarion 5 (vuoronvaihtomuistio HD-230:lle perjantai-illalta).
client = TestClient(app)

TICKET_WITH_DEVICE = {
    "ticket_id": "HD-230",
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "device_id": "LT-1042",
    "device_model": "Dell Latitude 5450",
    "device_status": "in_repair",
    "opened_at": datetime(2026, 11, 20, 15, 30, tzinfo=timezone.utc),
    "title": "Laptop fails on Friday evening",
    "description": "Laptop stays off with an approved charger connected directly.",
    "status": "open",
    "resolution": None,
    "handovers": [
        {
            "source_filename": "shift-handover-2026-11-20.txt",
            "recorded_at": datetime(2026, 11, 20, 15, 55, tzinfo=timezone.utc),
            "note_text": "Duty technician still needs to confirm a suitable unit.",
        }
    ],
}

TICKET_WITHOUT_DEVICE = {
    "ticket_id": "HD-210",
    "customer_id": "CUST-003",
    "organisation_name": "Harbour Room Events",
    "device_id": None,
    "device_model": None,
    "device_status": None,
    "opened_at": datetime(2026, 11, 3, 8, 10, tzinfo=timezone.utc),
    "title": "Sign-in problem after a phone change",
    "description": "Employee could not use their previous authentication method.",
    "status": "resolved",
    "resolution": "Restored access after identity verification.",
    "handovers": [],
}


# Varmistaa että tiketti + siihen liitetty shift_handovers-lista palautuvat oikein (demoskenaario 5).
@patch("app.routers.tickets.get_ticket_details")
def test_ticket_details_returns_ticket_and_handovers(mock_get_ticket_details) -> None:
    mock_get_ticket_details.return_value = TICKET_WITH_DEVICE

    response = client.get("/api/tickets/HD-230")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ticket_id"] == "HD-230"
    assert payload["device_id"] == "LT-1042"
    assert payload["handovers"][0]["source_filename"] == "shift-handover-2026-11-20.txt"


# Varmistaa että laitteeton MFA/tili-tiketti (device_id = None, kuten HD-210) ei aiheuta virhettä (demoskenaario 4).
@patch("app.routers.tickets.get_ticket_details")
def test_ticket_details_supports_null_device_id(mock_get_ticket_details) -> None:
    mock_get_ticket_details.return_value = TICKET_WITHOUT_DEVICE

    response = client.get("/api/tickets/HD-210")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ticket_id"] == "HD-210"
    assert payload["customer_id"] == "CUST-003"
    assert payload["device_id"] is None
    assert payload["handovers"] == []


@patch("app.routers.tickets.get_ticket_details", return_value=None)
def test_ticket_details_returns_404_for_unknown_ticket(mock_get_ticket_details) -> None:
    response = client.get("/api/tickets/HD-999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found."}


@patch("app.routers.tickets.get_ticket_details")
def test_ticket_details_returns_503_for_database_error(mock_get_ticket_details) -> None:
    mock_get_ticket_details.side_effect = psycopg.OperationalError("Socket error")

    response = client.get("/api/tickets/HD-230")

    assert response.status_code == 503
    assert response.json() == {"detail": "Ticket data is temporarily unavailable."}
    assert "Socket error" not in response.text


# Testaa palvelukerroksen LEFT JOIN -käsittelyä: kun laitepuoli on NULL, device_model pysyy None-arvona
# eikä None + " " + None -yhdistelmä tuota virheellistä tekstiä.
@patch("app.services.tickets.get_connection")
def test_ticket_details_service_handles_null_device_and_joins_handovers(
    mock_get_connection,
) -> None:
    connection = MagicMock()
    cursor = MagicMock()
    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchone.return_value = {
        "ticket_id": "HD-210",
        "customer_id": "CUST-003",
        "organisation_name": "Harbour Room Events",
        "device_id": None,
        "device_manufacturer": None,
        "device_model_name": None,
        "device_status": None,
        "opened_at": TICKET_WITHOUT_DEVICE["opened_at"],
        "title": TICKET_WITHOUT_DEVICE["title"],
        "description": TICKET_WITHOUT_DEVICE["description"],
        "status": "resolved",
        "resolution": TICKET_WITHOUT_DEVICE["resolution"],
    }
    cursor.fetchall.return_value = []

    result = get_ticket_details("hd-210")

    assert result is not None
    assert result["ticket_id"] == "HD-210"
    assert result["device_id"] is None
    assert result["device_model"] is None
    assert cursor.execute.call_args_list[0].args[1] == ("HD-210",)
    assert cursor.execute.call_args_list[1].args[1] == ("HD-210",)
