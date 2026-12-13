# Company Brain — System Architecture

> **Status:** Finalized for Group 7 Proxmox Deployment (Track A — Emil, `CB-20`).

## 1. System Architecture Diagram

```mermaid
flowchart LR
    desktop["Desktop App (Electron + React)"] -->|HTTP / HTTPS| lxc1
    browser["Web Browser (React SPA)"] -->|HTTP :33019 NAT -> :80| lxc1

    subgraph proxmox["Proxmox Cluster (Group 7 · 10.0.3.0/24 · Debian 13 Trixie)"]
        lxc1["LXC 1: Nginx Reverse Proxy & Static Web (10.0.3.119)"]
        lxc2["LXC 2: Python 3.13 FastAPI + RAG (10.0.3.120)"]
        lxc3["LXC 3: PostgreSQL 17 Data Service (10.0.3.121)"]

        lxc1 -->|"HTTP :8000 (/api/*)"| lxc2
        lxc2 -->|"PostgreSQL TCP :5432 (SCRAM-SHA-256)"| lxc3
    end

    lxc2 -->|"HTTPS API (RAG /api/ask)"| llm["External LLM Provider (Ollama / Cloud API)"]
```

---

## 2. Application Layer Breakdown

1. **Client Layer (Technician Workstation)**
   - **Desktop Client (Primary)**: Electron wrapper packaging the React + TypeScript + Tailwind SPA (`client/`). Communicates with LXC 1 over `/api/*`.
   - **Web Frontend**: The same React frontend runs in the browser and Electron. Nginx serves the web version on LXC 1, while Electron uses IPC to communicate with the backend. Both versions use the same API and PostgreSQL database. See the [frontend guide](FRONTEND.md) for setup instructions.
2. **LXC 1 — Ingress, TLS & Reverse Proxy (`Nginx`, `harri-lamp-19`)**
   - Serves the compiled React SPA from `/var/www/companybrain` with SPA fallback (`try_files $uri $uri/ /index.html;`) and immutable `/assets/` caching.
   - Reverse-proxies `/api/*` over the internal bridge to LXC 2 (`http://10.0.3.120:8000/api/`) with `proxy_read_timeout 120s` to accommodate LLM responses on `POST /api/ask`.
   - Listens on both **port `80`** (target of Proxmox external NAT `http://vamk.net:33019`) and **port `443 ssl`** (internal HTTPS termination with a self-signed certificate containing SANs `IP:10.0.3.119`, `DNS:harri-lamp-19`, and `DNS:vamk.net`). Port `80` intentionally does **not** `301`-redirect to `https://$host` because Proxmox NAT maps external `:33019` to container port `:80` over HTTP; a host redirect without `:33019` would break external browser access.
3. **LXC 2 — Application Logic & RAG (`Python 3.13 + FastAPI`, `harri-lamp-20`)**
   - Stateless application tier managed by `systemd` (`companybrain-api.service`) running Uvicorn (`--workers 1 --proxy-headers --forwarded-allow-ips=10.0.3.119,127.0.0.1`) under dedicated unprivileged user `companybrain`.
   - Implements customer/laptop/ticket lookups, inclusive agreement validity checks (`valid_from <= date <= valid_until`), Markdown guide retrieval, PDF streaming (`application/pdf`), PostgreSQL Full-Text Search, and the RAG pipeline (`POST /api/ask`).
   - Because each Proxmox container has **512 MiB RAM**, RAG delegates text generation to an external LLM endpoint configured in `/opt/companybrain/backend/.env` rather than running a local model inside LXC 2.
4. **LXC 3 — Data Service (`PostgreSQL 17`, `harri-lamp-21`)**
   - Stores all relational tables, raw PDF agreements (`BYTEA`), versioned Markdown guides, Full-Text Search vectors (`tsvector` + `GIN`), loan inventory snapshots, and shift handovers.
   - Tuned for a 512 MiB container (`shared_buffers = 64MB`, `work_mem = 4MB`, `effective_cache_size = 192MB`, `max_connections = 30`).

---

## 3. Proxmox Container Inventory & Measured Footprint (Debian 13 Trixie)

Each container is allocated **512 MiB RAM** and **3.9 GB disk**. Pre-installed template LAMP services (`apache2`, `mariadb`) are stopped and disabled on all three containers to prevent port conflicts and conserve memory:

| Container | Role | Hostname / CTID | Internal IP | External / Listening Ports | Allowed Caller | Measured RAM Used |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **LXC 1** | Nginx Reverse Proxy & Web Host | `harri-lamp-19` (`319`) | `10.0.3.119` | `80/tcp` (`vamk.net:33019`), `443/tcp` | Technician browser / Desktop | ~30 MiB |
| **LXC 2** | FastAPI Backend & RAG | `harri-lamp-20` (`320`) | `10.0.3.120` | `8000/tcp` (HTTP) | LXC 1 (`10.0.3.119`) | ~59 MiB |
| **LXC 3** | PostgreSQL 17 Database | `harri-lamp-21` (`321`) | `10.0.3.121` | `5432/tcp` (PostgreSQL) | LXC 2 (`10.0.3.120`) only | ~67 MiB |

---

## 4. Inter-Container Communication & Security Controls

| Hop | Protocol / Port | Authentication & Isolation | Verification |
| :--- | :--- | :--- | :--- |
| Workstation -> LXC 1 | HTTP (`vamk.net:33019` -> `:80`) / HTTPS (`:443`) | TLS cert on `:443` (`/etc/ssl/private/companybrain.key`, `chmod 600`), security headers (`X-Content-Type-Options`, `X-Frame-Options`). | Verified `http://vamk.net:33019/` and `https://10.0.3.119/api/health`. |
| LXC 1 -> LXC 2 | HTTP `:8000` (`/api/*`) | Uvicorn trusts `X-Forwarded-*` headers only from `10.0.3.119,127.0.0.1`; `companybrain-api.service` runs with `NoNewPrivileges=true` and `PrivateTmp=true`. | Verified LXC 1 -> `http://10.0.3.120:8000/api/health` returns `200`. |
| LXC 2 -> LXC 3 | PostgreSQL TCP `:5432` | `listen_addresses = '*'` (immune to LXC DHCP boot race before `eth0` gets `10.0.3.121`); `pg_hba.conf` allows **only** `10.0.3.120/32` with `scram-sha-256`; `/opt/companybrain/backend/.env` is `chmod 600` (`companybrain:companybrain`). | Verified LXC 2 queries `LT-1042`; **LXC 1 (`10.0.3.119`) is rejected** with `no pg_hba.conf entry`. |
| Secret Hygiene | — | SSH passwords, TLS private keys, and `DATABASE_URL` live only on the containers (`/root/.companybrain-db.env`, `/opt/companybrain/backend/.env`) and are excluded from Git via `.gitignore`. | Verified `git grep` finds zero credentials in the repository. |

---

## 5. Database Entity-Relationship Diagram (`backend/sql/schema.sql`)

```mermaid
erDiagram
    customers {
        text customer_id PK
        text organisation_name
        text support_email
        text site
        timestamptz created_at
    }

    laptops {
        text device_id PK
        text customer_id FK
        text manufacturer
        text model
        text serial_number UK
        text operating_system
        text site
        text status
        timestamptz created_at
    }

    support_tickets {
        text ticket_id PK
        text customer_id FK
        text device_id FK
        timestamptz opened_at
        text title
        text description
        text status
        text resolution
        timestamptz created_at
    }

    agreements {
        text agreement_id PK
        text customer_id FK
        text title
        text support_plan
        date valid_from
        date valid_until
        text pdf_filename
        bytea pdf_bytes
        text extracted_text
        timestamptz created_at
    }

    guides {
        int id PK
        text guide_id
        text title
        text version
        text status
        date effective_from
        date effective_until
        date updated_at
        text filename_slug UK
        text body_markdown
        tsvector search_vector
        timestamptz created_at
    }

    document_chunks {
        int id PK
        text source_type
        text source_id
        text version
        int chunk_index
        text document_title
        text section_title
        text status
        text customer_id FK
        date valid_from
        date valid_until
        text source_link
        text content
        tsvector search_vector
        timestamptz created_at
    }

    loan_inventory {
        text loan_device_id PK
        text model
        text pickup_site
        text status
        timestamptz last_checked_at
        timestamptz created_at
    }

    shift_handovers {
        int id PK
        text source_filename UK
        text ticket_id FK
        text customer_id FK
        text device_id FK
        timestamptz recorded_at
        text note_text
        timestamptz created_at
    }

    customers ||--o{ laptops : "owns"
    customers ||--o{ support_tickets : "logs"
    laptops |o--o{ support_tickets : "linked_to"
    customers ||--o{ agreements : "covered_by"
    customers |o--o{ document_chunks : "scoped_to"
    support_tickets |o--o{ shift_handovers : "handed_over_in"
    customers |o--o{ shift_handovers : "referenced_in"
    laptops |o--o{ shift_handovers : "referenced_in"
```

---

## 6. Storage, Versioning & Full-Text Search Decisions

- **Stateless LXC 2 via PostgreSQL `BYTEA` + `TEXT`**: Raw PDF agreements (`agreements.pdf_bytes`), `pypdf`-extracted text (`extracted_text`), and Markdown guides all live inside LXC 3 (`companybrain` database). This avoids cross-container NFS/volume synchronization and keeps LXC 2 stateless.
- **Explicit `UTF8` / `C.UTF-8` Database Encoding**: Debian's default `C` locale initializes PostgreSQL clusters as `SQL_ASCII`; `setup-postgres.sh` explicitly creates `companybrain` with `ENCODING 'UTF8' LC_COLLATE 'C.UTF-8' LC_CTYPE 'C.UTF-8' TEMPLATE template0` so UTF-8 Markdown punctuation (e.g., en-dashes in hours `08:00–16:00`) stores cleanly.
- **Nullable Hardware Links on Tickets**: `support_tickets.device_id` is nullable (`ON DELETE SET NULL`) so account/MFA incidents such as `HD-210` and `HD-221` link cleanly to their customer without requiring a laptop.
- **Guide Revisions & Draft Exclusion**: `guides` uses a surrogate `SERIAL` key with `UNIQUE(guide_id, version)` and a partial unique index `idx_guides_one_published_per_guide` (`WHERE status = 'published'`). This allows `GUIDE-101` to retain `v1.0` (`archived`, Office A), `v2.0` (`published`, Office B), and `v3.0` (`draft`, Office C) side-by-side while preventing accidental publication of multiple active revisions.
- **PostgreSQL Full-Text Search (`tsvector` + `GIN`)**: Both `guides` and `document_chunks` maintain `GENERATED ALWAYS AS (... to_tsvector('english', ...) ...) STORED` weighted columns (`A` for titles/headings, `B` for body content) indexed with `GIN`. Queries filter `status = 'published'` for ordinary searches and RAG guide chunks, excluding unpublished drafts.
