# Company Brain — Proxmox Deployment Runbook

> **Status:** Runbook template (Track A — Emil). Fill in concrete Proxmox hostnames, IPs, and exact commands as each container is provisioned.

## Prerequisites
- Three Debian 12 or Ubuntu 24.04 LXC containers created on the Proxmox cluster on a shared internal bridge:
  - **LXC 1**: Nginx Reverse Proxy + Static Web SPA
  - **LXC 2**: Python 3.12 + FastAPI Backend & RAG Service
  - **LXC 3**: PostgreSQL 16 Data Service
- Git repository cloned/pulled cleanly on LXC 2 (and built `client/dist` pushed/copied to LXC 1).

---

## 1. LXC 3 — PostgreSQL 16 (`infra/lxc3-postgres/`)
1. Install PostgreSQL 16 (`apt update && apt install -y postgresql`).
2. Create the `companybrain` database and dedicated application role with a strong password.
3. Configure `postgresql.conf` (`listen_addresses = '<LXC3_IP>'` or `'*'`) and `pg_hba.conf` to allow SCRAM-SHA-256 connections **only** from `<LXC2_IP>/32`.
4. Restart PostgreSQL (`systemctl restart postgresql` and verify `systemctl enable postgresql`).
5. Apply `backend/sql/schema.sql` and run `backend/scripts/seed_data.py` against the database.

---

## 2. LXC 2 — FastAPI Backend (`infra/lxc2-backend/`)
1. Install Python 3.12, `python3-venv`, and build tools if needed.
2. Deploy repository code to `/opt/companybrain`.
3. Create virtual environment and install dependencies:
   ```bash
   cd /opt/companybrain/backend
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
4. Create `/opt/companybrain/backend/.env` from `.env.example` with LXC 3's `DATABASE_URL` and the configured LLM settings (`OLLAMA_BASE_URL` or `LLM_API_KEY`).
5. Install and start `infra/lxc2-backend/companybrain-api.service`:
   ```bash
   cp /opt/companybrain/infra/lxc2-backend/companybrain-api.service /etc/systemd/system/
   systemctl daemon-reload
   systemctl enable --now companybrain-api
   ```
6. Verify locally on LXC 2: `curl http://localhost:8000/api/health`.

---

## 3. LXC 1 — Nginx Reverse Proxy & Web UI (`infra/lxc1-nginx/`)
1. Install Nginx (`apt update && apt install -y nginx`).
2. Generate or install TLS certificate & private key for internal HTTPS (do **not** commit private keys to Git).
3. Copy `client/dist/` build artifacts to `/var/www/companybrain/`.
4. Adapt `infra/lxc1-nginx/nginx.conf.example` with `<LXC2_IP>` and `<SERVER_NAME>`, place it under `/etc/nginx/sites-available/companybrain`, and symlink into `sites-enabled`.
5. Test and reload Nginx:
   ```bash
   nginx -t && systemctl enable --now nginx && systemctl reload nginx
   ```
6. Verify HTTPS end-to-end from a technician workstation:
   - Web UI loads at `https://<LXC1_HOST>/`
   - API health responds at `https://<LXC1_HOST>/api/health`
   - Electron desktop client connects to `https://<LXC1_HOST>/api`

---

## 4. Reboot Persistence Check (Sprint 4)
Reboot LXC 3, LXC 2, and LXC 1 in order and confirm `postgresql`, `companybrain-api`, and `nginx` start automatically and serve data without manual intervention.
