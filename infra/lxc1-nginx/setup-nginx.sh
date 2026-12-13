#!/usr/bin/env bash
# Company Brain — LXC 1 Nginx Reverse Proxy & Static Web Host Provisioning Script
# Track A Owner: Emil (Task CB-15)
#
# Idempotently configures Nginx on LXC 1 (harri-lamp-19 / 10.0.3.119):
#   1. Disables unused pre-installed LAMP services (apache2, mariadb) to free port 80 & RAM.
#   2. Installs nginx, openssl, and curl.
#   3. Generates an internal self-signed TLS certificate if none exists (without overwriting existing certs).
#   4. Creates /var/www/companybrain (and writes a placeholder index.html only if empty).
#   5. Configures Nginx to serve the React SPA on ports 80 & 443 and reverse-proxy /api/ to LXC 2.
#   6. Validates syntax, enables/restarts nginx, and verifies /api/health over HTTP & HTTPS.
#
# Usage (as root on LXC 1):
#   LXC1_IP=10.0.3.119 LXC2_IP=10.0.3.120 ./infra/lxc1-nginx/setup-nginx.sh
#
# --- Suomenkielinen yleiskuvaus ---
# Tämä skripti asentaa ja konfiguroi LXC 1 -kontin (harri-lamp-19) toimimaan järjestelmän
# julkisena sisäänkäyntinä: Nginx tarjoilee staattisen React SPA -sovelluksen ja välittää
# /api/-pyynnöt sisäverkossa LXC 2:n FastAPI-palvelimelle.

# Keskeytetään suoritus heti virhetilanteessa tai tyhjistä muuttujista.
set -euo pipefail

# Konfiguroitavat IP-osoitteet ja sertifikaattipolut oletuksina Group 7 -ympäristölle.
LXC1_IP="${LXC1_IP:-10.0.3.119}"
LXC2_IP="${LXC2_IP:-10.0.3.120}"
WEB_ROOT="${WEB_ROOT:-/var/www/companybrain}"
CERT_FILE="${CERT_FILE:-/etc/ssl/certs/companybrain.crt}"
KEY_FILE="${KEY_FILE:-/etc/ssl/private/companybrain.key}"

# Nginxin, TLS-avainten ja /etc/nginx-tiedostojen hallinta vaatii root-oikeudet.
if [[ "${EUID}" -ne 0 ]]; then
    echo "Error: run this script as root on LXC 1." >&2
    exit 1
fi

echo "[1/6] Disabling unused pre-installed LAMP services (apache2, mariadb)..."
# Apache on pysäytettävä ja poistettava käytöstä ennen Nginxin käynnistystä, koska molemmat
# kuuntelevat portteja 80/443 ja kontissa on rajallinen 512 MiB muisti.
for svc in apache2 mariadb mysql; do
    if systemctl list-unit-files "${svc}.service" >/dev/null 2>&1; then
        systemctl disable --now "${svc}" >/dev/null 2>&1 || true
    fi
done

echo "[2/6] Installing nginx, openssl, and curl..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx openssl curl

echo "[3/6] Ensuring TLS certificate (${CERT_FILE}) and private key (${KEY_FILE}) exist..."
# Luodaan itseallekirjoitettu TLS-sertifikaatti vain jos sitä ei vielä ole, jotta
# uudelleenajot eivät vaihda käytössä olevaa sertifikaattia. SAN-kenttä sisältää sekä
# sisäisen IP:n että vamk.net-nimen modernien selainten ja clienttien vaatimusten mukaisesti.
mkdir -p "$(dirname "${CERT_FILE}")" "$(dirname "${KEY_FILE}")"
if [[ ! -f "${CERT_FILE}" || ! -f "${KEY_FILE}" ]]; then
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout "${KEY_FILE}" \
        -out "${CERT_FILE}" \
        -subj "/CN=harri-lamp-19/O=Ember Island IT Services" \
        -addext "subjectAltName=IP:${LXC1_IP},DNS:harri-lamp-19,DNS:vamk.net"
fi
# Yksityinen avain (chmod 600) pidetään vain rootin luettavana; Nginx lukee sen master-prosessissa.
chmod 600 "${KEY_FILE}"
chmod 644 "${CERT_FILE}"

echo "[4/6] Ensuring static web root (${WEB_ROOT}) exists..."
# Alustetaan hakemisto valmiiksi ja kirjoitetaan paikkamerkkisivu vain jos index.html puuttuu,
# jottei skripti ylikirjoita jo deployattua React-sovellusta. Omistajuus www-data-käyttäjälle.
mkdir -p "${WEB_ROOT}"
if [[ ! -f "${WEB_ROOT}/index.html" ]]; then
    cat > "${WEB_ROOT}/index.html" <<'HTML'
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <title>Company Brain — Ember Island IT Services</title>
  </head>
  <body>
    <h1>Company Brain</h1>
    <p>Nginx reverse proxy is live. Deploy client/dist via infra/lxc1-nginx/deploy-web.sh.</p>
  </body>
</html>
HTML
fi
chown -R www-data:www-data "${WEB_ROOT}"

echo "[5/6] Writing Nginx site configuration (/etc/nginx/sites-available/companybrain)..."
# Kirjoitetaan Nginxin sivustoasetus: portit 80 ja 443 molemmat aktiivisina (Proxmox NAT
# ohjaa julkisen portin 33019 kontin porttiin 80), 120s aikakatkaisu RAG-LLM-kutsuille
# sekä SPA-reitityksen fallback index.html-tiedostoon.
cat > /etc/nginx/sites-available/companybrain <<EOF
# Managed by Company Brain setup-nginx.sh (CB-15)
server {
    listen 80 default_server;
    listen 443 ssl default_server;
    http2 on;

    server_name _;

    ssl_certificate     ${CERT_FILE};
    ssl_certificate_key ${KEY_FILE};
    ssl_protocols       TLSv1.2 TLSv1.3;

    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    client_max_body_size 20m;

    root ${WEB_ROOT};
    index index.html;

    location /api/ {
        proxy_pass http://${LXC2_IP}:8000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 120s;
    }

    location /assets/ {
        expires 7d;
        add_header Cache-Control "public, immutable";
        try_files \$uri =404;
    }

    location / {
        try_files \$uri \$uri/ /index.html;
    }
}
EOF

# Kytketään Company Brain -konfiguraatio käyttöön ja poistetaan Nginxin oletussivu.
ln -sfn /etc/nginx/sites-available/companybrain /etc/nginx/sites-enabled/companybrain
rm -f /etc/nginx/sites-enabled/default

echo "[6/6] Validating Nginx config, restarting service, and checking /api/health..."
# Testataan konfiguraation syntaksi (nginx -t) ennen palvelun uudelleenkäynnistystä,
# jotta viallinen asetus ei kaada toimivaa proxy-palvelinta, ja varmistetaan yhteys LXC 2:een.
nginx -t
systemctl enable nginx
systemctl restart nginx

echo "HTTP proxy check:  $(curl -fsS http://127.0.0.1/api/health)"
echo "HTTPS proxy check: $(curl -fsSk https://127.0.0.1/api/health)"
echo "LXC 1 Nginx setup complete."
