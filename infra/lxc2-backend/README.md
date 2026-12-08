# LXC 2 — FastAPI Backend & RAG Service (`harri-lamp-20` / `10.0.3.120`)

**Owner:** Emil (Infra / `systemd`, Task `CB-10`) & Neea (FastAPI / RAG code)

## Purpose
Runs the stateless Python 3.13 + FastAPI application on internal HTTP (`0.0.0.0:8000`), accepting proxied `/api/*` requests from **LXC 1 (`10.0.3.119`)** and querying PostgreSQL 17 on **LXC 3 (`10.0.3.121:5432`)**.

## Container Profile
- **Hostname / CTID:** `harri-lamp-20` (Proxmox CTID `320`)
- **Internal Bridge IP:** `10.0.3.120/24`
- **Upstream Caller:** LXC 1 Nginx (`10.0.3.119`) over internal HTTP (`8000/tcp`)
- **Downstream Database:** LXC 3 PostgreSQL 17 (`10.0.3.121:5432`)
- **Resources:** 512 MiB RAM, 3.9 GB disk (`apache2` and `mariadb` disabled; Uvicorn runs with `--workers 1` and trusts proxy headers only from `10.0.3.119,127.0.0.1`)

## Automated Setup & Redeploy (`setup-backend.sh`)
1. First-time provisioning on LXC 2 (read `DATABASE_URL` privately from LXC 3's `/root/.companybrain-db.env` — never commit secrets to Git):
   ```bash
   DATABASE_URL="postgresql://companybrain:<DB_PASSWORD>@10.0.3.121:5432/companybrain" \
     /opt/companybrain/infra/lxc2-backend/setup-backend.sh
   ```
2. Redeploying after new backend PRs merge to `main` (reuses the existing `/opt/companybrain/backend/.env`):
   ```bash
   /opt/companybrain/infra/lxc2-backend/setup-backend.sh
   ```

## Verification Commands
```bash
systemctl status companybrain-api --no-pager
systemctl is-enabled companybrain-api
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/api/docs
ss -tlnp
```
