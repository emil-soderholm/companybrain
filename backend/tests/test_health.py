"""Health endpoint tests for Company Brain."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


@patch("app.main.check_database_connection", return_value=True)
def test_health_check_when_database_is_connected(
    mock_database_check,
) -> None:
    """Health endpoint should return 200 when PostgreSQL is available."""
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "companybrain-api",
        "database": "connected",
    }
    mock_database_check.assert_called_once_with()


@patch("app.main.check_database_connection", return_value=False)
def test_health_check_when_database_is_unavailable(
    mock_database_check,
) -> None:
    """Health endpoint should return 503 when PostgreSQL is unavailable."""
    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "service": "companybrain-api",
        "database": "unavailable",
    }
    mock_database_check.assert_called_once_with()