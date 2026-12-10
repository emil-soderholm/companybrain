"""Tests for customer search endpoints."""

from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.customers import search_customers


client = TestClient(app)


@patch("app.routers.customers.search_customers")
def test_customer_search_returns_matching_customers(
    mock_search_customers,
) -> None:
    """Customer search should return matching customer records."""
    mock_search_customers.return_value = [
        {
            "customer_id": "CUST-002",
            "organisation_name": "West Quay Accounting",
            "support_email": "support@westquay.example",
            "site": "West Quay",
        }
    ]

    response = client.get("/api/customers?q=CUST-002")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "customer_id": "CUST-002",
                "organisation_name": "West Quay Accounting",
                "support_email": "support@westquay.example",
                "site": "West Quay",
            }
        ],
        "count": 1,
    }
    mock_search_customers.assert_called_once_with("CUST-002")


@patch("app.routers.customers.search_customers", return_value=[])
def test_customer_search_returns_empty_result(
    mock_search_customers,
) -> None:
    """No matches should return an empty successful response."""
    response = client.get("/api/customers?q=Unknown")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "count": 0,
    }
    mock_search_customers.assert_called_once_with("Unknown")


def test_customer_search_requires_query() -> None:
    """Missing search query should return validation error."""
    response = client.get("/api/customers")

    assert response.status_code == 422


def test_customer_search_rejects_blank_query() -> None:
    """Whitespace-only search query should return validation error."""
    response = client.get("/api/customers?q=%20%20%20")

    assert response.status_code == 422


@patch("app.routers.customers.search_customers")
def test_customer_search_returns_503_for_database_error(
    mock_search_customers,
) -> None:
    """Database failures should return a safe service error."""
    mock_search_customers.side_effect = psycopg.OperationalError(
        "Connection failed"
    )

    response = client.get("/api/customers?q=CUST-002")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Customer data is temporarily unavailable."
    }
    assert "Connection failed" not in response.text

@patch("app.services.customers.get_connection")
def test_customer_service_uses_parameterised_search(
    mock_get_connection,
) -> None:
    """Customer service should pass search terms as SQL parameters."""
    connection = MagicMock()
    cursor = MagicMock()

    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchall.return_value = [
        {
            "customer_id": "CUST-002",
            "organisation_name": "West Quay Accounting",
            "support_email": "support@westquay.example",
            "site": "West Quay",
        }
    ]

    result = search_customers("West Quay")

    assert result[0]["customer_id"] == "CUST-002"

    executed_sql, executed_parameters = cursor.execute.call_args.args

    assert "ILIKE %s" in executed_sql
    assert executed_parameters == (
        "%West Quay%",
        "%West Quay%",
    )