# Company Brain — Ember Island IT Services

Internal support knowledge base and technician assistant for **Ember Island IT Services**. Company Brain helps support technicians look up customers and laptops, inspect support agreements (PDF), review ticket history, search versioned Markdown support guides, and ask grounded questions via RAG (**Ask Company Brain**).

## Architecture Overview
```text
[ Desktop App (Electron + React) ] ──┐
                                     ├── HTTP / HTTPS ──► [ LXC 1: Nginx ] ── HTTP (8000) ──► [ LXC 2: FastAPI + RAG ] ── SQL (5432) ──► [ LXC 3: PostgreSQL 17 ]
[ Web Browser (SPA from Nginx)   ] ──┘                   Reverse proxy &                     Business rules, search,                    Records, MD guides,
                                                         static Web UI                       pypdf & LLM client                         PDF bytes & FTS index
```

## Team & Work Division

| Member    | Track                               | Ownership                                                                                                                 |
| --------- | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| **Emil**  | Track A — Infra, PostgreSQL & Data  | Proxmox LXC 1 & LXC 3 setup, `schema.sql`, `seed_data.py`, Nginx HTTPS & deploy scripts, infra/DB docs                    |
| **Neea**  | Track B — Backend API, Search & RAG | FastAPI services on LXC 2, core endpoints, PostgreSQL Full-Text Search, `POST /api/ask` RAG pipeline, `pytest` & API docs |
| **Jussi** | Track C — Desktop & Web UI          | React + TypeScript + Tailwind SPA, Electron desktop packaging, Web frontend build, UI docs & manual E2E verification      |

> **Shared Knowledge Policy:** All PRs require cross-track review, and the whole team walks through `Client -> LXC 1 -> LXC 2 -> LXC 3` together so every member can explain the full system in individual interviews.

## Repository Layout
```text
companybrain/
├── data/          # Sample dataset (customers, laptops, tickets, PDF agreements, MD guides, optional files)
├── docs/          # Architecture, API specification, and Proxmox deployment runbook
├── infra/         # LXC 1 (Nginx), LXC 2 (systemd), and LXC 3 (PostgreSQL) configuration templates
├── backend/       # Python FastAPI backend, SQL schema, data seeder, and pytest tests
├── client/        # Shared React + TypeScript SPA + Electron desktop wrapper
├── PLAN.md        # Master architectural plan, schema design, API contract, and sprint roadmap
└── BACKLOG.md     # Agile backlog and task tracking (mirrored with GitHub Projects)
```

## Quickstart (Windows PowerShell)

Install Docker Desktop (Linux containers), Python 3.13 and Node.js 22.12 or later.

### 1. Start the database and backend

Run from the repository root:
```powershell
docker compose up -d --wait db
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Check the local database settings in `backend/.env`. Set `LLM_PROVIDER=extractive` to use Ask without an external language model. Keep this file private and restart the backend after changing it.
```powershell
.\.venv\Scripts\python.exe scripts\seed_data.py --check
.\.venv\Scripts\python.exe scripts\seed_data.py --apply-schema
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check the [API health](http://127.0.0.1:8000/api/health) or [API documentation](http://127.0.0.1:8000/api/docs).

### 2. Start the frontend

Open another terminal in the repository root:
```powershell
cd client
npm.cmd ci
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173). Vite forwards API requests to the local backend.



See the [frontend guide](docs/FRONTEND.md) for Electron and Windows installation.

## Documentation & Planning

- Master plan & sprint roadmap: [PLAN.md](PLAN.md)
- Agile backlog & task status: [BACKLOG.md](BACKLOG.md)
- Frontend development and Windows installation: [FRONTEND.md](docs/FRONTEND.md)
- System architecture: [ARCHITECTURE.md](docs/ARCHITECTURE.md)
- HTTP API contract: [API.md](docs/API.md)
- Proxmox LXC deployment guide: [DEPLOYMENT.md](docs/DEPLOYMENT.md)
