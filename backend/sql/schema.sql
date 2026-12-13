-- Company Brain — PostgreSQL 16 Database Schema
-- Track A Owner: Emil (Task CB-03)
--
-- Idempotent DDL for all core, versioning, RAG Full-Text Search, and optional tables.
-- Run with:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/sql/schema.sql
--
-- Suomenkielinen arkkitehtuurikuvaus:
-- Tämä idempotentti SQL-tiedosto (CREATE TABLE/INDEX IF NOT EXISTS) luo koko Company Brainin
-- relaatiotietokantamallin. Rakenne on suunniteltu niin, että kaikki taulut linkittyvät tiukasti
-- asiakkaaseen (customer_id), mutta tukevat samalla erikoistapauksia kuten laitteettomia
-- tikettejä, PDF-binäärien tallennusta ja versioitujen ohjeiden täystekstihakua (FTS).

-- ---------------------------------------------------------------------------
-- 1. Customers
-- ---------------------------------------------------------------------------
-- Asiakasorganisaatioiden päätaulu. CHECK (btrim(...) <> '') estää tyhjien välilyöntimerkkijonojen
-- tallentumisen tietokantaan vaikka syöte läpäisisi alustavan tarkistuksen.
CREATE TABLE IF NOT EXISTS customers (
    customer_id       TEXT PRIMARY KEY CHECK (btrim(customer_id) <> ''),
    organisation_name TEXT NOT NULL CHECK (btrim(organisation_name) <> ''),
    support_email     TEXT NOT NULL CHECK (btrim(support_email) <> ''),
    site              TEXT NOT NULL CHECK (btrim(site) <> ''),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indeksi LOWER(organisation_name) nopeuttaa kirjainkoosta riippumatonta asiakashakua.
CREATE INDEX IF NOT EXISTS idx_customers_org_name_lower
    ON customers (LOWER(organisation_name));

-- ---------------------------------------------------------------------------
-- 2. Laptops
-- ---------------------------------------------------------------------------
-- Jokainen kannettava kuuluu tarkalleen yhdelle asiakkaalle (NOT NULL + FOREIGN KEY).
-- ON DELETE RESTRICT estää asiakkaan vahingossa poistamisen jos hänellä on vielä laitteita.
CREATE TABLE IF NOT EXISTS laptops (
    device_id        TEXT PRIMARY KEY CHECK (btrim(device_id) <> ''),
    customer_id      TEXT NOT NULL REFERENCES customers(customer_id)
                         ON UPDATE CASCADE ON DELETE RESTRICT,
    manufacturer     TEXT NOT NULL,
    model            TEXT NOT NULL,
    serial_number    TEXT NOT NULL UNIQUE,
    operating_system TEXT NOT NULL,
    site             TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('active', 'in_repair', 'retired')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_laptops_customer_id
    ON laptops (customer_id);

CREATE INDEX IF NOT EXISTS idx_laptops_status
    ON laptops (status);

-- ---------------------------------------------------------------------------
-- 3. Support Tickets
-- ---------------------------------------------------------------------------
-- Note: device_id is nullable for account/MFA tickets without a hardware device
-- (e.g. HD-210 and HD-221).
-- Vierasavain device_id sallii NULL-arvon (ja ON DELETE SET NULL), koska tili- ja
-- MFA-tiketit (kuten HD-210) liittyvät asiakkaaseen ilman yksittäistä kannettavaa.
CREATE TABLE IF NOT EXISTS support_tickets (
    ticket_id   TEXT PRIMARY KEY CHECK (btrim(ticket_id) <> ''),
    customer_id TEXT NOT NULL REFERENCES customers(customer_id)
                    ON UPDATE CASCADE ON DELETE RESTRICT,
    device_id   TEXT REFERENCES laptops(device_id)
                    ON UPDATE CASCADE ON DELETE SET NULL,
    opened_at   TIMESTAMPTZ NOT NULL,
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    resolution  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_support_tickets_customer_opened
    ON support_tickets (customer_id, opened_at DESC);

-- Osittainen indeksi (WHERE device_id IS NOT NULL) säästää levytilaa ja nopeuttaa laitekohtaista hakua.
CREATE INDEX IF NOT EXISTS idx_support_tickets_device_opened
    ON support_tickets (device_id, opened_at DESC)
    WHERE device_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_support_tickets_status
    ON support_tickets (status);

-- ---------------------------------------------------------------------------
-- 4. Support Agreements (PDF Metadata + Raw Binary + Extracted Text)
-- ---------------------------------------------------------------------------
-- Agreement end dates (valid_until) are inclusive.
-- Alkuperäinen PDF-tiedosto tallennetaan BYTEA-sarakkeeseen suoraan PostgreSQL:ään eikä
-- tiedostojärjestelmään, jotta LXC 2 (API) pysyy täysin tilattomana eikä vaadi jaettua levyä.
-- extracted_text säilyttää pypdf:llä irrotetun tekstin tarkistuksia ja RAG-indeksointia varten.
CREATE TABLE IF NOT EXISTS agreements (
    agreement_id   TEXT PRIMARY KEY CHECK (btrim(agreement_id) <> ''),
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id)
                       ON UPDATE CASCADE ON DELETE RESTRICT,
    title          TEXT NOT NULL,
    support_plan   TEXT NOT NULL CHECK (support_plan IN ('Standard', 'Business', 'Premium')),
    valid_from     DATE NOT NULL,
    valid_until    DATE NOT NULL,
    pdf_filename   TEXT NOT NULL,
    pdf_bytes      BYTEA NOT NULL,
    extracted_text TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_agreements_validity_range CHECK (valid_until >= valid_from)
);

CREATE INDEX IF NOT EXISTS idx_agreements_customer_validity
    ON agreements (customer_id, valid_from DESC, valid_until DESC);

-- ---------------------------------------------------------------------------
-- 5. Support Guides (Versioned Markdown + Full-Text Search)
-- ---------------------------------------------------------------------------
-- Stores multiple revisions per guide_id (e.g. GUIDE-101 v1.0 archived,
-- v2.0 published, v3.0 draft) while enforcing at most one published revision.
-- GENERATED ALWAYS AS ... STORED laskee hakutermin painotetun tsvectorin automaattisesti
-- (otsikko painolla 'A' ja runkoteksti painolla 'B'), joten FTS-hakulogiikka on nopeaa
-- eikä vaadi erillisiä triggereitä tai manuaalista indeksin ylläpitoa sovelluskoodissa.
CREATE TABLE IF NOT EXISTS guides (
    id              SERIAL PRIMARY KEY,
    guide_id        TEXT NOT NULL CHECK (btrim(guide_id) <> ''),
    title           TEXT NOT NULL,
    version         TEXT NOT NULL CHECK (btrim(version) <> ''),
    status          TEXT NOT NULL CHECK (status IN ('published', 'archived', 'draft')),
    effective_from  DATE,
    effective_until DATE,
    updated_at      DATE,
    filename_slug   TEXT NOT NULL UNIQUE,
    body_markdown   TEXT NOT NULL,
    search_vector   TSVECTOR GENERATED ALWAYS AS (
                        setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
                        setweight(to_tsvector('english', coalesce(body_markdown, '')), 'B')
                    ) STORED,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_guides_guide_id_version UNIQUE (guide_id, version),
    CONSTRAINT chk_guides_effective_range CHECK (
        effective_until IS NULL OR effective_from IS NULL OR effective_until >= effective_from
    )
);

-- Osittainen uniikki-indeksi takaa tietokantatasolla, ettei samasta ohjeesta voi vahingossa
-- olla yhtä aikaa julkaistuna (published) useampaa versiota (esim. v2.0 ja v3.0).
CREATE UNIQUE INDEX IF NOT EXISTS idx_guides_one_published_per_guide
    ON guides (guide_id)
    WHERE status = 'published';

CREATE INDEX IF NOT EXISTS idx_guides_status
    ON guides (status);

-- GIN-indeksi on PostgreSQL:n standardiratkaisu tsvector-täystekstihaun nopeuttamiseen.
CREATE INDEX IF NOT EXISTS idx_guides_search_vector
    ON guides USING GIN (search_vector);

-- ---------------------------------------------------------------------------
-- 6. Document Chunks (RAG Retrieval & Full-Text Search Index)
-- ---------------------------------------------------------------------------
-- Stores heading-split guide sections, agreement sections, and handover notes
-- with source metadata and citation links.
-- Yhdistetty RAG-hakutaulu: ohjeet, sopimukset ja vuoronvaihtomuistiot pilkotaan
-- otsikkotason palasiksi, jotta kielimallille voidaan syöttää vain tarkimmat osuudet
-- valmiiden lähdelinkkien (source_link) kera ilman raskasta vektoritietokantaa.
CREATE TABLE IF NOT EXISTS document_chunks (
    id             SERIAL PRIMARY KEY,
    source_type    TEXT NOT NULL CHECK (source_type IN ('guide', 'agreement', 'handover')),
    source_id      TEXT NOT NULL CHECK (btrim(source_id) <> ''),
    version        TEXT NOT NULL DEFAULT '1.0',
    chunk_index    INTEGER NOT NULL CHECK (chunk_index >= 0),
    document_title TEXT NOT NULL,
    section_title  TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('published', 'archived', 'draft', 'active')),
    customer_id    TEXT REFERENCES customers(customer_id)
                       ON UPDATE CASCADE ON DELETE CASCADE,
    valid_from     DATE,
    valid_until    DATE,
    source_link    TEXT NOT NULL,
    content        TEXT NOT NULL,
    search_vector  TSVECTOR GENERATED ALWAYS AS (
                       setweight(
                           to_tsvector('english', coalesce(document_title, '') || ' ' || coalesce(section_title, '')),
                           'A'
                       ) ||
                       setweight(to_tsvector('english', coalesce(content, '')), 'B')
                   ) STORED,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_document_chunks_identity UNIQUE (source_type, source_id, version, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_document_chunks_search_vector
    ON document_chunks USING GIN (search_vector);

CREATE INDEX IF NOT EXISTS idx_document_chunks_filter
    ON document_chunks (source_type, status, customer_id);

-- ---------------------------------------------------------------------------
-- 7. Loan Inventory Snapshot (Optional Sample Data)
-- ---------------------------------------------------------------------------
-- Records point-in-time loan unit stock observations; technicians must still
-- confirm real-time availability before promising pickup.
-- Pisteajallinen inventaariotilannekuva: erillinen taulu helpottaa varastosaldon ja
-- tarkastusleiman (last_checked_at) erottamista reaaliaikaisesta lupauksesta.
CREATE TABLE IF NOT EXISTS loan_inventory (
    loan_device_id  TEXT PRIMARY KEY CHECK (btrim(loan_device_id) <> ''),
    model           TEXT NOT NULL,
    pickup_site     TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('available', 'reserved', 'in_use', 'in_repair', 'retired')),
    last_checked_at TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_loan_inventory_status
    ON loan_inventory (status);

-- ---------------------------------------------------------------------------
-- 8. Shift Handovers (Optional Sample Data)
-- ---------------------------------------------------------------------------
-- Vuoronvaihtomuistiot liitetään valinnaisesti tikettiin, asiakkaaseen ja laitteeseen
-- ON DELETE SET NULL -ehdolla, jotta lokimerkintä säilyy historiana vaikka kohde poistettaisiin.
CREATE TABLE IF NOT EXISTS shift_handovers (
    id              SERIAL PRIMARY KEY,
    source_filename TEXT NOT NULL UNIQUE,
    ticket_id       TEXT REFERENCES support_tickets(ticket_id)
                        ON UPDATE CASCADE ON DELETE SET NULL,
    customer_id     TEXT REFERENCES customers(customer_id)
                        ON UPDATE CASCADE ON DELETE SET NULL,
    device_id       TEXT REFERENCES laptops(device_id)
                        ON UPDATE CASCADE ON DELETE SET NULL,
    recorded_at     TIMESTAMPTZ NOT NULL,
    note_text       TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_shift_handovers_ticket_id
    ON shift_handovers (ticket_id);
