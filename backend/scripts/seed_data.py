#!/usr/bin/env python3
"""Company Brain sample data verification and idempotent PostgreSQL importer.

Track A Owner: Emil (Task CB-04)

Usage:
    python3 backend/scripts/seed_data.py --check
    backend/.venv/bin/python backend/scripts/seed_data.py
    backend/.venv/bin/python backend/scripts/seed_data.py --apply-schema
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

# ==============================================================================
# SUOMENKIELINEN SELITYS — Mallidatan tarkistus ja lataus tietokantaan
# ==============================================================================
# Mitä tämä tiedosto tekee?
#   Lukee kaikki `data/`-kansion mallitiedostot (CSV, JSON, PDF, Markdown, txt)
#   ja vie ne PostgreSQL-tietokantaan puhtaassa muodossa.
#
# Miksi ratkaisu on tehty näin?
#   1) Ajon voi toistaa milloin vain ("idempotentti upsert"): jos rivi on jo
#      kannassa (`ON CONFLICT`), se vain päivitetään — duplikaatteja ei synny.
#   2) Koko ajo suoritetaan yhden tietokantatapahtuman (`transaction`) sisällä:
#      jos yksikin tiedosto kaatuu, kaikki muutokset perutaan eikä kanta jää rikki.
#   3) Ohjeet ja PDF-sopimukset pilkotaan valmiiksi pieniksi paloiksi (`document_chunks`),
#      jotta RAG/AI ja tekstihaku toimivat heti ilman erillistä käsittelyä.
# ==============================================================================

# Polkuvakioiden laskenta suhteessa tähän tiedostoon (`seed_data.py`),
# jotta polut toimivat oikein ajipa skriptin mistä tahansa kansiosta.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_SCHEMA_PATH = REPO_ROOT / "backend" / "sql" / "schema.sql"
DEFAULT_ENV_PATH = REPO_ROOT / "backend" / ".env"
DEFAULT_DATABASE_URL = "postgresql://companybrain:changeme@localhost:5432/companybrain"

# Lista kaikista 19 tiedostosta, joiden pitää löytyä `data/`-kansiosta.
# `--check`-komento tarkistaa tämän listan ennen kuin tietokantaan edes kosketaan.
EXPECTED_FILES = [
    "README.md",
    "data/customers.csv",
    "data/laptops.csv",
    "data/support-tickets.json",
    "data/agreement-index.csv",
    "agreements/agr-001-2026.pdf",
    "agreements/agr-002-2026a.pdf",
    "agreements/agr-002-2026b.pdf",
    "agreements/agr-003-2026.pdf",
    "guides/current/loan-device-policy-v2.md",
    "guides/current/after-hours-support.md",
    "guides/current/laptop-will-not-start.md",
    "guides/current/device-replacement.md",
    "guides/current/sign-in-and-mfa.md",
    "guides/current/ticket-handover.md",
    "guides/archive/loan-device-policy-v1.md",
    "guides/drafts/loan-device-policy-v3.md",
    "optional/loan-inventory.csv",
    "optional/shift-handover-2026-11-20.txt",
]

# Nämä ovat PDF-sopimuksissa esiintyvät vakio-otsikot. Niiden avulla pypdf:n
# tuottama raaka teksti osataan katkaista siisteihin osioihin AI-hakua varten.
AGREEMENT_KNOWN_HEADINGS = {
    "Staffed support hours",
    "Loan laptop coverage",
    "After-hours handling",
}

# Sopimus-PDF:ien alussa olevat tunnus- ja voimassaolorivit kerätään erilliseksi
# "Agreement details" -osioksi tunnistamalla rivin alku näistä sanoista.
AGREEMENT_METADATA_PREFIXES = (
    "Agreement ID",
    "Customer",
    "Support plan",
    "Valid from",
    "Valid until",
    "Time zone",
)


# Yksinkertainen tietopaketti yhdelle hakupalalle ennen kuin se viedään `document_chunks`-tauluun.
# `frozen=True` tarkoittaa, ettei olion arvoja voi vahingossa muuttaa luonnin jälkeen.
@dataclass(frozen=True)
class ChunkRecord:
    """Normalized passage stored in document_chunks for Full-Text Search and RAG."""

    source_type: str
    source_id: str
    version: str
    chunk_index: int
    document_title: str
    section_title: str
    status: str
    customer_id: str | None
    valid_from: date | None
    valid_until: date | None
    source_link: str
    content: str


def resolve_data_dir(cli_data_dir: str | None = None) -> Path:
    """Resolve sample data directory from CLI arg, SAMPLE_DATA_DIR, or repo default."""
    # Etsii mallidatakansion järjestyksessä:
    #   1) Komentorivillä annettu `--data-dir`
    #   2) Ympäristömuuttuja `SAMPLE_DATA_DIR` (esim. `../data` tulkitaan suhteessa backendiin)
    #   3) Oletus: repon juuren `data/`-kansio.
    if cli_data_dir:
        return Path(cli_data_dir).resolve()
    env_dir = os.getenv("SAMPLE_DATA_DIR")
    if env_dir:
        candidate = Path(env_dir)
        if not candidate.is_absolute():
            candidate = (REPO_ROOT / "backend" / candidate).resolve()
        return candidate
    return DEFAULT_DATA_DIR


def check_sample_data(data_dir: Path) -> bool:
    """Verify all expected sample data files exist before database seeding."""
    # Käy läpi EXPECTED_FILES-listan ja ilmoittaa selvästi mitkä tiedostot puuttuvat.
    # Näin syy löytyy heti jos polku on väärin tai joku tiedosto jäi kopioimatta.
    missing = [rel for rel in EXPECTED_FILES if not (data_dir / rel).is_file()]
    if missing:
        print(f"Missing {len(missing)} sample file(s) under {data_dir}:")
        for item in missing:
            print(f"  - {item}")
        return False
    print(f"Verified {len(EXPECTED_FILES)} sample data files under {data_dir}.")
    return True


def parse_optional_date(value: Any) -> date | None:
    """Parse an ISO YYYY-MM-DD string or datetime.date into a date object."""
    # Ohjeiden frontmatterissa voi olla valmiita `date`-olioita, tekstiä ("2026-11-16")
    # tai tyhjä arvo (esim. julkaisemattoman luonnoksen `effective_from` puuttuu -> None).
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def split_markdown_sections(body_markdown: str, fallback_title: str) -> list[tuple[str, str]]:
    """Split a Markdown document into (section_title, content) pairs by ## headings."""
    # Pilkkoo yhden Markdown-ohjeen palasiksi jokaisen `##`-alaotsikon kohdalta.
    # Miksi: kun AI hakee tietoa (RAG), sille ei tarvitse antaa koko pitkää ohjetta,
    # vaan täsmälleen oikea alaosio (esim. pelkkä "Pickup and return" -kappale).
    # `#`-pääotsikkorivi ohitetaan, koska ohjeen nimi tallennetaan erikseen document_titleen.
    sections: list[tuple[str, str]] = []
    current_heading: str | None = None
    buffer: list[str] = []

    # Apufunktio tallentaa tähän mennessä kerätyt tekstirivit valmiiksi osioksi, jos tekstiä on.
    def flush() -> None:
        text = "\n".join(buffer).strip()
        if text:
            sections.append((current_heading or fallback_title, text))

    for raw_line in body_markdown.splitlines():
        line = raw_line.rstrip()
        if re.match(r"^#\s+", line):
            continue
        heading_match = re.match(r"^##\s+(.+?)\s*$", line)
        if heading_match:
            flush()
            current_heading = heading_match.group(1).strip()
            buffer = []
            continue
        buffer.append(line)

    flush()
    return sections


def split_agreement_sections(extracted_text: str) -> list[tuple[str, str]]:
    """Split extracted agreement PDF text into clean RAG sections."""
    # PDF-tiedostoissa ei ole `##`-otsikoita kuten Markdownissa, joten tämä funktio
    # lukee PDF:n rivit ylhäältä alas ja tekee kolme asiaa:
    #   1) Poistaa toistuvan sivuotsikko-/alatunnistehälyn ("EMBER ISLAND IT SERVICES", "AGR-... / 1").
    #   2) Kerää alun metatiedot ("Valid from", "Support plan"...) omaksi "Agreement details" -paloikseen.
    #   3) Tunnistaa väliotsikot (esim. "Loan laptop coverage") ja yhdistää niiden alle kuuluvan tekstin.
    metadata_lines: list[str] = []
    sections: list[tuple[str, str]] = []
    current_heading: str | None = None
    buffer: list[str] = []

    def flush_section() -> None:
        if current_heading and buffer:
            joined = re.sub(r"\s+", " ", " ".join(buffer)).strip()
            if joined:
                sections.append((current_heading, joined))

    for raw_line in extracted_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line in ("Fictional training sample", "EMBER ISLAND IT SERVICES"):
            continue
        if re.match(r"^AGR-[\w-]+\s*/\s*\d+$", line):
            continue

        if current_heading is None and any(line.startswith(p) for p in AGREEMENT_METADATA_PREFIXES):
            normalized = re.sub(r"\s{2,}", ": ", line)
            metadata_lines.append(normalized)
            continue

        is_known_heading = line in AGREEMENT_KNOWN_HEADINGS
        is_generic_heading = (
            current_heading is not None
            and len(line) <= 45
            and not line.endswith((".", ":", ","))
            and line[0].isupper()
            and len(line.split()) <= 5
        )
        if is_known_heading or is_generic_heading:
            flush_section()
            current_heading = line
            buffer = []
            continue

        if current_heading is not None:
            buffer.append(line)

    flush_section()

    result: list[tuple[str, str]] = []
    if metadata_lines:
        result.append(("Agreement details", "\n".join(metadata_lines)))
    result.extend(sections)

    if not result and extracted_text.strip():
        result.append(("Agreement text", extracted_text.strip()))
    return result


def parse_shift_handover(path: Path) -> dict[str, Any]:
    """Parse a shift handover text file into structured columns."""
    # Lukee vuoronvaihtomuistion (esim. shift-handover-2026-11-20.txt) kolmiosaisen rakenteen:
    #   Rivi 1: päiväys, kellonaika ja aikavyöhyke (esim. "20 November 2026, 17:55 Europe/Helsinki")
    #   Rivi 2: tiketti-, asiakas- ja laitetunnus |-merkeillä eroteltuna (HD-230 | CUST-002 | LT-1042)
    #   Loput:  varsinainen päivystäjän muistiinpanoteksti.
    raw_text = path.read_text(encoding="utf-8").strip()
    lines = [line.strip() for line in raw_text.splitlines()]

    recorded_at: datetime | None = None
    ticket_id: str | None = None
    customer_id: str | None = None
    device_id: str | None = None
    body_start_idx = 0

    ts_pattern = re.compile(
        r"^(?:[A-Za-z]+\s+)?(\d{1,2}\s+[A-Za-z]+\s+\d{4},\s+\d{2}:\d{2})\s+([A-Za-z_]+/[A-Za-z_]+)$"
    )

    for idx, line in enumerate(lines):
        if not line:
            continue
        ts_match = ts_pattern.match(line)
        if ts_match and recorded_at is None:
            dt_naive = datetime.strptime(ts_match.group(1), "%d %B %Y, %H:%M")
            recorded_at = dt_naive.replace(tzinfo=ZoneInfo(ts_match.group(2)))
            body_start_idx = idx + 1
            continue
        if "|" in line and any(tok in line for tok in ("HD-", "CUST-", "LT-")):
            t_match = re.search(r"\b(HD-\d+)\b", line)
            c_match = re.search(r"\b(CUST-\d+)\b", line)
            d_match = re.search(r"\b(LT-\d+)\b", line)
            ticket_id = t_match.group(1) if t_match else None
            customer_id = c_match.group(1) if c_match else None
            device_id = d_match.group(1) if d_match else None
            body_start_idx = idx + 1
            break

    if recorded_at is None:
        raise ValueError(f"Could not parse handover timestamp in {path}")

    body_lines = [line for line in lines[body_start_idx:] if line]
    note_text = re.sub(r"\s+", " ", " ".join(body_lines)).strip() or raw_text

    return {
        "source_filename": path.name,
        "ticket_id": ticket_id,
        "customer_id": customer_id,
        "device_id": device_id,
        "recorded_at": recorded_at,
        "note_text": note_text,
    }


def upsert_document_chunks(
    cur: Any,
    source_type: str,
    source_id: str,
    version: str,
    chunks: list[ChunkRecord],
) -> int:
    """Upsert all chunks for a document revision and remove any stale tail chunks."""
    # "Upsert" = Insert + Update: jos hakupala (esim. GUIDE-101 v2.0 osa 0) on jo kannassa,
    # sen sisältö päivitetään. Jos sitä ei ole, se lisätään uutena.
    # Lopuksi DELETE poistaa ylimääräiset vanhat palat (`chunk_index >= len(chunks)`),
    # jos dokumentti on päivityksessä lyhentynyt aiempaa harvempaan osioon.
    for chunk in chunks:
        cur.execute(
            """
            INSERT INTO document_chunks (
                source_type, source_id, version, chunk_index,
                document_title, section_title, status, customer_id,
                valid_from, valid_until, source_link, content
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_type, source_id, version, chunk_index)
            DO UPDATE SET
                document_title = EXCLUDED.document_title,
                section_title  = EXCLUDED.section_title,
                status         = EXCLUDED.status,
                customer_id    = EXCLUDED.customer_id,
                valid_from     = EXCLUDED.valid_from,
                valid_until    = EXCLUDED.valid_until,
                source_link    = EXCLUDED.source_link,
                content        = EXCLUDED.content
            """,
            (
                chunk.source_type,
                chunk.source_id,
                chunk.version,
                chunk.chunk_index,
                chunk.document_title,
                chunk.section_title,
                chunk.status,
                chunk.customer_id,
                chunk.valid_from,
                chunk.valid_until,
                chunk.source_link,
                chunk.content,
            ),
        )

    cur.execute(
        """
        DELETE FROM document_chunks
        WHERE source_type = %s
          AND source_id = %s
          AND version = %s
          AND chunk_index >= %s
        """,
        (source_type, source_id, version, len(chunks)),
    )
    return len(chunks)


def seed_customers(cur: Any, data_dir: Path) -> int:
    """Parse data/customers.csv and upsert into customers table."""
    # Lukee `customers.csv`:n ja vie asiakkaat `customers`-tauluun.
    # `utf-8-sig` poistaa automaattisesti piilotetun BOM-merkin, jonka Excel joskus lisää CSV:n alkuun.
    # `.strip()` siivoaa ylimääräiset välilyönnit arvojen ympäriltä.
    csv_path = data_dir / "data" / "customers.csv"
    count = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            cur.execute(
                """
                INSERT INTO customers (customer_id, organisation_name, support_email, site)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (customer_id)
                DO UPDATE SET
                    organisation_name = EXCLUDED.organisation_name,
                    support_email     = EXCLUDED.support_email,
                    site              = EXCLUDED.site
                """,
                (
                    row["customer_id"].strip(),
                    row["organisation_name"].strip(),
                    row["support_email"].strip(),
                    row["site"].strip(),
                ),
            )
            count += 1
    return count


def seed_laptops(cur: Any, data_dir: Path) -> int:
    """Parse data/laptops.csv and upsert into laptops table."""
    # Lukee `laptops.csv`:n ja vie kaikki kannettavat `laptops`-tauluun.
    # Tämä täytyy ajaa vasta asiakkaiden jälkeen, koska jokainen kone viittaa customer_id:hen.
    csv_path = data_dir / "data" / "laptops.csv"
    count = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            cur.execute(
                """
                INSERT INTO laptops (
                    device_id, customer_id, manufacturer, model,
                    serial_number, operating_system, site, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (device_id)
                DO UPDATE SET
                    customer_id      = EXCLUDED.customer_id,
                    manufacturer     = EXCLUDED.manufacturer,
                    model            = EXCLUDED.model,
                    serial_number    = EXCLUDED.serial_number,
                    operating_system = EXCLUDED.operating_system,
                    site             = EXCLUDED.site,
                    status           = EXCLUDED.status
                """,
                (
                    row["device_id"].strip(),
                    row["customer_id"].strip(),
                    row["manufacturer"].strip(),
                    row["model"].strip(),
                    row["serial_number"].strip(),
                    row["operating_system"].strip(),
                    row["site"].strip(),
                    row["status"].strip(),
                ),
            )
            count += 1
    return count


def seed_tickets(cur: Any, data_dir: Path) -> int:
    """Parse data/support-tickets.json (preserving null device_id and resolution)."""
    # Lukee `support-tickets.json`-tiedoston.
    # Tärkeä yksityiskohta: kaikilla tiketeillä ei ole kannettavaa (esim. HD-210 on tilitiketti),
    # eikä avoimilla tiketeillä ole ratkaisutekstiä (`resolution`). Ne jätetään `None`:ksi
    # eli tietokannassa `NULL`:ksi — ei tyhjäksi tekstiksi `""`, joka rikkoisi vierasavaimen!
    json_path = data_dir / "data" / "support-tickets.json"
    tickets = json.loads(json_path.read_text(encoding="utf-8"))
    count = 0
    for item in tickets:
        device_id = item.get("device_id")
        resolution = item.get("resolution")
        cur.execute(
            """
            INSERT INTO support_tickets (
                ticket_id, customer_id, device_id, opened_at,
                title, description, status, resolution
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (ticket_id)
            DO UPDATE SET
                customer_id = EXCLUDED.customer_id,
                device_id   = EXCLUDED.device_id,
                opened_at   = EXCLUDED.opened_at,
                title       = EXCLUDED.title,
                description = EXCLUDED.description,
                status      = EXCLUDED.status,
                resolution  = EXCLUDED.resolution
            """,
            (
                item["ticket_id"].strip(),
                item["customer_id"].strip(),
                device_id.strip() if isinstance(device_id, str) else None,
                datetime.fromisoformat(item["opened_at"].strip()),
                item["title"].strip(),
                item["description"].strip(),
                item["status"].strip(),
                resolution.strip() if isinstance(resolution, str) else None,
            ),
        )
        count += 1
    return count


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract UTF-8 text from all pages of a PDF using pypdf."""
    # Avaa PDF-tiedoston `pypdf`-kirjastolla, lukee tekstin jokaiselta sivulta
    # ja yhdistää sivut yhdeksi siistiksi merkkijonoksi.
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n\n".join(text for text in pages if text)


def seed_agreements(cur: Any, data_dir: Path) -> tuple[int, int]:
    """Load agreement-index.csv, raw PDF BYTEA, pypdf text, and agreement chunks."""
    # Käy läpi `agreement-index.csv`:n ja tekee jokaisesta sopimuksesta kaksi asiaa:
    #   1) Tallentaa sekä alkuperäisen PDF-tiedoston tavut (`pdf_bytes`) että puretun tekstin
    #      `agreements`-tauluun, jotta Open PDF -nappi ja tekstihaku molemmat toimivat.
    #   2) Pilkkoo PDF:n tekstin RAG-osioiksi (`document_chunks`), jotta AI löytää sopimusehdot.
    csv_path = data_dir / "data" / "agreement-index.csv"
    agreement_count = 0
    chunk_count = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            agreement_id = row["agreement_id"].strip()
            customer_id = row["customer_id"].strip()
            title = row["title"].strip()
            support_plan = row["support_plan"].strip()
            valid_from = parse_optional_date(row["valid_from"])
            valid_until = parse_optional_date(row["valid_until"])
            rel_pdf_path = row["pdf_path"].strip()
            pdf_path = data_dir / rel_pdf_path

            if not pdf_path.is_file():
                raise FileNotFoundError(f"Agreement PDF not found: {pdf_path}")

            pdf_bytes = pdf_path.read_bytes()
            extracted_text = extract_pdf_text(pdf_path)

            cur.execute(
                """
                INSERT INTO agreements (
                    agreement_id, customer_id, title, support_plan,
                    valid_from, valid_until, pdf_filename, pdf_bytes, extracted_text
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (agreement_id)
                DO UPDATE SET
                    customer_id    = EXCLUDED.customer_id,
                    title          = EXCLUDED.title,
                    support_plan   = EXCLUDED.support_plan,
                    valid_from     = EXCLUDED.valid_from,
                    valid_until    = EXCLUDED.valid_until,
                    pdf_filename   = EXCLUDED.pdf_filename,
                    pdf_bytes      = EXCLUDED.pdf_bytes,
                    extracted_text = EXCLUDED.extracted_text
                """,
                (
                    agreement_id,
                    customer_id,
                    title,
                    support_plan,
                    valid_from,
                    valid_until,
                    pdf_path.name,
                    pdf_bytes,
                    extracted_text,
                ),
            )
            agreement_count += 1

            sections = split_agreement_sections(extracted_text)
            doc_title = f"{title} agreement" if not title.lower().endswith("agreement") else title
            chunks = [
                ChunkRecord(
                    source_type="agreement",
                    source_id=agreement_id,
                    version="1.0",
                    chunk_index=idx,
                    document_title=doc_title,
                    section_title=sec_title,
                    status="active",
                    customer_id=customer_id,
                    valid_from=valid_from,
                    valid_until=valid_until,
                    source_link=f"/customers/{customer_id}?agreement={agreement_id}",
                    content=sec_content,
                )
                for idx, (sec_title, sec_content) in enumerate(sections)
            ]
            chunk_count += upsert_document_chunks(cur, "agreement", agreement_id, "1.0", chunks)

    return agreement_count, chunk_count


def seed_guides(cur: Any, data_dir: Path) -> tuple[int, int]:
    """Parse YAML frontmatter & ## sections for current, archive, and draft guides."""
    import frontmatter

    guides_root = data_dir / "guides"
    # Etsii kaikki `.md`-ohjetiedostot kansioista `current/`, `archive/` ja `drafts/`.
    # `not p.name.startswith(".")` on tärkeä macOS-suoja: Mac luo joskus tiedostonsiirrossa
    # binäärisiä `._*.md`-metatiedostoja, joihin `frontmatter.load()` kaatuisi muuten!
    guide_paths = [p for p in sorted(guides_root.rglob("*.md")) if not p.name.startswith(".")]
    guide_count = 0
    chunk_count = 0

    for md_path in guide_paths:
        # Jokaisen .md-tiedoston alussa on "--- ... ---" YAML-lohko (id, title, version, status...).
        # `python-frontmatter` erottelee metatiedot (`post.metadata`) ja ohjeen tekstin (`post.content`).
        post = frontmatter.load(str(md_path))
        meta = post.metadata
        guide_id = str(meta["id"]).strip()
        title = str(meta["title"]).strip()
        version = str(meta["version"]).strip()
        status = str(meta["status"]).strip()
        effective_from = parse_optional_date(meta.get("effective_from"))
        effective_until = parse_optional_date(meta.get("effective_until"))
        updated_at = parse_optional_date(meta.get("updated"))
        filename_slug = md_path.name
        body_markdown = post.content.strip()

        cur.execute(
            """
            INSERT INTO guides (
                guide_id, title, version, status,
                effective_from, effective_until, updated_at,
                filename_slug, body_markdown
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (guide_id, version)
            DO UPDATE SET
                title           = EXCLUDED.title,
                status          = EXCLUDED.status,
                effective_from  = EXCLUDED.effective_from,
                effective_until = EXCLUDED.effective_until,
                updated_at      = EXCLUDED.updated_at,
                filename_slug   = EXCLUDED.filename_slug,
                body_markdown   = EXCLUDED.body_markdown
            """,
            (
                guide_id,
                title,
                version,
                status,
                effective_from,
                effective_until,
                updated_at,
                filename_slug,
                body_markdown,
            ),
        )
        guide_count += 1

        # Pilkotaan ohje myös `##`-alaotsikoittain `document_chunks`-tauluun, jotta AI
        # osaa viitata tarkkaan osioon ja versioon (linkki: `/guides/GUIDE-101?version=2.0`).
        sections = split_markdown_sections(body_markdown, fallback_title=title)
        chunks = [
            ChunkRecord(
                source_type="guide",
                source_id=guide_id,
                version=version,
                chunk_index=idx,
                document_title=title,
                section_title=sec_title,
                status=status,
                customer_id=None,
                valid_from=effective_from,
                valid_until=effective_until,
                source_link=f"/guides/{guide_id}?version={version}",
                content=sec_content,
            )
            for idx, (sec_title, sec_content) in enumerate(sections)
        ]
        chunk_count += upsert_document_chunks(cur, "guide", guide_id, version, chunks)

    return guide_count, chunk_count


def seed_optional(cur: Any, data_dir: Path) -> tuple[int, int, int]:
    """Load optional/loan-inventory.csv and optional/shift-handover-*.txt files."""
    # Lataa valinnaiset lisätiedot `data/optional/`-kansiosta:
    #   1) Lainakoneiden varastotilanteen (`loan-inventory.csv` -> `loan_inventory`)
    #   2) Vuoronvaihtomuistiot (`shift-handover-*.txt` -> `shift_handovers` + RAG-hakupalat).
    optional_dir = data_dir / "optional"
    inventory_count = 0
    handover_count = 0
    chunk_count = 0

    inventory_csv = optional_dir / "loan-inventory.csv"
    if inventory_csv.is_file():
        with inventory_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                cur.execute(
                    """
                    INSERT INTO loan_inventory (
                        loan_device_id, model, pickup_site, status, last_checked_at
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (loan_device_id)
                    DO UPDATE SET
                        model           = EXCLUDED.model,
                        pickup_site     = EXCLUDED.pickup_site,
                        status          = EXCLUDED.status,
                        last_checked_at = EXCLUDED.last_checked_at
                    """,
                    (
                        row["loan_device_id"].strip(),
                        row["model"].strip(),
                        row["pickup_site"].strip(),
                        row["status"].strip(),
                        datetime.fromisoformat(row["last_checked_at"].strip()),
                    ),
                )
                inventory_count += 1

    for txt_path in sorted(optional_dir.glob("shift-handover-*.txt")):
        handover = parse_shift_handover(txt_path)
        cur.execute(
            """
            INSERT INTO shift_handovers (
                source_filename, ticket_id, customer_id, device_id,
                recorded_at, note_text
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_filename)
            DO UPDATE SET
                ticket_id   = EXCLUDED.ticket_id,
                customer_id = EXCLUDED.customer_id,
                device_id   = EXCLUDED.device_id,
                recorded_at = EXCLUDED.recorded_at,
                note_text   = EXCLUDED.note_text
            """,
            (
                handover["source_filename"],
                handover["ticket_id"],
                handover["customer_id"],
                handover["device_id"],
                handover["recorded_at"],
                handover["note_text"],
            ),
        )
        handover_count += 1

        source_id = handover["ticket_id"] or txt_path.stem
        source_link = f"/tickets/{handover['ticket_id']}" if handover["ticket_id"] else f"/handovers/{txt_path.stem}"
        chunks = [
            ChunkRecord(
                source_type="handover",
                source_id=source_id,
                version="1.0",
                chunk_index=0,
                document_title=f"Shift handover ({txt_path.stem})",
                section_title=f"{source_id} handover note",
                status="active",
                customer_id=handover["customer_id"],
                valid_from=handover["recorded_at"].date(),
                valid_until=None,
                source_link=source_link,
                content=handover["note_text"],
            )
        ]
        chunk_count += upsert_document_chunks(cur, "handover", source_id, "1.0", chunks)

    return inventory_count, handover_count, chunk_count


def seed_all(database_url: str, data_dir: Path, apply_schema: bool = False) -> dict[str, int]:
    """Run the complete seeding pipeline inside a single PostgreSQL transaction."""
    import psycopg

    # Ajaa koko latauksen yhden SQL-transaktion (`with conn.transaction()`) sisällä.
    # Miksi järjestys on tarkka (customers -> laptops -> tickets/agreements -> guides -> optional)?
    #   Vierasaivainten takia asiakkaat täytyy olla kannassa ennen laitteita, ja laitteet
    #   ennen tikettejä. Jos mikään vaihe epäonnistuu, transaktio peruu kaiken siististi!
    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                if apply_schema:
                    cur.execute(DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))

                customers_n = seed_customers(cur, data_dir)
                laptops_n = seed_laptops(cur, data_dir)
                tickets_n = seed_tickets(cur, data_dir)
                agreements_n, agreement_chunks_n = seed_agreements(cur, data_dir)
                guides_n, guide_chunks_n = seed_guides(cur, data_dir)
                inventory_n, handovers_n, handover_chunks_n = seed_optional(cur, data_dir)

    return {
        "customers": customers_n,
        "laptops": laptops_n,
        "support_tickets": tickets_n,
        "agreements": agreements_n,
        "guides": guides_n,
        "loan_inventory": inventory_n,
        "shift_handovers": handovers_n,
        "document_chunks": agreement_chunks_n + guide_chunks_n + handover_chunks_n,
    }


def main() -> int:
    # Komentoriviparametrit tekevät skriptistä joustavan eri tilanteisiin:
    #   --check         = tarkistaa vain että 19 tiedostoa löytyy (ei tarvita tietokantaa)
    #   --apply-schema  = ajaa schema.sql:n ensin tyhjään kantaan (kätevä Proxmox-asennuksessa)
    #   --data-dir      = vaihtoehtoinen polku mallidataan
    #   --database-url  = suora PostgreSQL-yhteysosoite
    parser = argparse.ArgumentParser(description="Seed Company Brain PostgreSQL database.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify sample data files exist without connecting to PostgreSQL.",
    )
    parser.add_argument(
        "--apply-schema",
        action="store_true",
        help="Execute backend/sql/schema.sql before importing sample data.",
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Path to the sample dataset directory (defaults to SAMPLE_DATA_DIR or repo data/).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="PostgreSQL connection URI (defaults to DATABASE_URL from env/.env).",
    )
    args = parser.parse_args()

    # `--check`-tilassa emme koske `.env`-tiedostoon emmekä tuo `dotenv`/`psycopg`-kirjastoja,
    # jotta tiedostojen olemassaolon voi tarkistaa pelkällä Pythonilla ilman venv-asennustakin.
    if not args.check and DEFAULT_ENV_PATH.is_file():
        from dotenv import load_dotenv

        load_dotenv(DEFAULT_ENV_PATH)

    data_dir = resolve_data_dir(args.data_dir)
    if not check_sample_data(data_dir):
        return 1

    if args.check:
        return 0

    database_url = args.database_url or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
    counts = seed_all(database_url=database_url, data_dir=data_dir, apply_schema=args.apply_schema)

    print("Seeding completed successfully:")
    for table_name, count in counts.items():
        print(f"  - {table_name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
