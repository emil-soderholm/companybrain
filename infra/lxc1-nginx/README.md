# LXC 1 — Nginx Reverse Proxy & Static Web Frontend (`harri-lamp-19` / `10.0.3.119`)

**Owner:** Emil (Track A — Task `CB-15`)

## Purpose
LXC 1 is the single client-facing entry point on Proxmox:
- Serves the static React Web SPA (`/var/www/companybrain`) on **port 80** (reachable externally via `http://vamk.net:33019/`) and **port 443** (internal HTTPS with a generated self-signed certificate).
- Reverse-proxies `/api/*` requests to **LXC 2 (`http://10.0.3.120:8000/api/`)**.

> **Why port 80 does not 301-redirect to 443:** Proxmox NAT maps external `http://vamk.net:33019` directly to container port `80` over HTTP; redirecting `80 -> https://$host` would drop `:33019` and break external browser access.

## Container Profile
- **Hostname / CTID:** `harri-lamp-19` (Proxmox CTID `319`)
- **Internal Bridge IP:** `10.0.3.119/24`
- **External Web Entry:** `http://vamk.net:33019/`
- **Downstream API:** LXC 2 (`10.0.3.120:8000`)
- **Resources:** 512 MiB RAM, 3.9 GB disk (pre-installed `apache2` and `mariadb` are disabled so Nginx owns port `80`)

## Automated Setup & Web Redeploy
1. Provision Nginx and internal TLS on LXC 1:
   ```bash
   LXC1_IP=10.0.3.119 LXC2_IP=10.0.3.120 ./infra/lxc1-nginx/setup-nginx.sh
   ```
2. Build `client/dist/` locally and deploy it to LXC 1 whenever frontend changes merge to `main`:
   ```bash
   ./infra/lxc1-nginx/deploy-web.sh
   ```

## Verification Commands
```bash
nginx -t
systemctl status nginx --no-pager
systemctl is-enabled nginx
curl -fsS http://127.0.0.1/api/health
curl -fsSk https://127.0.0.1/api/health
curl -fsS http://vamk.net:33019/api/health
```
