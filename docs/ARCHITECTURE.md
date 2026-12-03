# Company Brain — System Architecture

> **Status:** Active (Track A — Emil). Updated with Group 7 Proxmox container inventory (Debian 13 trixie).

## 1. Layered Architecture

Company Brain separates presentation, ingress/TLS, application/RAG logic, and persistent storage across client devices and three Proxmox LXC containers:

```text
[ Desktop Client (Electron + React) ] ──┐
                                        ├── HTTP/HTTPS ──► [ LXC 1: Nginx (10.0.3.119) ]
[ Web Browser (React SPA from Nginx)  ] ──┘                  │
                                                             │ HTTP (8000)
                                                             ▼
                                                      [ LXC 2: FastAPI + RAG (10.0.3.120) ]
                                                             │
                                                             │ SQL / TCP (5432)
                                                             ▼
                                                      [ LXC 3: PostgreSQL 17 (10.0.3.121) ]
```

### Layer Breakdown
1. **Client Layer (User Device)**:
   - **Desktop Application**: Electron shell packaging the React + TypeScript + Tailwind SPA. Communicates exclusively with LXC 1.
   - **Web Frontend (Bonus)**: The same compiled React SPA served statically by Nginx on LXC 1, sharing the exact same `/api/*` endpoints.
2. **LXC 1 — Ingress & Reverse Proxy (`Nginx`, `harri-lamp-19`)**:
   - Serves static web assets (`client/dist`) on `/`.
   - Reverse-proxies `/api/*` requests over internal HTTP to LXC 2 (`10.0.3.120:8000`).
3. **LXC 2 — Application Logic & RAG (`Python 3.13 + FastAPI`, `harri-lamp-20`)**:
   - Stateless application server managed by `systemd` (`companybrain-api.service`).
   - Handles customer/laptop/ticket lookups, agreement validity evaluation (`valid_from <= date <= valid_until`), Markdown guide retrieval, PDF streaming, and the RAG pipeline (`POST /api/ask`).
   - Because each Proxmox LXC container has **512 MiB RAM**, RAG calls an external LLM endpoint (external Ollama host or cloud LLM API configured via `.env`) rather than running a local model inside LXC 2.
4. **LXC 3 — Data Service (`PostgreSQL 17`, `harri-lamp-21`)**:
   - Listens only on `127.0.0.1:5432` and `10.0.3.121:5432`; `pg_hba.conf` allows network connections solely from LXC 2 (`10.0.3.120/32`) using `scram-sha-256`.
   - Pre-installed `apache2` and `mariadb` are disabled on LXC 3 to conserve the 512 MiB RAM budget and reduce exposed ports.
   - Stores relational records (`customers`, `laptops`, `support_tickets`, `agreements`, `guides`, `loan_inventory`, `shift_handovers`), raw PDF agreements (`BYTEA`), and heading-split `document_chunks` indexed with PostgreSQL Full-Text Search (`tsvector` + `GIN`).

## 2. Proxmox Container Inventory (Group 7 — Debian 13 Trixie)

| Container | Role | Hostname / CTID | Internal IP | Exposed Ports | Allowed Upstream / Caller |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LXC 1** | Nginx Reverse Proxy & Web Host | `harri-lamp-19` (`319`) | `10.0.3.119` | `80/tcp` (`vamk.net:33019`), `443/tcp` | Technician desktop / browser |
| **LXC 2** | FastAPI Backend & RAG | `harri-lamp-20` (`320`) | `10.0.3.120` | `8000/tcp` (HTTP) | LXC 1 (`10.0.3.119`) only |
| **LXC 3** | PostgreSQL 17 Database | `harri-lamp-21` (`321`) | `10.0.3.121` | `5432/tcp` (PostgreSQL) | LXC 2 (`10.0.3.120`) only |

## 3. Storage Decisions
- **Why PostgreSQL stores PDFs (`BYTEA`) and Markdown guides**: Keeping all records, PDF agreement files, Markdown revisions (`published`, `archived`, `draft`), and FTS chunks in LXC 3 keeps LXC 2 completely stateless and avoids filesystem synchronization issues across containers.
- **Guide Versioning**: `guides` uses a surrogate primary key with `UNIQUE(guide_id, version)` so `GUIDE-101` can store `v1.0` (archived), `v2.0` (published), and `v3.0` (draft) concurrently without overwriting history.
