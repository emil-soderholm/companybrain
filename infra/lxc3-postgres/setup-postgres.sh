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
# ==============================================================================
# SUOMENKIELINEN SELITYS — LXC 3: Tietokantapalvelimen (PostgreSQL) asennus
# ==============================================================================
# Mitä tämä skripti tekee?
#   Asentaa ja säätää PostgreSQL-tietokantapalvelimen kuntoon Proxmox LXC 3
#   -konttiin (harri-lamp-21, IP 10.0.3.121). Skriptin voi ajaa turvallisesti
#   uudelleen vaikka useamman kerran ("idempotentti"): se ei riko vanhaa dataa.
#
# Mihin osaan kokonaisuutta tämä liittyy?
#   Arkkitehtuuri on: Client -> LXC 1 (Nginx) -> LXC 2 (FastAPI) -> LXC 3 (tämä).
#   Tässä kontissa säilytetään kaikki asiakkaat, laitteet, tiketit, PDF-sopimukset
#   ja Markdown-ohjeet.
#
# Miksi näin on tehty?
#   - Turvallisuus: tietokantaan pääsee verkon yli VAIN LXC 2 (FastAPI), ei LXC 1
#     eikä kukaan ulkopuolinen.
#   - Pieni muisti: kontissa on vain 512 MiB RAM, joten turhat palvelut sammutetaan
#     ja PostgreSQL:n muistiasetukset pidetään maltillisina.
#   - Käynnistysvarmuus: kuunteluasetus on tehty niin, ettei kanta kaadu bootissa.
# ==============================================================================

# Nämä kolme vipua estävät hiljaiset virheet:
#   -e            = pysäytä skripti heti jos jokin komento epäonnistuu
#   -u            = virhe jos käytetään muuttujaa, jota ei ole määritelty
#   -o pipefail   = jos putkessa (esim. komento1 | komento2) alkupää epäonnistuu,
#                   koko rivi tulkitaan virheeksi
set -euo pipefail

# Oletusarvot asetuksille. Jos haluat ajaa skriptin eri IP:llä tai kannan nimellä,
# ne voi antaa ennen komentoa ympäristömuuttujina ilman tiedoston muokkaamista.
# Esim. ${DB_NAME:-companybrain} tarkoittaa: "käytä DB_NAME:a, tai muuten companybrain".
DB_NAME="${DB_NAME:-companybrain}"
DB_USER="${DB_USER:-companybrain}"
DB_PASSWORD="${DB_PASSWORD:-}"
LXC3_IP="${LXC3_IP:-10.0.3.121}"
LXC2_IP="${LXC2_IP:-10.0.3.120}"
SCHEMA_FILE="${SCHEMA_FILE:-}"

# Tarkistetaan että ajaja on root-pääkäyttäjä (EUID == 0), koska vain root saa
# asentaa ohjelmia ja muokata /etc-asetustiedostoja.
if [[ "${EUID}" -ne 0 ]]; then
    echo "Error: run this script as root on LXC 3." >&2
    exit 1
fi

# Salasanaa ei koskaan kirjoiteta suoraan Git-tiedostoon tietoturvasyistä.
# Skripti vaatii että salasana annetaan ajon yhteydessä DB_PASSWORD-muuttujassa.
if [[ -z "${DB_PASSWORD}" ]]; then
    echo "Error: DB_PASSWORD environment variable must be set." >&2
    exit 1
fi

echo "[1/6] Disabling unused pre-installed LAMP services (apache2, mariadb)..."
# Proxmoxin valmiissa Debian-pohjassa (harri-lamp-*) tulee mukana Apache ja MariaDB.
# Ne sammutetaan ja estetään käynnistymästä automaattisesti, koska me emme käytä niitä
# ja kontissa on vain 512 MiB keskusmuistia — muuten ne kuluttaisivat turhaan RAMia.
for svc in apache2 mariadb mysql; do
    if systemctl list-unit-files "${svc}.service" >/dev/null 2>&1; then
        systemctl disable --now "${svc}" >/dev/null 2>&1 || true
    fi
done

echo "[2/6] Installing PostgreSQL..."
# DEBIAN_FRONTEND=noninteractive estää apt-get:iä jäämästä odottamaan käyttäjän
# "Kyllä/Ei"-painallusta asennuksen aikana.
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq postgresql postgresql-client

# Selvitetään automaattisesti, mikä PostgreSQL-versio (esim. 17) asennettiin,
# jotta asetustiedostot menevät oikeaan kansioon (esim. /etc/postgresql/17/main)
# eikä versionumeroa tarvitse kovakoodata skriptiin.
PG_VER="$(pg_lsclusters --no-header | awk '{print $1; exit}')"
PG_CLUSTER="$(pg_lsclusters --no-header | awk '{print $2; exit}')"
PG_CONF_DIR="/etc/postgresql/${PG_VER}/${PG_CLUSTER}"

if [[ -z "${PG_VER}" || ! -d "${PG_CONF_DIR}" ]]; then
    echo "Error: could not detect PostgreSQL cluster configuration directory." >&2
    exit 1
fi
echo "Detected PostgreSQL ${PG_VER} cluster '${PG_CLUSTER}' at ${PG_CONF_DIR}"

echo "[3/6] Writing drop-in configuration (${PG_CONF_DIR}/conf.d/99-companybrain.conf)..."
# Sen sijaan että muokkaisimme PostgreSQL:n pitkää pääasetustiedostoa käsin,
# kirjoitamme omat asetukset erilliseen tiedostoon conf.d-kansioon. Sen voi aina
# kirjoittaa siististi yli uudelleenajossa.
#
# Miksi `listen_addresses = '*'` (kaikki verkkokortit)?
#   Testattaessa konttien uudelleenkäynnistystä (CB-20) huomattiin, että jos tähän
#   laitetaan tarkka IP (10.0.3.121), PostgreSQL saattaa käynnistyä bootissa
#   sekunnin ennen kuin DHCP ehtii antaa verkkokortille IP:n -> palvelu kaatuu!
#   '*' korjaa tämän, ja alempana oleva pg_hba.conf pitää silti pääsyn tiukkana.
#
# Miksi pienet muistiasetukset (shared_buffers = 64MB, max_connections = 30)?
#   Kontissa on vain 512 MiB RAM. Jos PostgreSQL varaisi oletusmuistia liikaa,
#   Linuxin muistivahti (OOM killer) voisi sammuttaa tietokannan kesken ajon.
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
# pg_hba.conf on PostgreSQL:n "portinvartija", joka päättää kuka saa ottaa yhteyden.
# Tässä skripti poistaa ensin mahdollisen vanhan oman lohkomme (`awk` ohittaa rivit
# BEGIN ja END -merkkien väliltä) ja lisää sitten loppuun yhden sallitun osoitteen:
#   VAIN LXC 2 (10.0.3.120/32) pääsee companybrain-kantaan salatulla scram-sha-256-kirjautumisella.
# Jos LXC 1 (Nginx) tai vieras kone yrittää yhdistää, PostgreSQL torjuu sen heti.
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

# Siirretään väliaikainen tiedosto oikean päälle ja pidetään oikeudet tiukkana (640 = vain
# postgres-käyttäjä ja -ryhmä saavat lukea asetuksia).
mv "${TMP_HBA}" "${PG_HBA}"
chown postgres:postgres "${PG_HBA}"
chmod 640 "${PG_HBA}"

echo "[5/6] Enabling and restarting PostgreSQL..."
# `enable --now` kytkee automaattisen käynnistyksen päälle boottauksessa,
# ja `restart` lataa äsken kirjoitetut uudet muisti- ja verkkoasetukset käyttöön.
systemctl enable --now postgresql
systemctl restart postgresql

echo "[6/6] Creating/updating role '${DB_USER}' and UTF-8 database '${DB_NAME}'..."
# Luodaan tietokantakäyttäjä (rooli) ja varsinainen tietokanta SQL:llä.
# `WHERE NOT EXISTS` + `\gexec` varmistaa, että käyttäjä/kanta luodaan vain jos sitä ei vielä
# ole — eli jos skripti ajetaan uudelleen, olemassa olevaa tietokantaa ei tyhjennetä.
# `format(%I / %L)` suojaa erikoismerkeiltä salasanassa ja käyttäjänimessä.
#
# Miksi `ENCODING 'UTF8' ... TEMPLATE template0` on pakko laittaa tähän?
#   Debian-kontin perusasetus (locale C) tekisi muuten SQL_ASCII-tietokannan,
#   jossa skandinaaviset kirjaimet (ä, ö) ja erikoismerkit hajoaisivat tai aiheuttaisivat virheen.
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

# Jos käyttäjä antoi SCHEMA_FILE-polun (esim. backend/sql/schema.sql), ajetaan se nyt
# companybrain-tunnuksella. Näin taulujen omistajaksi tulee sovelluskäyttäjä eikä root/postgres.
if [[ -n "${SCHEMA_FILE}" ]]; then
    if [[ ! -f "${SCHEMA_FILE}" ]]; then
        echo "Error: SCHEMA_FILE not found: ${SCHEMA_FILE}" >&2
        exit 1
    fi
    echo "Applying schema ${SCHEMA_FILE} as role '${DB_USER}'..."
    PGPASSWORD="${DB_PASSWORD}" psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "${DB_USER}" -d "${DB_NAME}" -f "${SCHEMA_FILE}"
fi

echo "LXC 3 PostgreSQL setup complete."
