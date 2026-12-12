# Company Brain — Ember Island IT Services

Internal support knowledge base and technician assistant for **Ember Island IT Services**. Company Brain helps support technicians look up customers and laptops, inspect support agreements (PDF), review ticket history, search versioned Markdown support guides, and ask grounded questions via RAG (**Ask Company Brain**).

## Architecture Overview

```text
[ Desktop App (Electron + React) ] ──┐
                                     ├── HTTPS (443) ──► [ LXC 1: Nginx ] ── HTTP (8000) ──► [ LXC 2: FastAPI + RAG ] ── SQL (5432) ──► [ LXC 3: PostgreSQL 16 ]
[ Web Browser (SPA from Nginx)   ] ──┘                   Reverse proxy &                     Business rules, search,                    Records, MD guides,
                                                         static Web UI                       pypdf & LLM client                         PDF bytes & FTS index
```

## Team & Work Division

| Member | Track | Ownership |
| :--- | :--- | :--- |
| **Emil** | Track A — Infra, PostgreSQL & Data | Proxmox LXC 1 & LXC 3 setup, `schema.sql`, `seed_data.py`, Nginx HTTPS & deploy scripts, infra/DB docs |
| **Neea** | Track B — Backend API, Search & RAG | FastAPI services on LXC 2, core endpoints, PostgreSQL Full-Text Search, `POST /api/ask` RAG pipeline, `pytest` & API docs |
| **Jussi** | Track C — Desktop & Web UI | React + TypeScript + Tailwind SPA, Electron desktop packaging, Web frontend build, UI docs & manual E2E verification |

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

## Quickstart (Local Development)

### 0. Local Database (Docker PostgreSQL 16)

```bash
# Start PostgreSQL 16 on localhost:5432 (auto-applies backend/sql/schema.sql on first start)
docker compose up -d

# Re-apply schema changes cleanly to an existing container
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U companybrain -d companybrain < backend/sql/schema.sql
```

### 1. Backend (`backend/`)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Verify sample data paths before seeding PostgreSQL
python3 scripts/seed_data.py --check

# Import sample data into PostgreSQL (idempotent — safe to re-run)
python3 scripts/seed_data.py

# Start the FastAPI development server
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI documentation is available at `http://localhost:8000/api/docs` once running.

### 2. Client (`client/`)

```bash
cd client
npm ci
cp .env.example .env

# Web SPA development server (proxies /api to localhost:8000)
npm run dev

# Build static web bundle for LXC 1 Nginx
npm run build:web
```

### Shared API client

The [shared API client](client/src/api/client.ts) provides four functions for web and Electron.

- `getHealth()`
- `searchCustomers(query)`
- `searchLaptops(query)`
- `getLaptopDetails(deviceId)`

Browser requests, including Electron in Vite mode, use the Vite or Nginx proxy. The local Electron build uses a restricted preload and IPC bridge.

The client validates responses, reports failures as `ApiError`, and supports cancellation with an optional `AbortSignal`. The 10-second timeout covers the request and response body.

#### Configuration

See [`client/.env.example`](client/.env.example). `VITE_API_BASE_URL` defaults to `/api`. Set `COMPANYBRAIN_API_BASE_URL` in the environment that launches Electron, using a URL ending in `/api`. HTTP is limited to unpackaged loopback development. Other destinations require trusted HTTPS.

With the local backend running, launch from `client/`. Both examples clear `ELECTRON_START_URL` so Electron loads the local build.

**PowerShell**

```powershell
Remove-Item Env:ELECTRON_START_URL -ErrorAction SilentlyContinue
$env:COMPANYBRAIN_API_BASE_URL = "http://127.0.0.1:8000/api"
npm.cmd run build:desktop
```

**Bash**

```bash
unset ELECTRON_START_URL
COMPANYBRAIN_API_BASE_URL=http://127.0.0.1:8000/api npm run build:desktop
```

#### Testing

Local integration tests passed against FastAPI and seeded PostgreSQL in a browser and in both Electron modes. Production Nginx, trusted HTTPS, and packaged Electron remain unverified. The UI pages have yet to call the client.

## Documentation & Planning

- Master plan & sprint roadmap: [`PLAN.md`](PLAN.md)
- Agile backlog & task status: [`BACKLOG.md`](BACKLOG.md)
- System architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- HTTP API contract: [`docs/API.md`](docs/API.md)
- Proxmox LXC deployment guide: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
