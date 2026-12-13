#!/usr/bin/env bash
# Company Brain — Build & Deploy Static Web Frontend to LXC 1 (Nginx)
# Track A Owner: Emil (Task CB-15)
#
# Runs on a developer workstation to build client/dist/ with VITE_API_BASE_URL=/api
# and deploy the static bundle cleanly into /var/www/companybrain on LXC 1.
#
# Usage:
#   ./infra/lxc1-nginx/deploy-web.sh
#   LXC1_SSH_HOST=root@vamk.net LXC1_SSH_PORT=23019 ./infra/lxc1-nginx/deploy-web.sh
#
# --- Suomenkielinen yleiskuvaus ---
# Tämä skripti kääntää React-web-sovelluksen kehittäjän työasemalla ja siirtää valmiin
# staattisen paketin LXC 1 -konttiin. Node.js/Vite-kääntöä ei ajeta LXC 1:llä siksi,
# että 512 MiB muistiraja riittäisi huonosti npm build -prosessille ja näin kontissa ei tarvita Nodea.

set -euo pipefail

# Paikannetaan repon juuri suhteessa skriptin sijaintiin, jotta ajo onnistuu mistä tahansa hakemistosta.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CLIENT_DIR="${REPO_ROOT}/client"

LXC1_SSH_HOST="${LXC1_SSH_HOST:-root@vamk.net}"
LXC1_SSH_PORT="${LXC1_SSH_PORT:-23019}"
WEB_ROOT="${WEB_ROOT:-/var/www/companybrain}"

# Luodaan väliaikainen arkistotiedosto ja varmistetaan trap EXIT -siivouksella, että se
# poistetaan automaattisesti myös virhetilanteissa.
TMP_ARCHIVE="$(mktemp /tmp/companybrain-web-XXXXXX.tar.gz)"
cleanup() {
    rm -f "${TMP_ARCHIVE}"
}
trap cleanup EXIT

echo "[1/3] Building static Web SPA in ${CLIENT_DIR} (VITE_API_BASE_URL=/api)..."
# VITE_API_BASE_URL=/api pakottaa web-sovelluksen kutsumaan saman domainin /api/-polkua
# (jonka Nginx ohjaa LXC 2:een) kovakoodatun localhost:8000-osoitteen sijaan.
# ELECTRON_SKIP_BINARY_DOWNLOAD=1 ohittaa ison Electron-binäärin latauksen web-buildissä.
(
    cd "${CLIENT_DIR}"
    if [[ ! -d node_modules ]]; then
        ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm ci
    fi
    VITE_API_BASE_URL=/api npm run build:web
)

echo "[2/3] Packaging ${CLIENT_DIR}/dist..."
# COPYFILE_DISABLE=1 ja --no-xattrs estävät macOS:ää lisäämästä pakettiin AppleDouble (._*)
# -metatiedostoja, jotka roskaisisivat Linux-palvelimen /var/www/companybrain-hakemistoa.
COPYFILE_DISABLE=1 tar --no-xattrs -czf "${TMP_ARCHIVE}" -C "${CLIENT_DIR}/dist" .

echo "[3/3] Uploading and extracting into ${LXC1_SSH_HOST}:${WEB_ROOT} (port ${LXC1_SSH_PORT})..."
# Siirretään paketti SSH:lla, tyhjennetään vanhat käännetyt tiedostot ennen purkua ettei
# vanhoja asset-tiedostoja jää roikkumaan, ja asetetaan www-data-omistajuus Nginxille.
scp -P "${LXC1_SSH_PORT}" "${TMP_ARCHIVE}" "${LXC1_SSH_HOST}:/tmp/cb-web-dist.tar.gz"
ssh -p "${LXC1_SSH_PORT}" "${LXC1_SSH_HOST}" \
    "set -euo pipefail && mkdir -p '${WEB_ROOT}' && find '${WEB_ROOT}' -mindepth 1 -delete && tar xzf /tmp/cb-web-dist.tar.gz -C '${WEB_ROOT}' && chown -R www-data:www-data '${WEB_ROOT}' && rm -f /tmp/cb-web-dist.tar.gz"

echo "Web SPA deployed successfully to ${WEB_ROOT} on ${LXC1_SSH_HOST}."
