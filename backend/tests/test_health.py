"""Health endpoint tests for Company Brain."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


# TestClient simuloi HTTP-kutsuja FastAPI-sovellukselle suoraan muistissa ilman verkkoporttia.
client = TestClient(app)


# Skenaario: PostgreSQL vastaa -> /api/health palauttaa 200 OK (sekä Nginx että systemd luottavat tähän).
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


# Skenaario: LXC 3 -tietokantayhteys on poikki -> palautetaan 503 Service Unavailable,
# jotta välityspalvelin ja monitorointi tunnistavat häiriön heti.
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