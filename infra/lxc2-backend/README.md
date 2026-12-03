# LXC 2 — Backend API & RAG Service

**Owner:** Emil (Infra/systemd) & Neea (FastAPI/RAG code)

## Purpose
Runs the stateless Python FastAPI application on internal HTTP (`0.0.0.0:8000`), receiving proxied traffic from LXC 1 and querying PostgreSQL on LXC 3.

## Setup Checklist (Sprint 2)
1. Create system user `companybrain` and clone/deploy repository to `/opt/companybrain`.
2. Create Python 3.12 virtualenv at `/opt/companybrain/backend/.venv` and install `requirements.txt`.
3. Create `/opt/companybrain/backend/.env` from `.env.example` pointing `DATABASE_URL` to LXC 3 (`<LXC3_IP>:5432`).
4. Copy `companybrain-api.service` to `/etc/systemd/system/companybrain-api.service`.
5. Run `systemctl daemon-reload && systemctl enable --now companybrain-api`.
6. Verify locally: `curl http://localhost:8000/api/health`.
