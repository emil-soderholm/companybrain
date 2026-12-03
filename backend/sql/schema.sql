-- Company Brain — PostgreSQL 16 Schema (Starter Template)
-- Track A Owner: Emil (Task CB-03)
--
-- TODO(CB-03): Finalize column constraints, foreign keys, and PostgreSQL Full-Text Search
-- indexes before provisioning LXC 3. Run with:
--   psql "$DATABASE_URL" -f backend/sql/schema.sql

-- Planned core tables:
--   1. customers        (customer_id PK, organisation_name, support_email, site)
--   2. laptops          (device_id PK, customer_id FK, manufacturer, model, serial_number, operating_system, site, status)
--   3. support_tickets  (ticket_id PK, customer_id FK, device_id NULLABLE FK, opened_at TIMESTAMPTZ, title, description, status, resolution)
--   4. agreements       (agreement_id PK, customer_id FK, title, support_plan, valid_from DATE, valid_until DATE, pdf_bytes BYTEA, extracted_text TEXT)
--   5. guides           (id SERIAL PK, guide_id TEXT, title TEXT, version TEXT, status TEXT, effective_from DATE, effective_until DATE, updated_at DATE, filename_slug TEXT, body_markdown TEXT, UNIQUE(guide_id, version))
--   6. document_chunks  (id SERIAL PK, source_type TEXT, source_id TEXT, version TEXT, status TEXT, customer_id TEXT, section_title TEXT, content TEXT, search_vector TSVECTOR)
--   7. loan_inventory   (loan_device_id PK, model, pickup_site, status, last_checked_at TIMESTAMPTZ)
--   8. shift_handovers  (id SERIAL PK, ticket_id TEXT, customer_id TEXT, device_id TEXT, recorded_at TIMESTAMPTZ, note_text TEXT)
--
-- Planned Full-Text Search indexes:
--   - GIN index on guides.body_markdown / title (`to_tsvector('english', ...)`)
--   - GIN index on document_chunks.search_vector (`to_tsvector('english', section_title || ' ' || content)`)

CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    organisation_name TEXT NOT NULL,
    support_email TEXT NOT NULL,
    site TEXT NOT NULL
);

-- TODO(CB-03): Add remaining tables (laptops, support_tickets, agreements, guides,
-- document_chunks, loan_inventory, shift_handovers) and GIN full-text search indexes.
