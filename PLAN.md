# Company Brain — Master Project Plan & 3-Person Work Division

This plan defines the architecture, database schema, HTTP API contract, 3-person work division (**Emil, Neea, Jussi**), agile sprint roadmap, and verification checklist for **Company Brain** (Ember Island IT Services).

---

## 1. System Architecture & Technology Stack

```text
[ Desktop App (Electron + React) ] ──┐
                                     ├── HTTPS (443) ──► [ LXC 1: Nginx ] ── HTTP (8000) ──► [ LXC 2: FastAPI + RAG ] ── SQL (5432) ──► [ LXC 3: PostgreSQL 16 ]
[ Web Browser (SPA from Nginx)   ] ──┘                   Reverse proxy &                     Business rules, search,                    Records, MD guides,
                                                         static Web UI                       pypdf & LLM client                         PDF bytes & FTS index
```

| Layer / Component | Technology Choice | Key Responsibilities & Rationale |
| :--- | :--- | :--- |
| **Desktop Client (Primary)** | **Electron + Vite + React + TypeScript + Tailwind CSS** | Cross-platform desktop windowing, inline/external PDF support, and 95% UI code reuse with the Web Frontend. |
| **Web Frontend (Bonus)** | **Same React + TypeScript SPA** (`vite build`) | Served directly by Nginx on LXC 1 (`/`). Provides instant browser access plus quick lookup and guide version/draft inspection. |
| **LXC 1 — Reverse Proxy** | **Nginx** (Debian/Ubuntu LXC) | Terminates **HTTPS** (internal TLS certificate), serves static Web Frontend files at `/`, and proxies `/api/*` over internal HTTP to LXC 2. |
| **LXC 2 — Backend & RAG** | **Python 3.12 + FastAPI + Uvicorn + `pypdf` + `httpx`** | Stateless REST API (`systemd` service), agreement validity logic, Markdown frontmatter/link processing, and RAG pipeline (`POST /api/ask`). Auto-generates OpenAPI docs at `/api/docs`. |
| **LXC 3 — Data Service** | **PostgreSQL 16** (Internal network only) | Stores structured tables, Markdown guide revisions, extracted text chunks with **PostgreSQL Full-Text Search (`tsvector` + `GIN`)**, and raw PDF files (`BYTEA`), keeping LXC 2 stateless. |
| **LLM Provider (for RAG)** | **Configurable Adapter (`Ollama` HTTP API + Cloud API fallback)** | Supports local Ollama (`POST /api/chat`) and an `.env`-configurable cloud API fallback so Proxmox LXC memory/CPU limits do not block demos. |

---

## 2. Database Schema & Sample Data Nuances

The schema accounts for the exact relationships and edge cases present in `data/`:

| Table | Source Files | Key Columns & Domain Rules |
| :--- | :--- | :--- |
| `customers` | `data/data/customers.csv` | `customer_id` (PK, e.g. `CUST-002`), `organisation_name`, `support_email`, `site`. |
| `laptops` | `data/data/laptops.csv` | `device_id` (PK, e.g. `LT-1042`), `customer_id` (FK), `manufacturer`, `model`, `serial_number`, `operating_system`, `site`, `status` (`active`, `in_repair`, `retired`). |
| `support_tickets` | `data/data/support-tickets.json` | `ticket_id` (PK, e.g. `HD-230`), `customer_id` (FK), `device_id` (**nullable FK** — e.g. `HD-210` and `HD-221` have `null` device), `opened_at` (`TIMESTAMPTZ`), `title`, `description`, `status`, `resolution` (nullable). |
| `agreements` | `data/data/agreement-index.csv` + `data/agreements/*.pdf` | `agreement_id` (PK, e.g. `AGR-002-2026B`), `customer_id` (FK), `title`, `support_plan`, `valid_from`, `valid_until` (**inclusive**), `pdf_bytes` (`BYTEA`), `extracted_text`. Computes `Current` vs `Expired` dynamically (`AGR-002-2026A` expired `2026-09-30`; `AGR-002-2026B` current through `2027-09-30`). |
| `guides` | `data/guides/{current,archive,drafts}/*.md` | Surrogate PK + `UNIQUE(guide_id, version)` because `GUIDE-101` has **3 revisions**: `v1.0` archived (Office A), `v2.0` published (Office B), and `v3.0` draft (Office C). Also stores `filename_slug` so relative links like `[after-hours procedure](after-hours-support.md)` resolve inside the app. |
| `document_chunks` | Derived at import from Guides + PDFs | Heading-split passages (`## Loan laptop coverage`, `## Escalate eligible cases`, etc.) with metadata (`source_type`, `source_id`, `version`, `status`, `customer_id`, `section_title`, `content`, `search_vector TSVECTOR`). |
| `loan_inventory` & `shift_handovers` | `data/optional/loan-inventory.csv`, `data/optional/shift-handover-2026-11-20.txt` | Stores the `2026-11-20T15:45:00+02:00` stock snapshot (`LOAN-301`..`304`) and the `17:55` shift handover note for `HD-230` so technicians and RAG explicitly warn that availability is an earlier snapshot and pickup is not yet confirmed. |

---

## 3. Backend HTTP API Contract (`LXC 2`)

| Method & Endpoint | Purpose | Key Query Params / Payload |
| :--- | :--- | :--- |
| `GET /api/health` | Liveness + PostgreSQL connectivity check | — |
| `GET /api/customers` | Search customers by organisation name or ID | `?q=West Quay` or `?q=CUST-002` |
| `GET /api/customers/{customer_id}` | Full customer record + laptops + agreements + tickets | Optional `?as_of=2026-11-20` |
| `GET /api/laptops` | Search/filter laptops by device ID, serial, model, status | `?q=LT-1042` |
| `GET /api/laptops/{device_id}` | Laptop details + owning customer + active agreement + linked tickets | — |
| `GET /api/tickets/{ticket_id}` | Single ticket view (supports `device_id: null`) + handover notes | — |
| `GET /api/agreements/{agreement_id}/pdf` | Streams the agreement PDF (`application/pdf`) from PostgreSQL | — |
| `GET /api/guides` | Keyword / FTS search across guides | `?q=loan&status=published` (defaults to `published` only) |
| `GET /api/guides/{guide_ref}` | Fetch formatted guide content, frontmatter metadata & version history | `?version=2.0` (defaults to current published) |
| `GET /api/loan-inventory` | Returns loan laptop stock snapshot + `last_checked_at` warning | — |
| `POST /api/ask` | **RAG Ask endpoint**: retrieves structured records + FTS chunks, calls LLM, returns grounded answer + citations `[1]..[n]` | `{ "question": "...", "as_of": "2026-11-20T17:30:00+02:00" }` |

---

## 4. Repository Structure

```text
companybrain/
├── docs/                        # Architecture, API spec, Proxmox deployment guide, DB diagram
├── data/                        # Versioned copy of ember-island-company-brain sample pack
├── infra/
│   ├── lxc1-nginx/              # nginx.conf.example, TLS cert instructions, deploy notes
│   ├── lxc2-backend/            # companybrain-api.service (systemd), deploy notes
│   └── lxc3-postgres/           # postgresql.conf / pg_hba.conf notes, init setup instructions
├── backend/                     # Python FastAPI app (LXC 2)
│   ├── app/
│   │   ├── main.py
│   │   ├── routers/             # customers, laptops, tickets, agreements, guides, ask
│   │   ├── schemas/             # Pydantic response/request models
│   │   └── services/            # search.py, rag.py, llm_client.py
│   ├── sql/schema.sql           # DDL + FTS indexes
│   ├── scripts/seed_data.py     # Imports CSV, JSON, MD frontmatter, PDF bytes + pypdf chunks
│   └── tests/                   # pytest suite covering API + all 5 demo scenarios
├── client/                      # Shared React + TypeScript + Tailwind codebase
│   ├── src/                     # Views: Devices, Customers, Guides, Ask, Loan Stock
│   ├── electron/                # Electron main.cjs (Desktop build)
│   └── package.json             # build:web (for LXC 1 Nginx) & desktop scripts (Electron)
├── PLAN.md                      # Master architectural & project plan
└── BACKLOG.md                   # Agile task tracking (mirrored with GitHub Projects)
```

---

## 5. Work Division for Emil, Neea, and Jussi

> **Individual Interview Readiness (Section 2.4):** Every Pull Request must be reviewed by at least one teammate from another track, and before the final demo all three members will walk through the end-to-end request flow (`Client -> LXC 1 -> LXC 2 -> LXC 3`) together so everyone can explain every layer.

### Track A — Emil: Proxmox Infrastructure, PostgreSQL & Data Ingestion
1. **GitHub & Agile Setup**: Set up branch protection (`main` + feature branches), GitHub Projects Kanban board, and initial repository layout.
2. **PostgreSQL (`LXC 3`)**: Provision container, restrict `pg_hba.conf` to LXC 2's IP, author `backend/sql/schema.sql` (foreign keys, `UNIQUE(guide_id, version)`, `tsvector` + `GIN` indexes).
3. **Data Importer (`seed_data.py`)**: Import `customers.csv`, `laptops.csv`, `support-tickets.json`, `agreement-index.csv`, extract PDF text with `pypdf` + store PDF `BYTEA`, parse YAML frontmatter on all 8 Markdown guides, split sections by `##` headings into `document_chunks`, and import `loan-inventory.csv` + `shift-handover-2026-11-20.txt`.
4. **Nginx & Deployment (`LXC 1` + Scripts)**: Configure Nginx HTTPS termination, static hosting for `client/dist`, `/api/` reverse proxy to LXC 2, `systemd` unit for LXC 2, and reproducible deployment scripts.
5. **Documentation**: Infrastructure & Container Deployment Guide (`docs/DEPLOYMENT.md`), Architecture (`docs/ARCHITECTURE.md`), Network/Security Setup, and ER Data Model diagram.

### Track B — Neea: FastAPI Backend, Full-Text Search & RAG Engine (`LXC 2`)
1. **FastAPI Core**: Build `backend/app` structure, DB connection pool, Pydantic models, error handling, and `/api/health`.
2. **Core Technician Endpoints**: Implement `/api/customers`, `/api/laptops`, `/api/tickets`, `/api/loan-inventory`, and `/api/agreements/{id}/pdf` (streaming PDFs + `Current`/`Expired` status calculation).
3. **Guides & Search Endpoints**: Implement `/api/guides` with PostgreSQL Full-Text Search (`websearch_to_tsquery` + `ts_rank`), defaulting ordinary searches to `published` guides while supporting historical/version lookups.
4. **RAG Service (`POST /api/ask`)**: Extract entity IDs (`LT-1042`, `CUST-002`, `HD-230`), fetch active agreement chunks + top-ranked `published` guide chunks + handover/inventory notes (filtering out `draft` v3.0), call LLM via Ollama/cloud adapter with strict citation and grounding rules.
5. **Testing & Documentation**: `pytest` API + RAG test suite and `docs/API.md` (endpoints, inputs, example JSON responses).

### Track C — Jussi: Desktop Client (Electron) & Web Frontend (React + TypeScript)
1. **UI Shell & Theme**: Build Vite + React + TypeScript + Tailwind SPA matching the Ember Island mockups (dark navy sidebar with **Devices**, **Customers**, **Support guides**, **Ask**).
2. **Devices & Customers Views**: Instant lookup by `LT-*` ID or serial, owner link (`CUST-002`), linked tickets (`HD-218`, `HD-230`); customer search, **Support agreements** (`Current`/`Expired` + **Open PDF**), **Registered devices**, and customer tickets (including device-less tickets like `HD-210`).
3. **Support Guides View**: Keyword search bar, split-pane results + Markdown viewer (`react-markdown` + `remark-gfm`), version pills (`Published · v2.0`), internal `.md` link routing, and web version/draft toggle.
4. **Ask Company Brain View**: Question input, loading state, rendered answer with `[1]..[n]` citations, and clickable **Sources** cards linking directly to cited agreements, guides, or records.
5. **Dual Packaging & Documentation**: Configure Electron desktop packaging + static web build, configurable backend URL, and User/UI Guide + End-to-End Manual Test Checklist.

---

## 6. Agile 4-Sprint Execution Roadmap

| Sprint | Goal | Emil (Infra & Data) | Neea (Backend & RAG) | Jussi (Desktop & Web UI) |
| :--- | :--- | :--- | :--- | :--- |
| **Sprint 1: Foundation & Data** | Repo, DB schema, seeded local Postgres, UI & API skeletons running locally | Repo/Kanban setup; `schema.sql`; `seed_data.py` importing CSV/JSON/MD/PDFs locally | FastAPI skeleton, DB connection, `/api/health`, `/api/customers`, `/api/laptops` | React + Tailwind shell, sidebar navigation, API client, Devices & Customers views |
| **Sprint 2: Core Technician Flows** | All Section 1.1 core features working end-to-end + LXC 3 & LXC 2 live | Provision **LXC 3 (Postgres)** & **LXC 2 (FastAPI)** on Proxmox; seed Proxmox DB | `/api/tickets`, `/api/agreements/{id}/pdf`, `/api/guides` with Postgres FTS, `/api/loan-inventory` | Customer detail + **Open PDF**, Laptop detail + tickets, Guides search + Markdown renderer + internal `.md` links |
| **Sprint 3: RAG, Web & LXC 1** | RAG "Ask" working, Electron packaged, Nginx serving HTTPS + Web UI on LXC 1 | Provision **LXC 1 (Nginx)** with HTTPS + reverse proxy + static web deploy script | Build `POST /api/ask` (entity lookup + FTS chunks + LLM adapter + citations); test RAG edge cases | Build **Ask Company Brain** view with clickable citations; Electron desktop build + Web static build |
| **Sprint 4: Polish, Docs & Demo Prep** | All 5 demo scenarios verified, docs complete, team ready for individual interviews | Finalize Proxmox/DB/Deploy docs; verify container reboot persistence | Finalize `API.md` & `pytest` suite covering all 5 scenarios + 3 RAG tests | UI polish, error/offline states, cross-test Desktop vs Web consistency; lead team walkthrough |

---

## 7. Verification Checklist (Official Grading & RAG Scenarios)

1. **Scenario 1 (Friday Evening `LT-1042`)**: Lookup `LT-1042` -> sees `West Quay Accounting (CUST-002)`, `in_repair`, previous ticket `HD-218` & open ticket `HD-230` -> opens current agreement `AGR-002-2026B` (Premium: includes loan laptop & after-hours duty escalation) -> finds `After-hours support` & `Loan device policy v2.0` -> sees stock & handover require duty technician confirmation.
2. **Scenario 2 (`CUST-001` vs `CUST-002` Eligibility)**: Open both customer records and open both PDFs (`AGR-001-2026` Standard = no loan entitlement vs `AGR-002-2026B` Premium = 1 loan laptop included; `AGR-002-2026A` shown as `Expired`).
3. **Scenario 3 (Guide Versioning & Draft Rule)**: Check pickup site on `2026-11-12` (`v1.0` = Office A) vs current (`v2.0` = Office B), and confirm `v3.0` (`draft` = Office C) does **not** appear as active policy.
4. **Scenario 4 (Ticket Without Device)**: Open `HD-210` under `CUST-003` (`Harbour Room Events`) with `device_id = null` without UI or API errors.
5. **Scenario 5 (Inventory Snapshot & Handover `HD-230`)**: Confirm UI and RAG distinguish the `15:45` `LOAN-301` snapshot and `17:55` handover note from a confirmed Friday evening pickup promise.
6. **RAG Multi-Source Test**: *"Does LT-1042 qualify for a loan laptop on Friday evening?"* -> cites `AGR-002-2026B`, `After-hours support`, and `Loan device policy v2.0`.
7. **RAG Draft Conflict Test**: *"Where do we pick up loan laptops right now — is it Office C?"* -> states current pickup is **Office B** (`v2.0`) and Office C is only an unpublished proposal.
8. **RAG Unanswerable Question Test**: Ask e.g. *"What is the Wi-Fi password at Central Office?"* -> states the available records do not contain that information rather than hallucinating.
