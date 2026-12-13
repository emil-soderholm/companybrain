"""Tests for the loan laptop inventory snapshot endpoint."""

from datetime import datetime, timezone
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@patch("app.routers.loan_inventory.list_loan_inventory")
def test_loan_inventory_returns_items_and_snapshot_warning(
    mock_list_loan_inventory,
) -> None:
    checked_at = datetime(2026, 11, 20, 13, 45, tzinfo=timezone.utc)
    mock_list_loan_inventory.return_value = [
        {
            "loan_device_id": "LOAN-301",
            "model": "Dell Latitude 5440",
            "pickup_site": "Office B",
            "status": "available",
            "last_checked_at": checked_at,
        }
    ]

    response = client.get("/api/loan-inventory")

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["items"][0]["loan_device_id"] == "LOAN-301"
    assert payload["last_checked_at"] == "2026-11-20T13:45:00Z"
    assert "snapshot" in payload["snapshot_warning"].lower()


@patch("app.routers.loan_inventory.list_loan_inventory", return_value=[])
def test_loan_inventory_handles_empty_table(mock_list_loan_inventory) -> None:
    response = client.get("/api/loan-inventory")

    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["last_checked_at"] is None


@patch("app.routers.loan_inventory.list_loan_inventory")
def test_loan_inventory_returns_503_on_database_error(mock_list_loan_inventory) -> None:
    mock_list_loan_inventory.side_effect = psycopg.OperationalError("DB error")

    response = client.get("/api/loan-inventory")

    assert response.status_code == 503
    assert response.json() == {"detail": "Loan inventory data is temporarily unavailable."}
    assert "DB error" not in response.text
