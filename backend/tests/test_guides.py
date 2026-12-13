"""Tests for support guide search (FTS) and detail endpoints."""

from datetime import date
from unittest.mock import MagicMock, patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.guides import get_guide_details, search_guides

# Tukiohjeiden PostgreSQL FTS -haun ja versiohistorian testit (erityisesti demoskenaario 3:
# v1.0 archived Office A vs. v2.0 published Office B vs. v3.0 draft Office C).
client = TestClient(app)


# Varmistaa että normaali /api/guides?q=loan -haku suodattaa tulokset oletuksena published-tilaan,
# jolloin luonnos (v3.0) ja vanhentunut versio (v1.0) eivät eksy etusivun hakutuloksiin.
@patch("app.routers.guides.search_guides")
def test_guides_search_defaults_to_published_status(mock_search_guides) -> None:
    mock_search_guides.return_value = [
        {
            "guide_id": "GUIDE-101",
            "title": "Loan device policy",
            "version": "2.0",
            "status": "published",
            "effective_from": date(2026, 11, 16),
            "effective_until": None,
            "updated_at": None,
            "filename_slug": "loan-device-policy-v2.md",
            "snippet": "The current pickup point is Office B.",
            "rank": 0.99,
        }
    ]

    response = client.get("/api/guides?q=loan")

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["items"][0]["version"] == "2.0"
    mock_search_guides.assert_called_once_with(query="loan", guide_status="published")


# Torjuu sekä tyhjän välilyöntihaun että tuntemattoman status-arvon 422-validointivirheellä.
def test_guides_search_rejects_blank_query() -> None:
    response = client.get("/api/guides?q=%20%20%20")

    assert response.status_code == 422
    assert response.json() == {"detail": "Search query must not be empty."}


def test_guides_search_rejects_invalid_status() -> None:
    response = client.get("/api/guides?status=invalid")

    assert response.status_code == 422


# Demoskenaario 3: kun tarkastellaan historiallista päivää (?as_of=2026-11-12), palautetaan v1.0
# ja mukana kulkee täysi versions-historia myöhempiä vertailuja varten.
@patch("app.routers.guides.get_guide_details")
def test_get_guide_passes_version_and_as_of_parameters(mock_get_guide_details) -> None:
    mock_get_guide_details.return_value = {
        "guide_id": "GUIDE-101",
        "title": "Loan device policy",
        "version": "1.0",
        "status": "archived",
        "effective_from": date(2026, 1, 1),
        "effective_until": date(2026, 11, 15),
        "updated_at": None,
        "filename_slug": "loan-device-policy-v1.md",
        "body_markdown": "# Loan device policy\n\nPickup was **Office A**.",
        "versions": [
            {
                "guide_id": "GUIDE-101",
                "version": "2.0",
                "status": "published",
                "effective_from": date(2026, 11, 16),
                "effective_until": None,
                "updated_at": None,
                "filename_slug": "loan-device-policy-v2.md",
            },
            {
                "guide_id": "GUIDE-101",
                "version": "1.0",
                "status": "archived",
                "effective_from": date(2026, 1, 1),
                "effective_until": date(2026, 11, 15),
                "updated_at": None,
                "filename_slug": "loan-device-policy-v1.md",
            },
        ],
    }

    response = client.get("/api/guides/GUIDE-101?as_of=2026-11-12")

    assert response.status_code == 200
    assert response.json()["version"] == "1.0"
    assert len(response.json()["versions"]) == 2
    mock_get_guide_details.assert_called_once_with(
        "GUIDE-101",
        version=None,
        as_of=date(2026, 11, 12),
    )


@patch("app.routers.guides.get_guide_details", return_value=None)
def test_get_guide_returns_404_when_missing(mock_get_guide_details) -> None:
    response = client.get("/api/guides/GUIDE-999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Support guide not found."}


@patch("app.routers.guides.search_guides")
def test_guides_search_returns_503_on_database_error(mock_search_guides) -> None:
    mock_search_guides.side_effect = psycopg.OperationalError("Connection lost")

    response = client.get("/api/guides?q=loan")

    assert response.status_code == 503
    assert response.json() == {"detail": "Support guide data is temporarily unavailable."}
    assert "Connection lost" not in response.text


# Varmistaa että palvelu rakentaa aidon PostgreSQL websearch_to_tsquery -kyselyn ja AND status = %s -ehdon.
@patch("app.services.guides.get_connection")
def test_search_guides_service_uses_websearch_to_tsquery(mock_get_connection) -> None:
    connection = MagicMock()
    cursor = MagicMock()
    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchall.return_value = []

    search_guides(query="loan laptop", guide_status="published")

    sql, params = cursor.execute.call_args.args
    assert "websearch_to_tsquery('english', %s)" in sql
    assert "AND status = %s" in sql
    assert params == ("loan laptop", "loan laptop", "loan laptop", "%loan laptop%", "%loan laptop%", "published")


# Varmistaa että .md-tiedostonimellä (sisäiset Markdown-linkit) haettaessa osuu heti ensimmäinen
# filename_slug-kysely oikeaan ohjeeseen (GUIDE-103).
@patch("app.services.guides.get_connection")
def test_get_guide_details_service_resolves_slug_first(mock_get_connection) -> None:
    connection = MagicMock()
    cursor = MagicMock()
    mock_get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    guide_row = {
        "guide_id": "GUIDE-103",
        "title": "After-hours support",
        "version": "1.0",
        "status": "published",
        "effective_from": date(2026, 10, 1),
        "effective_until": None,
        "updated_at": None,
        "filename_slug": "after-hours-support.md",
        "body_markdown": "# After-hours support",
    }
    cursor.fetchone.return_value = guide_row
    cursor.fetchall.return_value = [
        {k: v for k, v in guide_row.items() if k != "body_markdown"}
    ]

    result = get_guide_details("after-hours-support.md")

    assert result is not None
    assert result["guide_id"] == "GUIDE-103"
    assert cursor.execute.call_args_list[0].args[1] == (
        "after-hours-support.md",
        "after-hours-support.md",
    )
