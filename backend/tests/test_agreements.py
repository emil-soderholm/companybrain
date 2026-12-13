"""Tests for support agreement details, PDF streaming, and validity rules."""

from datetime import date
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from app.main import app
from app.services.agreements import compute_agreement_status

# Tukisopimusten (/api/agreements) ja PDF-striimauksen yksikkötestit.
client = TestClient(app)


# Rajapäivätesti (demoskenaario 2): todentaa että valid_until on inklusiivinen (vielä 30.9. Current,
# ja vasta 1.10. Expired) sekä sitä edeltävän päivän Upcoming-tilan.
def test_compute_agreement_status_uses_inclusive_end_date() -> None:
    start = date(2026, 1, 1)
    end = date(2026, 9, 30)

    assert compute_agreement_status(start, end, date(2025, 12, 31)) == "Upcoming"
    assert compute_agreement_status(start, end, date(2026, 1, 1)) == "Current"
    assert compute_agreement_status(start, end, date(2026, 9, 30)) == "Current"
    assert compute_agreement_status(start, end, date(2026, 10, 1)) == "Expired"


@patch("app.routers.agreements.get_agreement_details")
def test_get_agreement_returns_metadata(mock_get_agreement_details) -> None:
    mock_get_agreement_details.return_value = {
        "agreement_id": "AGR-002-2026B",
        "customer_id": "CUST-002",
        "organisation_name": "West Quay Accounting",
        "title": "Premium IT support",
        "support_plan": "Premium",
        "valid_from": date(2026, 10, 1),
        "valid_until": date(2027, 9, 30),
        "status": "Current",
        "pdf_filename": "agr-002-2026b.pdf",
        "pdf_url": "/api/agreements/AGR-002-2026B/pdf",
    }

    response = client.get("/api/agreements/AGR-002-2026B?as_of=2026-11-20")

    assert response.status_code == 200
    assert response.json()["support_plan"] == "Premium"
    assert response.json()["pdf_url"] == "/api/agreements/AGR-002-2026B/pdf"


# Varmistaa että PDF palautetaan selaimessa suoraan avautuvana (Content-Disposition: inline)
# ja aidolla application/pdf-otsikolla %PDF-tavujen alkaessa oikein.
@patch("app.routers.agreements.get_agreement_pdf")
def test_download_agreement_pdf_streams_inline_pdf(mock_get_agreement_pdf) -> None:
    mock_get_agreement_pdf.return_value = {
        "agreement_id": "AGR-002-2026B",
        "pdf_filename": "agr-002-2026b.pdf",
        "pdf_bytes": b"%PDF-1.4\n%sample\n",
    }

    response = client.get("/api/agreements/AGR-002-2026B/pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="agr-002-2026b.pdf"'
    assert response.content.startswith(b"%PDF-1.4")
    mock_get_agreement_pdf.assert_called_once_with("AGR-002-2026B")


@patch("app.routers.agreements.get_agreement_pdf", return_value=None)
def test_download_agreement_pdf_returns_404_when_missing(mock_get_agreement_pdf) -> None:
    response = client.get("/api/agreements/AGR-999/pdf")

    assert response.status_code == 404
    assert response.json() == {"detail": "Agreement not found."}


# Tietoturva: tietokantavirheen aikakatkaisu ("Timeout") ei vuoda HTTP 503 -vastaukseen.
@patch("app.routers.agreements.get_agreement_pdf")
def test_download_agreement_pdf_returns_503_on_database_error(mock_get_agreement_pdf) -> None:
    mock_get_agreement_pdf.side_effect = psycopg.OperationalError("Timeout")

    response = client.get("/api/agreements/AGR-002-2026B/pdf")

    assert response.status_code == 503
    assert response.json() == {"detail": "Agreement data is temporarily unavailable."}
    assert "Timeout" not in response.text
