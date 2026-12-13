#!/usr/bin/env bash
# Company Brain — LXC 3 PostgreSQL Provisioning Script (Debian 13 / PostgreSQL 17)
# Track A Owner: Emil (Task CB-09)
#
# Idempotently configures PostgreSQL on LXC 3 (harri-lamp-21 / 10.0.3.121):
#   1. Disables unused pre-installed LAMP services (apache2, mariadb) to free RAM.
#   2. Installs PostgreSQL from Debian apt repositories.
#   3. Applies 512 MiB container memory tuning and binds listen_addresses to loopback + LXC 3 IP.
#   4. Locks pg_hba.conf so only LXC 2 (10.0.3.120/32) can connect over the network (SCRAM-SHA-256).
#   5. Creates/updates the companybrain role and database.
#   6. Optionally applies SCHEMA_FILE as the companybrain role.
#
# Usage:
#   DB_PASSWORD="<strong-password>" \
#   LXC3_IP="10.0.3.121" \
#   LXC2_IP="10.0.3.120" \
#   SCHEMA_FILE="/opt/companybrain/backend/sql/schema.sql" \
#   ./infra/lxc3-postgres/setup-postgres.sh
#
# --- Suomenkielinen yleiskuvaus ---
# Tämä komentotulkkiskripti asentaa ja koventaa PostgreSQL 17 -tietokantapalvelimen
# Proxmox LXC 3 -konttiin (harri-lamp-21). Skripti on idempotentti eli sen voi ajaa
# turvallisesti uudelleen rikkomatta olemassa olevaa tietokantaa tai asetuksia.

# Keskeytetään suoritus heti ensimmäiseen virheeseen (-e), kiellettyyn määrittämättömään
# muuttujaan (-u) tai putken (-o pipefail) epäonnistumiseen, jotta vajaa asennus ei jää huomaamatta.
set -euo pipefail

# Ympäristömuuttujien oletusarvot: näin skripti toimii suoraan Group 7 -kontin IP-osoitteilla,
# mutta arvoja voi tarvittaessa vaihtaa ajon yhteydessä ilman koodimuutoksia.
DB_NAME="${DB_NAME:-companybrain}"
DB_USER="${DB_USER:-companybrain}"
DB_PASSWORD="${DB_PASSWORD:-}"
LXC3_IP="${LXC3_IP:-10.0.3.121}"
LXC2_IP="${LXC2_IP:-10.0.3.120}"
SCHEMA_FILE="${SCHEMA_FILE:-}"

# Asennus muokkaa järjestelmän /etc-asetuksia ja systemd-palveluita, joten se vaatii root-oikeudet.
if [[ "${EUID}" -ne 0 ]]; then
    echo "Error: run this script as root on LXC 3." >&2
    exit 1
fi

# Salasanaa ei koskaan kovakoodata skriptiin tai Git-repoon tietoturvasyistä; se pakotetaan ajon aikaiseksi syötteeksi.
if [[ -z "${DB_PASSWORD}" ]]; then
    echo "Error: DB_PASSWORD environment variable must be set." >&2
    exit 1
fi

echo "[1/6] Disabling unused pre-installed LAMP services (apache2, mariadb)..."
# Proxmoxin Debian-pohjakuvassa (harri-lamp-*) on esiasennettuna Apache ja MariaDB.
# Ne poistetaan käytöstä heti alussa, koska kontissa on vain 512 MiB keskusmuistia
# ja tietokantakerroksen tulee käyttää yksinomaan PostgreSQL:ää.
for svc in apache2 mariadb mysql; do
    if systemctl list-unit-files "${svc}.service" >/dev/null 2>&1; then
        systemctl disable --now "${svc}" >/dev/null 2>&1 || true
    fi
done

echo "[2/6] Installing PostgreSQL..."
# Ei-interaktiivinen tila varmistaa, ettei apt-get pysähdy kysymään käyttäjältä valintoja.
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq postgresql postgresql-client

# Selvitetään dynaamisesti asennettu PostgreSQL-pääversio (esim. 17) ja klusterin nimi (main),
# jotta polut toimivat eri Debian-julkaisuissa ilman versionumeroiden kovakoodausta.
PG_VER="$(pg_lsclusters --no-header | awk '{print $1; exit}')"
PG_CLUSTER="$(pg_lsclusters --no-header | awk '{print $2; exit}')"
PG_CONF_DIR="/etc/postgresql/${PG_VER}/${PG_CLUSTER}"

if [[ -z "${PG_VER}" || ! -d "${PG_CONF_DIR}" ]]; then
    echo "Error: could not detect PostgreSQL cluster configuration directory." >&2
    exit 1
fi
echo "Detected PostgreSQL ${PG_VER} cluster '${PG_CLUSTER}' at ${PG_CONF_DIR}"

echo "[3/6] Writing drop-in configuration (${PG_CONF_DIR}/conf.d/99-companybrain.conf)..."
# Erillinen drop-in-asetustiedosto conf.d-hakemistossa on siistimpi ja helpompi ylläpitää
# kuin pääkonfiguraation (postgresql.conf) suora muokkaaminen sedillä.
# Huom: listen_addresses='*' estää boottauksen aikaisen kilpailutilanteen (CB-20), jossa PostgreSQL
# käynnistyisi ennen kuin DHCP ehtii antaa eth0-verkkokortille osoitteen 10.0.3.121.
# Muistiasetukset (shared_buffers 64MB ym.) on mitoitettu 512 MiB kontille ettei OOM-killer iske.
mkdir -p "${PG_CONF_DIR}/conf.d"
cat > "${PG_CONF_DIR}/conf.d/99-companybrain.conf" <<EOF
# Managed by Company Brain setup-postgres.sh (CB-09 / CB-20)
# Listen on all interfaces (*) so PostgreSQL binds cleanly at boot even before
# LXC DHCP assigns eth0's IP; pg_hba.conf strictly limits access to LXC 2.
listen_addresses = '*'
port = 5432
password_encryption = 'scram-sha-256'

# Conservative memory tuning for a 512 MiB Proxmox LXC container.
max_connections = 30
shared_buffers = '64MB'
work_mem = '4MB'
effective_cache_size = '192MB'
EOF
chown postgres:postgres "${PG_CONF_DIR}/conf.d/99-companybrain.conf"
chmod 640 "${PG_CONF_DIR}/conf.d/99-companybrain.conf"

echo "[4/6] Configuring pg_hba.conf to allow only LXC 2 (${LXC2_IP}/32) over the network..."
# Tietoturvan kerrostaminen: poistetaan mahdollinen vanha Company Brain -lohko awkilla
# ja kirjoitetaan uusi sääntö loppuun. Näin LXC 1 (Nginx) tai muut kontit eivät saa
# muodostaa verkkoyhteyttä tietokantaan, vaan ainoastaan LXC 2 (FastAPI) pääsee sisään
# SCRAM-SHA-256-salasanatodennuksella.
PG_HBA="${PG_CONF_DIR}/pg_hba.conf"
TMP_HBA="$(mktemp)"
awk '
    /^# BEGIN COMPANYBRAIN$/ { skip = 1; next }
    /^# END COMPANYBRAIN$/   { skip = 0; next }
    !skip { print }
' "${PG_HBA}" > "${TMP_HBA}"

cat >> "${TMP_HBA}" <<EOF
# BEGIN COMPANYBRAIN
# Allow Company Brain backend (LXC 2) over the internal bridge using SCRAM-SHA-256
host    ${DB_NAME}    ${DB_USER}    ${LXC2_IP}/32    scram-sha-256
# END COMPANYBRAIN
EOF

# Korvataan pg_hba.conf atomisesti ja asetetaan omistajuus postgres-käyttäjälle (oikeudet 640).
mv "${TMP_HBA}" "${PG_HBA}"
chown postgres:postgres "${PG_HBA}"
chmod 640 "${PG_HBA}"

echo "[5/6] Enabling and restarting PostgreSQL..."
# Varmistetaan että palvelu käynnistyy automaattisesti kontin uudelleenkäynnistyksen jälkeen
# ja ladataan uudet kuuntelu- ja HBA-asetukset käyttöön restartilla.
systemctl enable --now postgresql
systemctl restart postgresql

echo "[6/6] Creating/updating role '${DB_USER}' and UTF-8 database '${DB_NAME}'..."
# Käytetään psql-muuttujia ja format() + \gexec -rakennetta suoran -c-parametrin sijaan,
# jotta SQL-injektio estyy ja rooli sekä tietokanta luodaan turvallisesti vain jos ne puuttuvat.
# ENCODING 'UTF8' ja TEMPLATE template0 pakotetaan erikseen, koska Debian LXC -pohjakuvan
# oletuslocale (C) saattaisi muuten luoda SQL_ASCII-kannan, joka rikkoo ääkköset (ä, ö).
su -s /bin/bash postgres -c \
    "psql -v ON_ERROR_STOP=1 --set=db_user='${DB_USER}' --set=db_name='${DB_NAME}' --set=db_pass='${DB_PASSWORD}'" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'db_user', :'db_pass')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'db_user')
\gexec

SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'db_user', :'db_pass')
\gexec

SELECT format(
    'CREATE DATABASE %I OWNER %I ENCODING %L LC_COLLATE %L LC_CTYPE %L TEMPLATE template0',
    :'db_name', :'db_user', 'UTF8', 'C.UTF-8', 'C.UTF-8'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db_name')
\gexec
SQL

# Jos skeematiedosto (backend/sql/schema.sql) on annettu parametrina, ajetaan se lopuksi
# companybrain-roolilla, jotta luotujen taulujen omistajuus kuuluu sovellusroolille eikä postgres-superkäyttäjälle.
if [[ -n "${SCHEMA_FILE}" ]]; then
    if [[ ! -f "${SCHEMA_FILE}" ]]; then
        echo "Error: SCHEMA_FILE not found: ${SCHEMA_FILE}" >&2
        exit 1
    fi
    echo "Applying schema ${SCHEMA_FILE} as role '${DB_USER}'..."
    PGPASSWORD="${DB_PASSWORD}" psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "${DB_USER}" -d "${DB_NAME}" -f "${SCHEMA_FILE}"
fi

echo "LXC 3 PostgreSQL setup complete."
