# Company Brain — Agile Backlog & Task Board

This backlog tracks all planned work across the four project sprints and mirrors our **GitHub Projects** Kanban board (`Backlog` -> `Todo` -> `In Progress` -> `In Review` -> `Done`).

## Workflow Conventions
- **Statuses**:
  - `Done` — Merged to `main` and verified.
  - `In Review` — Pull Request open and awaiting cross-track review.
  - `In Progress` — Actively being worked on in a feature branch.
  - `Todo` — Ready to pick up in the current sprint.
  - `Backlog` — Planned for an upcoming sprint.
- **Branch Naming**: `feat/<task-id>-short-name` (for example, `feat/cb-02-postgres-schema`).
- **Cross-Review**: Every PR must be reviewed by at least one teammate from another track.

---

## Task Board

### Sprint 1 — Foundation & Data
| ID | Track | Task Description | Assignee | Status |
| :--- | :--- | :--- | :--- | :--- |
| `CB-01` | Track A | Initialize GitHub repository, folder structure, sample data copy, `PLAN.md`, and `BACKLOG.md` | Emil | `Done` |
| `CB-02` | Track A | Configure GitHub branch protection on `main` and mirror tasks into GitHub Projects Kanban board | Emil | `Todo` |
| `CB-03` | Track A | Implement PostgreSQL DDL in `backend/sql/schema.sql` (core tables, FKs, `UNIQUE(guide_id, version)`, FTS `tsvector` + `GIN` indexes) | Emil | `Done` |
| `CB-04` | Track A | Implement `backend/scripts/seed_data.py` to import CSVs, JSON tickets, PDF bytes + `pypdf` text, MD frontmatter/chunks, and optional handover/inventory files | Emil | `Todo` |
| `CB-05` | Track B | Set up FastAPI DB connection pool, Pydantic schemas, config loader, and verify `GET /api/health` against PostgreSQL | Neea | `Todo` |
| `CB-06` | Track B | Implement `GET /api/customers`, `/api/customers/{id}`, `/api/laptops`, and `/api/laptops/{id}` endpoints | Neea | `Todo` |
| `CB-07` | Track C | Install client dependencies (`npm install`), finalize Ember Island theme, sidebar layout, and typed API client wrapper | Jussi | `Todo` |
| `CB-08` | Track C | Build **Devices** lookup and **Customers** search/list views connected to the local FastAPI backend | Jussi | `Todo` |

### Sprint 2 — Core Technician Flows & Proxmox LXC 2/3
| ID | Track | Task Description | Assignee | Status |
| :--- | :--- | :--- | :--- | :--- |
| `CB-09` | Track A | Provision **LXC 3 (PostgreSQL 16)** on Proxmox, restrict `pg_hba.conf` to LXC 2, apply `schema.sql`, and run `seed_data.py` | Emil | `Backlog` |
| `CB-10` | Track A | Provision **LXC 2 (Backend API)** on Proxmox with Python 3.12 venv, `.env`, and `companybrain-api.service` systemd unit | Emil | `Backlog` |
| `CB-11` | Track B | Implement `GET /api/tickets/{id}`, `GET /api/agreements/{id}/pdf` (inline PDF stream + `Current`/`Expired` calculation), and `GET /api/loan-inventory` | Neea | `Backlog` |
| `CB-12` | Track B | Implement `GET /api/guides` (PostgreSQL Full-Text Search, `published` default) and `GET /api/guides/{guide_ref}` (version history + slug lookup) | Neea | `Backlog` |
| `CB-13` | Track C | Build Customer detail view (agreements table with `Current`/`Expired` badges + **Open PDF**, registered laptops, tickets including `device_id: null`) | Jussi | `Backlog` |
| `CB-14` | Track C | Build Laptop detail view (linked tickets, customer link) and Support Guides split-pane view (`react-markdown` + internal `.md` link routing) | Jussi | `Backlog` |

### Sprint 3 — RAG Engine, Web Frontend & Proxmox LXC 1
| ID | Track | Task Description | Assignee | Status |
| :--- | :--- | :--- | :--- | :--- |
| `CB-15` | Track A | Provision **LXC 1 (Nginx)** on Proxmox with HTTPS TLS cert, `/api/` reverse proxy to LXC 2, and static deployment script for `client/dist` | Emil | `Backlog` |
| `CB-16` | Track B | Implement entity extraction (`LT-*`, `CUST-*`, `HD-*`), active agreement/published guide chunk retrieval, and `draft` exclusion in RAG retriever | Neea | `Backlog` |
| `CB-17` | Track B | Implement LLM client adapter (Ollama `/api/chat` + cloud API fallback) and `POST /api/ask` with strict `[1]..[n]` source citations and snapshot caveats | Neea | `Backlog` |
| `CB-18` | Track C | Build **Ask Company Brain** view with question input, loading/error states, rendered `[1]..[n]` answer, and clickable **Sources** links | Jussi | `Backlog` |
| `CB-19` | Track C | Add Web-specific Guide version/draft inspector toggle, configurable backend URL for desktop, and Electron desktop packaging (`electron-builder`) | Jussi | `Backlog` |

### Sprint 4 — Verification, Documentation & Interview Prep
| ID | Track | Task Description | Assignee | Status |
| :--- | :--- | :--- | :--- | :--- |
| `CB-20` | Track A | Finalize `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, ER diagram, and verify container reboot persistence across LXC 1, 2, and 3 | Emil | `Backlog` |
| `CB-21` | Track B | Finalize `docs/API.md` (all endpoints + example JSON responses) and write `pytest` suite covering all 5 demo scenarios + 3 RAG edge-case tests | Neea | `Backlog` |
| `CB-22` | Track C | Polish UI states, verify parity between Electron Desktop client and Nginx Web SPA, and write User/UI manual verification checklist | Jussi | `Backlog` |
| `CB-23` | All | Execute full 8-point verification checklist against the 3 live Proxmox LXC containers | All | `Backlog` |
| `CB-24` | All | Team full-stack walkthrough (`Client -> LXC 1 -> LXC 2 -> LXC 3`) to prepare every member for individual assessment interviews | All | `Backlog` |
