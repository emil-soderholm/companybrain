#!/usr/bin/env bash
# Company Brain — LXC 2 FastAPI Backend Provisioning & Redeploy Script
# Track A Owner: Emil (Task CB-10)
#
# Idempotently provisions or updates the FastAPI backend on LXC 2 (harri-lamp-20 / 10.0.3.120):
#   1. Disables unused pre-installed LAMP services (apache2, mariadb) to free RAM (512 MiB container).
#   2. Installs git, curl, python3-venv, and postgresql-client.
#   3. Creates system user 'companybrain' and clones/pulls the GitHub repo into /opt/companybrain.
#   4. Creates/updates Python virtualenv at /opt/companybrain/backend/.venv and installs requirements.txt.
#   5. Creates/updates /opt/companybrain/backend/.env (chmod 600, owned by companybrain) when DATABASE_URL is supplied.
#   6. Installs and enables companybrain-api.service (systemd) and verifies /api/health.
#
# First-time provisioning usage (as root on LXC 2):
#   DATABASE_URL="postgresql://companybrain:<DB_PASSWORD>@10.0.3.121:5432/companybrain" \
#   ./infra/lxc2-backend/setup-backend.sh
#
# Subsequent code deploys (reuses existing /opt/companybrain/backend/.env):
#   /opt/companybrain/infra/lxc2-backend/setup-backend.sh
#
# --- Suomenkielinen yleiskuvaus ---
# Tämä skripti asentaa ja päivittää FastAPI-taustapalvelun LXC 2 -konttiin (harri-lamp-20).
# Kun DATABASE_URL jätetään antamatta päivitysajossa, skripti säilyttää olemassa olevan .env-tiedoston,
# hakee uusimman koodin GitHubista, päivittää Python-riippuvuudet ja käynnistää palvelun uudelleen.

# Keskeytetään suoritus välittömästi virhetilanteissa tai määrittelemättömistä muuttujista.
set -euo pipefail

# Konfiguroitavat oletusarvot: API pyörii omalla eristetyllä system-tunnuksellaan hakemistossa /opt/companybrain.
APP_USER="${APP_USER:-companybrain}"
APP_DIR="${APP_DIR:-/opt/companybrain}"
REPO_URL="${REPO_URL:-https://github.com/emil-soderholm/companybrain.git}"
GIT_BRANCH="${GIT_BRANCH:-main}"
SERVICE_FILE="${SERVICE_FILE:-}"
DATABASE_URL="${DATABASE_URL:-}"
# CORS-oletuslistaan kuuluu sekä julkinen Nginx-NAT-osoite että paikallinen Vite-kehityspalvelin.
CORS_ORIGINS="${CORS_ORIGINS:-http://vamk.net:33019,https://vamk.net:33019,http://10.0.3.119,http://localhost:5173}"
LLM_PROVIDER="${LLM_PROVIDER:-ollama}"
OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"
OLLAMA_MODEL="${OLLAMA_MODEL:-llama3.2}"
LLM_API_KEY="${LLM_API_KEY:-}"

# Käyttäjän luonti, apt-paketit ja systemd-yksikön asennus vaativat root-oikeudet.
if [[ "${EUID}" -ne 0 ]]; then
    echo "Error: run this script as root on LXC 2." >&2
    exit 1
fi

echo "[1/7] Disabling unused pre-installed LAMP services (apache2, mariadb)..."
# Poistetaan konttipohjan mukana tulleet Apache ja MariaDB käytöstä, jotta kaikki 512 MiB
# keskusmuistista jäävät Python/Uvicorn-prosessille eikä ylimääräisiä portteja jää auki.
for svc in apache2 mariadb mysql; do
    if systemctl list-unit-files "${svc}.service" >/dev/null 2>&1; then
        systemctl disable --now "${svc}" >/dev/null 2>&1 || true
    fi
done

echo "[2/7] Installing system packages (git, curl, python3-venv, postgresql-client)..."
# python3-venv tarvitaan eristetylle virtuaaliympäristölle (Debian 13 estää järjestelmälaajuisen pip-asennuksen),
# ja curl tarvitaan lopussa tehtävään paikalliseen /api/health-tarkistukseen.
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git curl python3-venv postgresql-client

echo "[3/7] Ensuring system user '${APP_USER}' exists..."
# Sovellusta ei koskaan ajeta root-käyttäjänä tietoturvasyistä (vähimmän oikeuden periaate);
# /usr/sbin/nologin estää interaktiivisen kirjautumisen palvelutunnuksella.
if ! id -u "${APP_USER}" >/dev/null 2>&1; then
    useradd --system --home-dir "${APP_DIR}" --shell /usr/sbin/nologin "${APP_USER}"
fi

echo "[4/7] Syncing repository (${REPO_URL} @ ${GIT_BRANCH}) into ${APP_DIR}..."
# Hakemiston omistajuus annetaan companybrain-käyttäjälle ja git-komennot ajetaan sen oikeuksilla,
# jotta uudet tiedostot eivät saa root-omistajuutta mikä rikkoisi tulevat git pull -ajot.
mkdir -p "${APP_DIR}"
chown "${APP_USER}:${APP_USER}" "${APP_DIR}"

if [[ ! -d "${APP_DIR}/.git" ]]; then
    su -s /bin/bash "${APP_USER}" -c "git clone --branch '${GIT_BRANCH}' '${REPO_URL}' '${APP_DIR}'"
else
    su -s /bin/bash "${APP_USER}" -c "git -C '${APP_DIR}' fetch origin && git -C '${APP_DIR}' checkout '${GIT_BRANCH}' && git -C '${APP_DIR}' pull --ff-only origin '${GIT_BRANCH}'"
fi

BACKEND_DIR="${APP_DIR}/backend"
VENV_DIR="${BACKEND_DIR}/.venv"

echo "[5/7] Creating/updating Python virtual environment at ${VENV_DIR}..."
# Erillinen virtuaaliympäristö pitää sovelluksen paketit (FastAPI, psycopg, pydantic) erillään
# käyttöjärjestelmän Python-paketeista ja varmistaa täsmälliset versiot requirements.txt:stä.
if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    su -s /bin/bash "${APP_USER}" -c "python3 -m venv '${VENV_DIR}'"
fi
su -s /bin/bash "${APP_USER}" -c "'${VENV_DIR}/bin/pip' install -q --upgrade pip && '${VENV_DIR}/bin/pip' install -q -r '${BACKEND_DIR}/requirements.txt'"

echo "[6/7] Ensuring ${BACKEND_DIR}/.env is present and restricted (chmod 600)..."
# .env sisältää tietokannan salasanan ja mahdollisen LLM-avaimen. Jos DATABASE_URL annetaan,
# kirjoitetaan uusi .env tiukalla umask 077 / chmod 600 -suojauksella; muuten säilytetään
# olemassa oleva tuotanto-.env koskemattomana päivitysajojen yli.
ENV_FILE="${BACKEND_DIR}/.env"
if [[ -n "${DATABASE_URL}" ]]; then
    umask 077
    cat > "${ENV_FILE}" <<EOF
DATABASE_URL=${DATABASE_URL}
SAMPLE_DATA_DIR=../data
CORS_ORIGINS=${CORS_ORIGINS}
LLM_PROVIDER=${LLM_PROVIDER}
OLLAMA_BASE_URL=${OLLAMA_BASE_URL}
OLLAMA_MODEL=${OLLAMA_MODEL}
LLM_API_KEY=${LLM_API_KEY}
EOF
    chown "${APP_USER}:${APP_USER}" "${ENV_FILE}"
    chmod 600 "${ENV_FILE}"
elif [[ ! -f "${ENV_FILE}" ]]; then
    echo "Error: ${ENV_FILE} does not exist and DATABASE_URL was not provided." >&2
    exit 1
fi

echo "[7/7] Installing and starting companybrain-api.service..."
# Kopioidaan systemd-palveluyksikkö, ladataan systemd uudelleen, kytketään palvelu
# käynnistymään automaattisesti boottauksessa ja käynnistetään Uvicorn uudelleen.
SERVICE_SRC="${SERVICE_FILE:-${APP_DIR}/infra/lxc2-backend/companybrain-api.service}"
if [[ ! -f "${SERVICE_SRC}" ]]; then
    echo "Error: systemd unit not found at ${SERVICE_SRC}" >&2
    exit 1
fi
cp "${SERVICE_SRC}" /etc/systemd/system/companybrain-api.service
chmod 644 /etc/systemd/system/companybrain-api.service
systemctl daemon-reload
systemctl enable companybrain-api
systemctl restart companybrain-api

# Odotetaan enintään 15 sekuntia että FastAPI ja PostgreSQL-yhteys vastaavat 200 OK;
# jos käynnistys epäonnistuu, tulostetaan 30 viimeistä lokiriviä vianmääritystä varten.
for _ in $(seq 1 15); do
    if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
        echo "Health check OK: $(curl -fsS http://127.0.0.1:8000/api/health)"
        echo "LXC 2 FastAPI backend setup complete."
        exit 0
    fi
    sleep 1
done

echo "Error: companybrain-api did not become healthy on http://127.0.0.1:8000/api/health" >&2
journalctl -u companybrain-api -n 30 --no-pager >&2 || true
exit 1
