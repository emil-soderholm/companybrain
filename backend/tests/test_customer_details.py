"""Customer Details -endpointin ja palvelulogiikan testit."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.customers import get_customer_details


client = TestClient(app)


# Synteettinen testidata: oikeaa PostgreSQL-yhteyttä ei tarvita.
CUSTOMER_RESULT = {
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "support_email": "support@example.test",
    "site": "West Quay",
    "laptops": [
        {
            "device_id": "LT-1042",
            "manufacturer": "Lenovo",
            "model": "ThinkPad T14",
            "serial_number": "TEST-1042",
            "operating_system": "Windows 11",
            "site": "West Quay",
            "status": "in_repair",
        }
    ],
    "agreements": [
        {
            "agreement_id": "AGR-002-2026B",
            "title": "Premium Support",
            "support_plan": "Premium",
            "valid_from": date(2026, 10, 1),
            "valid_until": date(2027, 9, 30),
            "status": "Current",
        }
    ],
    "tickets": [
        {
            "ticket_id": "HD-210",
            "device_id": None,
            "opened_at": datetime(2026, 11, 20, tzinfo=timezone.utc),
            "title": "Account issue",
            "description": "Unable to sign in",
            "status": "open",
            "resolution": None,
        }
    ],
}


@patch("app.routers.customers.get_customer_details")
def test_customer_details_returns_related_records(mock_get_details):
    """Endpoint palauttaa asiakkaan ja siihen liittyvät tietueet."""
    mock_get_details.return_value = CUSTOMER_RESULT

    response = client.get("/api/customers/CUST-002")

    assert response.status_code == 200
    body = response.json()
    assert body["customer_id"] == "CUST-002"
    assert body["laptops"][0]["device_id"] == "LT-1042"
    assert body["agreements"][0]["status"] == "Current"
    assert body["tickets"][0]["device_id"] is None
    mock_get_details.assert_called_once_with("CUST-002", None)


@patch("app.routers.customers.get_customer_details", return_value=None)
def test_customer_details_returns_404(mock_get_details):
    """Tuntematon asiakas palauttaa HTTP 404."""
    response = client.get("/api/customers/CUST-999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Customer not found."}


@patch("app.routers.customers.get_customer_details")
def test_customer_details_returns_503(mock_get_details):
    """Tietokantavirhe palautetaan paljastamatta sisäisiä tietoja."""
    mock_get_details.side_effect = psycopg.OperationalError(
        "Database connection failed"
    )

    response = client.get("/api/customers/CUST-002")

    assert response.status_code == 503
    assert "Database connection failed" not in response.text


@patch("app.services.customers.get_connection")
def test_customer_details_service_and_agreement_validity(mock_connection):
    """Palvelu hakee suhteet ja laskee sopimuksen voimassaolon."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchone.return_value = {
        "customer_id": "CUST-002",
        "organisation_name": "West Quay Accounting",
        "support_email": "support@example.test",
        "site": "West Quay",
    }

    cursor.fetchall.side_effect = [
        CUSTOMER_RESULT["laptops"],
        [
            {
                "agreement_id": "AGR-002-2026B",
                "title": "Premium Support",
                "support_plan": "Premium",
                "valid_from": date(2026, 10, 1),
                "valid_until": date(2027, 9, 30),
            }
        ],
        CUSTOMER_RESULT["tickets"],
    ]

    result = get_customer_details("cust-002", as_of=date(2026, 11, 20))

    assert result is not None
    assert result["customer_id"] == "CUST-002"
    assert result["agreements"][0]["status"] == "Current"
    assert result["tickets"][0]["device_id"] is None
    assert cursor.execute.call_count == 4

    # Sama asiakastunniste välitetään kaikille neljälle kyselylle.
    for call in cursor.execute.call_args_list:
        assert call.args[1] == ("CUST-002",)


@patch("app.services.customers.get_connection")
def test_customer_details_returns_none_for_unknown_customer(mock_connection):
    """Suhteita ei haeta, jos asiakasta ei löydy."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = None

    result = get_customer_details("CUST-999")

    assert result is None
    assert cursor.execute.call_count == 1