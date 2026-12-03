# LXC 1 — Nginx Reverse Proxy & Static Web Frontend

**Owner:** Emil (Track A)

## Purpose
LXC 1 is the single client-facing entry point on Proxmox:
- Terminates **HTTPS (port 443)** and redirects port 80 -> 443.
- Serves the static React Web SPA (`client/dist/`) at `/`.
- Proxies `/api/*` requests to **LXC 2** (`http://<LXC2_IP>:8000/api/`).

## Setup Checklist (Sprint 3)
1. Install `nginx` and `openssl`.
2. Generate TLS cert & private key into `/etc/ssl/certs/companybrain.crt` and `/etc/ssl/private/companybrain.key` (keep private keys off Git).
3. Copy `nginx.conf.example` to `/etc/nginx/sites-available/companybrain`, replace `<SERVER_NAME>` and `<LXC2_IP>`, and symlink to `/etc/nginx/sites-enabled/`.
4. Deploy `client/dist/` contents into `/var/www/companybrain/`.
5. Run `nginx -t && systemctl enable --now nginx && systemctl reload nginx`.
