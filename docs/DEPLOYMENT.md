# Company Brain — Proxmox Deployment Runbook

> **Status:** Active runbook (Track A — Emil). All three Proxmox containers — LXC 3 (`10.0.3.121`), LXC 2 (`10.0.3.120`), and LXC 1 (`10.0.3.119`) — are provisioned and verified end-to-end.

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

## 3. LXC 1 — Nginx Reverse Proxy & Web UI (`harri-lamp-19`, `10.0.3.119`)
1. Run `infra/lxc1-nginx/setup-nginx.sh` as `root` on LXC 1:
   ```bash
   LXC1_IP=10.0.3.119 LXC2_IP=10.0.3.120 ./infra/lxc1-nginx/setup-nginx.sh
   ```
   This disables pre-installed `apache2`/`mariadb` (freeing port `80` and RAM), installs `nginx` and `openssl`, generates a self-signed TLS certificate at `/etc/ssl/certs/companybrain.crt` (with SANs for `10.0.3.119`, `harri-lamp-19`, and `vamk.net`), configures `/etc/nginx/sites-available/companybrain` to serve ports `80` & `443` and reverse-proxy `/api/` to `http://10.0.3.120:8000/api/`, and verifies `nginx -t`.
2. Build and deploy the static React Web SPA (`client/dist`) from your workstation whenever frontend updates merge to `main`:
   ```bash
   ./infra/lxc1-nginx/deploy-web.sh
   ```
3. Verify end-to-end from a technician workstation:
   - Web UI loads at `http://vamk.net:33019/`
   - API health responds via Nginx proxy at `http://vamk.net:33019/api/health`
   - FastAPI Swagger UI loads at `http://vamk.net:33019/api/docs`
   - Internal HTTPS responds on LXC 1 (`curl -fsSk https://10.0.3.119/api/health`)

---

## 4. Reboot Persistence Check (Sprint 4)
Reboot LXC 3, LXC 2, and LXC 1 in order and confirm `postgresql`, `companybrain-api`, and `nginx` start automatically and serve data without manual intervention.
