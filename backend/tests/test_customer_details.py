"""Tests for the customer details endpoint and service."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.customers import get_customer_details

client = TestClient(app)

CUSTOMER_DETAILS_RESULT = {
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "support_email": "it@westquay.example",
    "site": "Central Office",
    "agreements": [
        {
            "agreement_id": "AGR-002-2026B",
            "title": "Premium IT support",
            "support_plan": "Premium",
            "valid_from": date(2026, 10, 1),
            "valid_until": date(2027, 9, 30),
            "status": "Current",
            "pdf_filename": "agr-002-2026b.pdf",
            "pdf_url": "/api/agreements/AGR-002-2026B/pdf",
        },
        {
            "agreement_id": "AGR-002-2026A",
            "title": "Business IT support",
            "support_plan": "Business",
            "valid_from": date(2026, 1, 1),
            "valid_until": date(2026, 9, 30),
            "status": "Expired",
            "pdf_filename": "agr-002-2026a.pdf",
            "pdf_url": "/api/agreements/AGR-002-2026A/pdf",
        },
    ],
    "laptops": [
        {
            "device_id": "LT-1042",
            "manufacturer": "Dell",
            "model": "Latitude 5450",
            "serial_number": "EI-SAMPLE-1042",
            "operating_system": "Windows 11 Pro",
            "site": "Central Office",
            "status": "in_repair",
        }
    ],
    "tickets": [
        {
            "ticket_id": "HD-230",
            "device_id": "LT-1042",
            "opened_at": datetime(2026, 11, 20, 15, 30, tzinfo=timezone.utc),
            "title": "Laptop fails on Friday evening",
            "description": "Laptop stays off with an approved charger connected.",
            "status": "open",
            "resolution": None,
        },
        {
            "ticket_id": "HD-299",
            "device_id": None,
            "opened_at": datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc),
            "title": "Account sign-in question",
            "description": "No hardware attached.",
            "status": "resolved",
            "resolution": "Reset MFA method.",
        },
    ],
}


@patch("app.routers.customers.get_customer_details")
def test_customer_details_returns_agreements_laptops_and_tickets(
    mock_get_customer_details,
) -> None:
    mock_get_customer_details.return_value = CUSTOMER_DETAILS_RESULT

    response = client.get("/api/customers/CUST-002?as_of=2026-11-20")

    assert response.status_code == 200
    payload = response.json()
    assert payload["customer_id"] == "CUST-002"
    assert payload["agreements"][0]["status"] == "Current"
    assert payload["agreements"][1]["status"] == "Expired"
    assert payload["laptops"][0]["device_id"] == "LT-1042"
    assert payload["tickets"][1]["device_id"] is None
    mock_get_customer_details.assert_called_once_with("CUST-002", as_of=date(2026, 11, 20))


@patch("app.routers.customers.get_customer_details", return_value=None)
def test_customer_details_returns_404_for_unknown_customer(
    mock_get_customer_details,
) -> None:
    response = client.get("/api/customers/CUST-999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Customer not found."}
    mock_get_customer_details.assert_called_once_with("CUST-999", as_of=None)


@patch("app.routers.customers.get_customer_details")
def test_customer_details_returns_503_for_database_error(
    mock_get_customer_details,
) -> None:
    mock_get_customer_details.side_effect = psycopg.OperationalError("DB down")

    response = client.get("/api/customers/CUST-002")

    assert response.status_code == 503
    assert response.json() == {"detail": "Customer data is temporarily unavailable."}
    assert "DB down" not in response.text


@patch("app.services.customers.get_connection")
def test_customer_details_service_sorts_current_agreement_first(
    mock_get_connection,
) -> None:
    connection = MagicMock()
    cursor = MagicMock()
    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchone.return_value = {
        "customer_id": "CUST-002",
        "organisation_name": "West Quay Accounting",
        "support_email": "it@westquay.example",
        "site": "Central Office",
    }
    cursor.fetchall.side_effect = [
        [
            {
                "agreement_id": "AGR-002-2026A",
                "title": "Business IT support",
                "support_plan": "Business",
                "valid_from": date(2026, 1, 1),
                "valid_until": date(2026, 9, 30),
                "pdf_filename": "agr-002-2026a.pdf",
            },
            {
                "agreement_id": "AGR-002-2026B",
                "title": "Premium IT support",
                "support_plan": "Premium",
                "valid_from": date(2026, 10, 1),
                "valid_until": date(2027, 9, 30),
                "pdf_filename": "agr-002-2026b.pdf",
            },
        ],
        CUSTOMER_DETAILS_RESULT["laptops"],
        CUSTOMER_DETAILS_RESULT["tickets"],
    ]

    result = get_customer_details("cust-002", as_of=date(2026, 11, 20))

    assert result is not None
    assert [a["agreement_id"] for a in result["agreements"]] == [
        "AGR-002-2026B",
        "AGR-002-2026A",
    ]
    assert result["agreements"][0]["status"] == "Current"
    assert result["agreements"][1]["status"] == "Expired"
    assert cursor.execute.call_count == 4
    assert cursor.execute.call_args_list[0].args[1] == ("CUST-002",)
