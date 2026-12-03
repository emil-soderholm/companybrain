# Company Brain — System Architecture

> **Status:** Initial template (Track A — Emil). Update container IPs, CTIDs, and ER diagram details as Proxmox LXCs are provisioned.

## 1. Layered Architecture

Company Brain separates presentation, ingress/TLS, application/RAG logic, and persistent storage across client devices and three Proxmox LXC containers:

```text
[ Desktop Client (Electron + React) ] ──┐
                                        ├── HTTPS (443) ──► [ LXC 1: Nginx ]
[ Web Browser (React SPA from Nginx)  ] ──┘                   │
                                                              │ HTTP (8000)
                                                              ▼
                                                       [ LXC 2: FastAPI + RAG ]
                                                              │
                                                              │ SQL / TCP (5432)
                                                              ▼
                                                       [ LXC 3: PostgreSQL 16 ]
```

### Layer Breakdown
1. **Client Layer (User Device)**:
   - **Desktop Application**: Electron shell packaging the React + TypeScript + Tailwind SPA. Communicates exclusively with LXC 1 over HTTPS.
   - **Web Frontend (Bonus)**: The same compiled React SPA served statically by Nginx on LXC 1, sharing the exact same `/api/*` endpoints.
2. **LXC 1 — Ingress & Reverse Proxy (`Nginx`)**:
   - Terminates HTTPS (TLS) for both desktop and browser clients.
   - Serves static web assets (`client/dist`) on `/`.
   - Reverse-proxies `/api/*` requests over internal HTTP to LXC 2 (`<LXC2_IP>:8000`).
3. **LXC 2 — Application Logic & RAG (`Python 3.12 + FastAPI`)**:
   - Stateless application server managed by `systemd` (`companybrain-api.service`).
   - Handles customer/laptop/ticket lookups, agreement validity evaluation (`valid_from <= date <= valid_until`), Markdown guide retrieval, PDF streaming, and the RAG pipeline (`POST /api/ask`).
   - Extracts text from PDFs during seeding via `pypdf` and communicates with PostgreSQL (LXC 3) and the configured LLM endpoint (Ollama or cloud fallback).
4. **LXC 3 — Data Service (`PostgreSQL 16`)**:
   - Listens only on the internal Proxmox bridge; `pg_hba.conf` allows connections solely from LXC 2.
   - Stores relational records (`customers`, `laptops`, `support_tickets`, `agreements`, `guides`, `loan_inventory`, `shift_handovers`), raw PDF agreements (`BYTEA`), and heading-split `document_chunks` indexed with PostgreSQL Full-Text Search (`tsvector` + `GIN`).

## 2. Proxmox Container Inventory (Fill In During Provisioning)

| Container | Role | Proxmox CTID | Internal IP | Exposed Ports | Allowed Upstream / Caller |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LXC 1** | Nginx Reverse Proxy & Web Host | `TBD` | `<LXC1_IP>` | `443/tcp` (HTTPS), `80/tcp` -> `443` | Technician desktop / browser |
| **LXC 2** | FastAPI Backend & RAG | `TBD` | `<LXC2_IP>` | `8000/tcp` (HTTP) | LXC 1 only |
| **LXC 3** | PostgreSQL 16 Database | `TBD` | `<LXC3_IP>` | `5432/tcp` (PostgreSQL) | LXC 2 only |

## 3. Storage Decisions
- **Why PostgreSQL stores PDFs (`BYTEA`) and Markdown guides**: Keeping all records, PDF agreement files, Markdown revisions (`published`, `archived`, `draft`), and FTS chunks in LXC 3 keeps LXC 2 completely stateless and avoids filesystem synchronization issues across containers.
- **Guide Versioning**: `guides` uses a surrogate primary key with `UNIQUE(guide_id, version)` so `GUIDE-101` can store `v1.0` (archived), `v2.0` (published), and `v3.0` (draft) concurrently without overwriting history.
