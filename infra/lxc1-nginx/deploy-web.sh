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
# ==============================================================================
# SUOMENKIELINEN SELITYS — Web-käyttöliittymän kääntö ja vienti LXC 1 -konttiin
# ==============================================================================
# Mitä tämä skripti tekee?
#   Ajetaan omalla tietokoneella (Mac/Linux):
#     1) Kääntää React/TypeScript-koodista valmiit staattiset HTML/CSS/JS-tiedostot.
#     2) Pakkaa ne yhteen .tar.gz-pakettiin.
#     3) Kopioi paketin SSH:lla LXC 1 -konttiin ja purkaa sen Nginxin web-kansioon.
#
# Mihin osaan kokonaisuutta tämä liittyy?
#   Päivittää julkisen web-version osoitteeseen http://vamk.net:33019/.
#
# Miksi näin on tehty (eikä esim. käännetty suoraan LXC 1:llä)?
#   LXC 1 -kontissa on vain 512 MiB muistia — Node.js/Vite-kääntö veisi enemmän
#   muistia ja kovalevyä kuin kontissa on varaa. Kun kääntö tehdään omalla koneella,
#   LXC 1 tarvitsee pelkän kevyen Nginxin (~30 MiB RAM), eikä Nodea asenneta lainkaan.
# ==============================================================================

# Keskeytä heti jos jokin komento tai muuttuja epäonnistuu.
set -euo pipefail

# Selvitetään kansion sijainti suhteessa tähän skriptiin, jotta komento toimii
# riippumatta siitä mistä kansiosta sen käynnistät.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CLIENT_DIR="${REPO_ROOT}/client"

# Oletuskohde: Proxmox LXC 1 SSH-portti 23019.
LXC1_SSH_HOST="${LXC1_SSH_HOST:-root@vamk.net}"
LXC1_SSH_PORT="${LXC1_SSH_PORT:-23019}"
WEB_ROOT="${WEB_ROOT:-/var/www/companybrain}"

# Luodaan väliaikainen pakettitiedosto ja varmistetaan `trap cleanup EXIT` -säännöllä,
# että väliaikaistiedosto poistetaan koneelta aina lopuksi (myös jos siirto keskeytyy).
TMP_ARCHIVE="$(mktemp /tmp/companybrain-web-XXXXXX.tar.gz)"
cleanup() {
    rm -f "${TMP_ARCHIVE}"
}
trap cleanup EXIT

echo "[1/3] Building static Web SPA in ${CLIENT_DIR} (VITE_API_BASE_URL=/api)..."
# - `VITE_API_BASE_URL=/api` kertoo Reactille, että API löytyy samalta palvelimelta
#   polusta `/api` (jonka Nginx ohjaa LXC 2:lle) eikä osoitteesta localhost:8000.
# - `ELECTRON_SKIP_BINARY_DOWNLOAD=1` jättää raskaan Electron-työpöytämoottorin
#   lataamatta silloin kun käännetään pelkkää selainversiota.
(
    cd "${CLIENT_DIR}"
    if [[ ! -d node_modules ]]; then
        ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm ci
    fi
    VITE_API_BASE_URL=/api npm run build:web
)

echo "[2/3] Packaging ${CLIENT_DIR}/dist..."
# TÄRKEÄ MAC-JIPPO:
#   macOS lisää oletuksena tar-paketteihin piilotiedostoja (`._*`), jotka sisältävät
#   Macin omia metatietoja ja sotkevat Linuxin hakemistoja.
#   `COPYFILE_DISABLE=1` ja `--no-xattrs` estävät tämän siististi.
COPYFILE_DISABLE=1 tar --no-xattrs -czf "${TMP_ARCHIVE}" -C "${CLIENT_DIR}/dist" .

echo "[3/3] Uploading and extracting into ${LXC1_SSH_HOST}:${WEB_ROOT} (port ${LXC1_SSH_PORT})..."
# 1) `scp` kopioi paketin LXC 1:lle.
# 2) `ssh` poistaa ensin vanhat käännetyt tiedostot (`find ... -delete`), purkaa uudet
#    tilalle, antaa omistajuuden `www-data`-käyttäjälle (jotta Nginx saa lukea ne)
#    ja poistaa paketin. Vanhat poistetaan siksi, ettei vanhoja JS-versioita jää roikkumaan.
scp -P "${LXC1_SSH_PORT}" "${TMP_ARCHIVE}" "${LXC1_SSH_HOST}:/tmp/cb-web-dist.tar.gz"
ssh -p "${LXC1_SSH_PORT}" "${LXC1_SSH_HOST}" \
    "set -euo pipefail && mkdir -p '${WEB_ROOT}' && find '${WEB_ROOT}' -mindepth 1 -delete && tar xzf /tmp/cb-web-dist.tar.gz -C '${WEB_ROOT}' && chown -R www-data:www-data '${WEB_ROOT}' && rm -f /tmp/cb-web-dist.tar.gz"

echo "Web SPA deployed successfully to ${WEB_ROOT} on ${LXC1_SSH_HOST}."
