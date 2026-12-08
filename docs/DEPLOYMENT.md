# Company Brain — Proxmox Deployment Runbook

> **Status:** Active runbook (Track A — Emil). LXC 3 (`harri-lamp-21` / `10.0.3.121`) and LXC 2 (`harri-lamp-20` / `10.0.3.120`) are provisioned and verified; LXC 1 follows in `CB-15`.

## Prerequisites
- Three Debian 13 (trixie) LXC containers provisioned for Group 7 on internal subnet `10.0.3.0/24` (512 MiB RAM, 3.9 GB disk each):
  - **LXC 1 (`harri-lamp-19`, `10.0.3.119`)**: Nginx Reverse Proxy + Static Web SPA
  - **LXC 2 (`harri-lamp-20`, `10.0.3.120`)**: Python 3.13 + FastAPI Backend & RAG Service
  - **LXC 3 (`harri-lamp-21`, `10.0.3.121`)**: PostgreSQL 17 Data Service
- Never commit SSH passwords or PostgreSQL credentials to Git; keep container secrets in root-only `.env` files (`chmod 600`).

---

## 1. LXC 3 — PostgreSQL 17 (`harri-lamp-21`, `10.0.3.121`)
1. Deploy `infra/lxc3-postgres/setup-postgres.sh`, `backend/sql/schema.sql`, `backend/scripts/seed_data.py`, and `data/` to `/opt/companybrain` on LXC 3.
2. Generate and store a strong database password in `/root/.companybrain-db.env` (`chmod 600`):
   ```bash
   umask 077
   DB_PW="$(openssl rand -hex 12)"
   cat > /root/.companybrain-db.env <<EOF
   DB_PASSWORD=${DB_PW}
   DATABASE_URL=postgresql://companybrain:${DB_PW}@10.0.3.121:5432/companybrain
   EOF
   ```
3. Run the idempotent provisioning script (disables pre-installed `apache2`/`mariadb`, installs PostgreSQL 17, tunes for 512 MiB RAM, binds `listen_addresses = 'localhost,10.0.3.121'`, restricts `pg_hba.conf` to `10.0.3.120/32` with `scram-sha-256`, creates `companybrain` role/DB, and applies `schema.sql`):
   ```bash
   set -a && source /root/.companybrain-db.env && set +a
   LXC3_IP=10.0.3.121 LXC2_IP=10.0.3.120 \
     SCHEMA_FILE=/opt/companybrain/backend/sql/schema.sql \
     /opt/companybrain/infra/lxc3-postgres/setup-postgres.sh
   ```
4. Create a lightweight seeder virtualenv on LXC 3 and seed the sample dataset:
   ```bash
   apt-get install -y python3-venv
   python3 -m venv /opt/companybrain/seed-venv
   /opt/companybrain/seed-venv/bin/pip install "psycopg[binary]" pypdf python-frontmatter python-dotenv
   /opt/companybrain/seed-venv/bin/python /opt/companybrain/backend/scripts/seed_data.py \
     --data-dir /opt/companybrain/data \
     --database-url "postgresql://companybrain:${DB_PASSWORD}@127.0.0.1:5432/companybrain"
   ```
5. Verify isolation & connectivity:
   - On LXC 3: `ss -tlnp` shows `5432` bound only to `127.0.0.1` and `10.0.3.121`.
   - From LXC 2 (`10.0.3.120`): `psql "postgresql://companybrain:<DB_PASSWORD>@10.0.3.121:5432/companybrain" -c "SELECT COUNT(*) FROM customers;"` returns `3`.
   - From LXC 1 (`10.0.3.119`): PostgreSQL rejects the connection (`no pg_hba.conf entry for host "10.0.3.119"`).

---

## 2. LXC 2 — FastAPI Backend (`harri-lamp-20`, `10.0.3.120`)
1. Copy `infra/lxc2-backend/setup-backend.sh` (or clone the repo) onto LXC 2 and run it once with LXC 3's `DATABASE_URL` (stored privately in `/root/.companybrain-db.env` on LXC 3):
   ```bash
   DATABASE_URL="postgresql://companybrain:<DB_PASSWORD>@10.0.3.121:5432/companybrain" \
     /opt/companybrain/infra/lxc2-backend/setup-backend.sh
   ```
   This script disables pre-installed `apache2`/`mariadb`, creates the `companybrain` system user, clones `main` into `/opt/companybrain`, installs `backend/requirements.txt` into `/opt/companybrain/backend/.venv`, writes `/opt/companybrain/backend/.env` (`chmod 600`), installs `companybrain-api.service` (`--workers 1 --proxy-headers --forwarded-allow-ips=10.0.3.119,127.0.0.1`), and enables + starts the service.
2. To redeploy whenever new backend PRs merge to `main` (reuses existing `.env`):
   ```bash
   /opt/companybrain/infra/lxc2-backend/setup-backend.sh
   ```
3. Verify locally on LXC 2 and from LXC 1 (`10.0.3.119`):
   - On LXC 2: `curl -fsS http://127.0.0.1:8000/api/health` returns `{"status":"ok","service":"companybrain-api"}`.
   - From LXC 1 (`10.0.3.119`): `curl -fsS http://10.0.3.120:8000/api/health` returns `{"status":"ok","service":"companybrain-api"}`.
   - Verify LXC 2's `.venv` + `app.config.get_settings()` queries `10.0.3.121:5432` cleanly as user `companybrain`.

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
