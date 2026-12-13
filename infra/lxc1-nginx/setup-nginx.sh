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
# ==============================================================================
# SUOMENKIELINEN SELITYS — LXC 1: Nginx-portinvartijan ja Web-palvelimen asennus
# ==============================================================================
# Mitä tämä skripti tekee?
#   Asentaa ja säätää Nginx-palvelimen Proxmox LXC 1 -konttiin (harri-lamp-19,
#   IP 10.0.3.119). Nginx on ainoa kontti, johon käyttäjän selain ottaa yhteyttä:
#     1) Se näyttää selainkäyttöliittymän (HTML/CSS/JS) kansiosta /var/www/companybrain.
#     2) Se ohjaa kaikki `/api/`-kutsut salassa taustalla LXC 2:n FastAPI-palveluun.
#
# Mihin osaan kokonaisuutta tämä liittyy?
#   Client (Selain) -> [LXC 1: tämä Nginx] -> LXC 2 (FastAPI) -> LXC 3 (PostgreSQL).
#
# Miksi näin on tehty?
#   - Apache sammutetaan, jotta Nginx saa portit 80 & 443 ja RAM säästyy (512 MiB).
#   - Sama portti 80 pidetään auki ilman pakotettua HTTPS-ohjausta, koska Proxmoxin
#     ulkoinen osoite http://vamk.net:33019/ ohjataan suoraan kontin porttiin 80.
#   - Itseallekirjoitettu TLS-sertifikaatti mahdollistaa myös salatun HTTPS:n (443) sisäverkossa.
# ==============================================================================

# Pysäytä skripti heti virheeseen (-e), tuntemattomaan muuttujaan (-u) tai putkivirheeseen (-o pipefail).
set -euo pipefail

# IP-osoitteet ja tiedostopolut oletuksina Group 7 -kontin asetuksilla.
LXC1_IP="${LXC1_IP:-10.0.3.119}"
LXC2_IP="${LXC2_IP:-10.0.3.120}"
WEB_ROOT="${WEB_ROOT:-/var/www/companybrain}"
CERT_FILE="${CERT_FILE:-/etc/ssl/certs/companybrain.crt}"
KEY_FILE="${KEY_FILE:-/etc/ssl/private/companybrain.key}"

# /etc/nginx- ja /etc/ssl-kansioiden muokkaus vaatii root-oikeudet.
if [[ "${EUID}" -ne 0 ]]; then
    echo "Error: run this script as root on LXC 1." >&2
    exit 1
fi

echo "[1/6] Disabling unused pre-installed LAMP services (apache2, mariadb)..."
# Kontissa on valmiina Apache ja MariaDB. Apache on pakko sammuttaa ennen Nginxiä,
# koska kaksi eri web-palvelinta ei voi kuunnella samaa porttia 80 yhtä aikaa —
# ja samalla vapautuu arvokasta keskusmuistia 512 MiB rajoituksen vuoksi.
for svc in apache2 mariadb mysql; do
    if systemctl list-unit-files "${svc}.service" >/dev/null 2>&1; then
        systemctl disable --now "${svc}" >/dev/null 2>&1 || true
    fi
done

echo "[2/6] Installing nginx, openssl, and curl..."
# Asennetaan Nginx (web-palvelin), OpenSSL (TLS-sertifikaatin luonti) ja curl (terveystarkistus).
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx openssl curl

echo "[3/6] Ensuring TLS certificate (${CERT_FILE}) and private key (${KEY_FILE}) exist..."
# Luodaan itseallekirjoitettu HTTPS-sertifikaatti vain jos tiedostoja ei vielä ole
# (jottei olemassa oleva sertifikaatti vaihdu joka ajolla).
# `subjectAltName` (SAN) listaa kaikki osoitteet (10.0.3.119, harri-lamp-19, vamk.net),
# jotta modernit selaimet ja työkalut hyväksyvät sertifikaatin osoitteen puolesta.
mkdir -p "$(dirname "${CERT_FILE}")" "$(dirname "${KEY_FILE}")"
if [[ ! -f "${CERT_FILE}" || ! -f "${KEY_FILE}" ]]; then
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout "${KEY_FILE}" \
        -out "${CERT_FILE}" \
        -subj "/CN=harri-lamp-19/O=Ember Island IT Services" \
        -addext "subjectAltName=IP:${LXC1_IP},DNS:harri-lamp-19,DNS:vamk.net"
fi
# Yksityinen salausavain (chmod 600) saa olla vain rootin luettavissa; julkinen sertifikaatti (644) kaikille.
chmod 600 "${KEY_FILE}"
chmod 644 "${CERT_FILE}"

echo "[4/6] Ensuring static web root (${WEB_ROOT}) exists..."
# Tehdään kansio käännetylle React-sovellukselle (/var/www/companybrain).
# Kirjoitetaan tilapäinen "Nginx on elossa" -sivu VAIN jos oikeaa index.html-tiedostoa
# ei vielä ole — näin skriptin uudelleenajo ei koskaan tuhoa jo deployattua sovellusta.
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
# Kirjoitetaan Nginxin varsinainen reitityssääntö tiedostoon /etc/nginx/sites-available/companybrain.
# Yksityiskohtaiset selitykset jokaiselle lohkolle löytyvät mallitiedostosta nginx.conf.example!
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

# Kytketään oma sivustomme päälle symlinkillä (sites-available -> sites-enabled)
# ja poistetaan Nginxin vakio "Welcome to nginx" -sivu tieltä pois.
ln -sfn /etc/nginx/sites-available/companybrain /etc/nginx/sites-enabled/companybrain
rm -f /etc/nginx/sites-enabled/default

echo "[6/6] Validating Nginx config, restarting service, and checking /api/health..."
# `nginx -t` tarkistaa syntaksivirheet ENNEN uudelleenkäynnistystä, jottei kirjoitusvirhe
# kaada toimivaa palvelinta. Lopuksi testataan, että LXC 1 -> LXC 2 -yhteys toimii
# sekä salaamattomana (portti 80 / NAT) että salattuna (-k ohittaa itseallekirjoituksen tarkistuksen).
nginx -t
systemctl enable nginx
systemctl restart nginx

echo "HTTP proxy check:  $(curl -fsS http://127.0.0.1/api/health)"
echo "HTTPS proxy check: $(curl -fsSk https://127.0.0.1/api/health)"
echo "LXC 1 Nginx setup complete."
