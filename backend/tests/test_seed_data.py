"""Unit tests for sample data parsing and chunking in backend/scripts/seed_data.py."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import frontmatter

# Lisätään backend/scripts hakupolkuun, jotta pytest löytää seed_data-moduulin suoraan ilman pakettiasennusta.
SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import seed_data  # noqa: E402


# Varmistaa että kaikki 19 kurssin mallidatatiedostoa ovat tallessa repo:n data/-hakemistossa.
def test_check_sample_data_succeeds() -> None:
    assert seed_data.check_sample_data(seed_data.DEFAULT_DATA_DIR) is True


# Varmistaa ohjeiden ##-pilkkomisen (v2.0) sekä luonnosversion (v3.0) YAML-frontmatterin jäsentämisen.
def test_split_markdown_sections_and_draft_frontmatter() -> None:
    v2_path = seed_data.DEFAULT_DATA_DIR / "guides" / "current" / "loan-device-policy-v2.md"
    v2_post = frontmatter.load(str(v2_path))
    v2_sections = seed_data.split_markdown_sections(v2_post.content.strip(), v2_post["title"])
    assert [title for title, _ in v2_sections] == [
        "Eligibility and stock",
        "Pickup and return",
        "After hours",
    ]
    assert "Office B" in v2_sections[1][1]

    v3_path = seed_data.DEFAULT_DATA_DIR / "guides" / "drafts" / "loan-device-policy-v3.md"
    v3_post = frontmatter.load(str(v3_path))
    assert v3_post["status"] == "draft"
    assert seed_data.parse_optional_date(v3_post.get("effective_from")) is None
    assert seed_data.parse_optional_date(v3_post.get("updated")) == date(2026, 11, 19)


# Testaa oikealla Premium-sopimuksen PDF:llä (agr-002-2026b.pdf), että pypdf irrottaa tekstin
# ja osioiden tunnistin pilkkoo sopimuksen tarkasti RAG:n tarvitsemiin neljään osioon.
def test_extract_and_split_premium_agreement_pdf() -> None:
    pdf_path = seed_data.DEFAULT_DATA_DIR / "agreements" / "agr-002-2026b.pdf"
    text = seed_data.extract_pdf_text(pdf_path)
    sections = seed_data.split_agreement_sections(text)
    titles = [title for title, _ in sections]
    assert titles == [
        "Agreement details",
        "Staffed support hours",
        "Loan laptop coverage",
        "After-hours handling",
    ]
    by_title = dict(sections)
    assert "AGR-002-2026B" in by_title["Agreement details"]
    assert "One loan laptop is included" in by_title["Loan laptop coverage"]
    assert "duty technician handles urgent laptop failures" in by_title["After-hours handling"]


# Testaa oikealla vuoronvaihtotiedostolla, että aikavyöhykkeellinen aika (Europe/Helsinki 17:55)
# sekä tiketti-, asiakas- ja laitetunnisteet jäsentyvät täysin oikein.
def test_parse_shift_handover() -> None:
    txt_path = seed_data.DEFAULT_DATA_DIR / "optional" / "shift-handover-2026-11-20.txt"
    parsed = seed_data.parse_shift_handover(txt_path)
    assert parsed["source_filename"] == "shift-handover-2026-11-20.txt"
    assert parsed["ticket_id"] == "HD-230"
    assert parsed["customer_id"] == "CUST-002"
    assert parsed["device_id"] == "LT-1042"
    assert parsed["recorded_at"].isoformat() == "2026-11-20T17:55:00+02:00"
    assert "No pickup time has been promised." in parsed["note_text"]
