-- Company Brain — PostgreSQL 16 Database Schema
-- Track A Owner: Emil (Task CB-03)
--
-- Idempotent DDL for all core, versioning, RAG Full-Text Search, and optional tables.
-- Run with:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/sql/schema.sql
--
-- =============================================================================
-- SUOMENKIELINEN SELITYS — Tietokannan rakenne (LXC 3 / PostgreSQL)
-- =============================================================================
-- Mitä tämä tiedosto tekee?
--   Luo kaikki 8 Company Brain -tietokantataulua, niiden väliset viiteavaimet
--   (suhteet) ja hakuja nopeuttavat indeksit.
--   `IF NOT EXISTS` tarkoittaa, että tiedoston voi ajaa huoletta uudelleen vaikka
--   taulut olisivat jo olemassa ("idempotentti").
--
-- Miten tiedot kytkeytyvät toisiinsa?
--   Kaikki päätaulut kytkeytyvät `customers`-tauluun (`customer_id`):
--     customers (asiakas)
--       ├── laptops (asiakkaan kannettavat)
--       ├── agreements (asiakkaan tukisopimukset + PDF-tiedostot)
--       ├── support_tickets (tukipyynnöt — voi liittyä kannettavaan TAI olla ilman laitetta)
--       └── shift_handovers (vuoronvaihtomuistiot)
--   Lisäksi tukiohjeet (`guides`) ja hakupalat (`document_chunks`) + lainakoneet
--   (`loan_inventory`) tukevat tekstihakua ja AI/RAG-avustajaa.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. Customers (Asiakkaat)
-- ---------------------------------------------------------------------------
-- Tallentaa jokaisen asiakasyrityksen perustiedot.
--   - PRIMARY KEY = yksilöllinen tunnus (esim. CUST-002), kahta samaa ei sallita.
--   - CHECK (btrim(...) <> '') = estää tyhjien tai pelkkiä välilyöntejä sisältävien
--     tekstien tallentamisen kantaan.
--   - TIMESTAMPTZ = aikavyöhykkeellinen aikaleima, milloin rivi luotiin.
CREATE TABLE IF NOT EXISTS customers (
    customer_id       TEXT PRIMARY KEY CHECK (btrim(customer_id) <> ''),
    organisation_name TEXT NOT NULL CHECK (btrim(organisation_name) <> ''),
    support_email     TEXT NOT NULL CHECK (btrim(support_email) <> ''),
    site              TEXT NOT NULL CHECK (btrim(site) <> ''),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Hakemistoindeksi pienillä kirjaimilla kirjoitetulle organisaation nimelle (`LOWER`).
-- Miksi: asiakashaku löytää "West Quay Accounting" nopeasti vaikka haetaan "west quay".
CREATE INDEX IF NOT EXISTS idx_customers_org_name_lower
    ON customers (LOWER(organisation_name));

-- ---------------------------------------------------------------------------
-- 2. Laptops (Kannettavat tietokoneet)
-- ---------------------------------------------------------------------------
-- Jokainen kannettava (esim. LT-1042) kuuluu tarkalleen yhdelle asiakkaalle.
--   - REFERENCES customers(...) = vierasavain, eli olematonta asiakasta ei voi liittää.
--   - ON UPDATE CASCADE = jos asiakkaan ID joskus muuttuu, laitteen viite päivittyy mukana.
--   - ON DELETE RESTRICT = estää asiakkaan poiston vahingossa, jos hänellä on vielä laitteita.
--   - UNIQUE (serial_number) = kahta konetta samalla sarjanumerolla ei voi olla.
--   - CHECK (status IN ...) = tila voi olla vain yksi kolmesta sovitusta arvosta.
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

-- Indeksit nopeuttavat laitteiden hakua asiakkaan tai laitteen tilan perusteella.
CREATE INDEX IF NOT EXISTS idx_laptops_customer_id
    ON laptops (customer_id);

CREATE INDEX IF NOT EXISTS idx_laptops_status
    ON laptops (status);

-- ---------------------------------------------------------------------------
-- 3. Support Tickets (Tukipyynnöt)
-- ---------------------------------------------------------------------------
-- Note: device_id is nullable for account/MFA tickets without a hardware device
-- (e.g. HD-210 and HD-221).
-- TÄRKEÄ SUUNNITTELUPÄÄTÖS:
--   `device_id` ei ole pakollinen (ei `NOT NULL`), koska osa tiketeistä koskee
--   esimerkiksi unohtunutta salasanaa tai MFA-kirjautumista (HD-210, HD-221),
--   eikä niillä ole yhtä tiettyä kannettavaa.
--   `ON DELETE SET NULL` = jos vanha kannettava joskus poistetaan, tikettihistoria
--   säilyy silti asiakkaalla (device_id vain muuttuu NULL-arvoksi).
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

-- Nopeuttaa asiakkaan tikettien näyttämisen uusimmasta vanhimpaan (`opened_at DESC`).
CREATE INDEX IF NOT EXISTS idx_support_tickets_customer_opened
    ON support_tickets (customer_id, opened_at DESC);

-- Osittainen indeksi (`WHERE device_id IS NOT NULL`): indeksoi vain ne tiketit,
-- joissa on laite — näin tyhjiä device_id-arvoja ei turhaan indeksoida ja tilaa säästyy.
CREATE INDEX IF NOT EXISTS idx_support_tickets_device_opened
    ON support_tickets (device_id, opened_at DESC)
    WHERE device_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_support_tickets_status
    ON support_tickets (status);

-- ---------------------------------------------------------------------------
-- 4. Support Agreements (Tukisopimukset + PDF-tiedostot)
-- ---------------------------------------------------------------------------
-- Agreement end dates (valid_until) are inclusive.
-- TÄRKEÄ SUUNNITTELUPÄÄTÖS:
--   Alkuperäinen PDF-tiedosto tallennetaan suoraan tietokantaan binäärimuodossa
--   (`BYTEA`), eikä erikseen palvelimen levylle!
--   Miksi: LXC 2 (FastAPI) pysyy näin täysin tilattomana eikä tarvitse jaettua
--   verkkolevyä LXC 3:n kanssa. Lisäksi varmuuskopiointi (`pg_dump`) ottaa kaiken kerralla.
--   `extracted_text` sisältää PDF:stä irrotetun tekstin hakua ja AI-vastaajaa varten.
--   `chk_agreements_validity_range` estää vahingon, jossa loppupäivä olisi ennen alkupäivää.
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
-- 5. Support Guides (Versioidut Markdown-ohjeet + Täystekstihaku)
-- ---------------------------------------------------------------------------
-- Stores multiple revisions per guide_id (e.g. GUIDE-101 v1.0 archived,
-- v2.0 published, v3.0 draft) while enforcing at most one published revision.
-- Miten versiointi ja tekstihaku toimivat tässä?
--   - Samalla ohjeella (esim. GUIDE-101) voi olla useita rivejä: vanha arkistoitu (v1.0),
--     nykyinen julkaistu (v2.0) ja keskeneräinen luonnos (v3.0).
--   - `uq_guides_guide_id_version` estää saman (ohje, versio) -parin tallennuksen kahdesti.
--   - `search_vector` (`GENERATED ALWAYS AS ... STORED`): PostgreSQL muodostaa tästä
--     automaattisesti hakusana-indeksin aina kun rivi lisätään tai muuttuu!
--     Otsikko saa korkeamman painon ('A') ja ohjeen teksti peruspainon ('B'),
--     jolloin otsikko-osumat nousevat hakutulosten kärkeen.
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

-- TÄRKEÄ SUOJA (osittainen uniikki-indeksi):
--   Estää tietokantatasolla sen, että samasta ohjeesta voisi olla vahingossa
--   yhtä aikaa kaksi julkaistua (`published`) versiota (esim. v2.0 ja v3.0).
CREATE UNIQUE INDEX IF NOT EXISTS idx_guides_one_published_per_guide
    ON guides (guide_id)
    WHERE status = 'published';

CREATE INDEX IF NOT EXISTS idx_guides_status
    ON guides (status);

-- `GIN`-indeksi on PostgreSQL:n pikahakemisto sanoille (`search_vector`).
-- Ilman tätä jokainen haku joutuisi skannaamaan kaikki tekstit rivi riviltä.
CREATE INDEX IF NOT EXISTS idx_guides_search_vector
    ON guides USING GIN (search_vector);

-- ---------------------------------------------------------------------------
-- 6. Document Chunks (Pilkottu hakutaulu AI/RAG-avustajalle)
-- ---------------------------------------------------------------------------
-- Stores heading-split guide sections, agreement sections, and handover notes
-- with source metadata and citation links.
-- Miksi tämä taulu on olemassa?
--   Pitkiä ohjeita tai sopimuksia ei kannata syöttää kokonaisina kielimallille.
--   `seed_data.py` pilkkoo jokaisen ohjeen (##-otsikot), sopimuksen ja vuoronvaihdon
--   pieniksi osiksi ("chunks") tänne valmiin lähdelinkin (`source_link`) kanssa.
--   Näin AI hakee PostgreSQL:n omalla tekstihaulla vain osuvimmat kappaleet —
--   emmekä tarvitse raskasta erillistä vektoritietokantaa 512 MiB konttiin!
--   `uq_document_chunks_identity` estää saman kappaleen tuplaantumisen uudelleenlatauksessa.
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

-- GIN-pikahakemisto RAG-hakupalojen sanoille + suodatinindeksi tyypin, tilan ja asiakkaan mukaan.
CREATE INDEX IF NOT EXISTS idx_document_chunks_search_vector
    ON document_chunks USING GIN (search_vector);

CREATE INDEX IF NOT EXISTS idx_document_chunks_filter
    ON document_chunks (source_type, status, customer_id);

-- ---------------------------------------------------------------------------
-- 7. Loan Inventory Snapshot (Lainakonevaraston tilannekuva)
-- ---------------------------------------------------------------------------
-- Records point-in-time loan unit stock observations; technicians must still
-- confirm real-time availability before promising pickup.
-- Huom: tämä kuvaa vain viimeisimmän tarkistushetken (`last_checked_at`, esim. 15:45)
-- tilannetta. Siksi sovellus ja RAG näyttävät aina varoituksen tarkistaa oikea tilanne
-- päivystäjältä ennen kuin asiakkaalle luvataan nouto.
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
-- 8. Shift Handovers (Vuoronvaihtomuistiot)
-- ---------------------------------------------------------------------------
-- Tallentaa päivystäjien muistiinpanot (esim. shift-handover-2026-11-20.txt).
-- `ON DELETE SET NULL`: vaikka tiketti tai kone poistettaisiin, muistiinpano säilyy lokissa.
-- `source_filename UNIQUE`: samaa tiedostoa ei tuoda tuplana jos seederi ajetaan uudelleen.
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
