# LXC 3 — PostgreSQL 17 Data Service (`harri-lamp-21` / `10.0.3.121`)

**Owner:** Emil (Track A — Task `CB-09`)

## Purpose
Hosts all Company Brain relational tables, Markdown guide revisions, extracted text chunks with PostgreSQL Full-Text Search (`tsvector` + `GIN`), and raw agreement PDFs (`BYTEA`) on **Debian 13 (trixie)** with **PostgreSQL 17**.

## Container Profile
- **Hostname / CTID:** `harri-lamp-21` (Proxmox CTID `321`)
- **Internal Bridge IP:** `10.0.3.121/24`
- **Allowed Database Caller:** `10.0.3.120/32` (LXC 2 — `harri-lamp-20`) only
- **Resources:** 512 MiB RAM, 3.9 GB disk (pre-installed `apache2` and `mariadb` are disabled to save RAM and reduce exposed services)

## Automated Setup (`setup-postgres.sh`)
1. Copy the repository (or `infra/lxc3-postgres/setup-postgres.sh`, `backend/sql/schema.sql`, `backend/scripts/seed_data.py`, and `data/`) to `/opt/companybrain` on LXC 3.
2. Generate and store the database password privately on LXC 3 (never commit secrets to Git):
   ```bash
   umask 077
   DB_PW="$(openssl rand -hex 12)"
   cat > /root/.companybrain-db.env <<EOF
   DB_PASSWORD=${DB_PW}
   DATABASE_URL=postgresql://companybrain:${DB_PW}@10.0.3.121:5432/companybrain
   EOF
   ```
3. Run the idempotent provisioning script:
   ```bash
   set -a && source /root/.companybrain-db.env && set +a
   LXC3_IP=10.0.3.121 LXC2_IP=10.0.3.120 \
     SCHEMA_FILE=/opt/companybrain/backend/sql/schema.sql \
     /opt/companybrain/infra/lxc3-postgres/setup-postgres.sh
   ```
4. Seed the sample dataset using a lightweight virtualenv on LXC 3:
   ```bash
   apt-get install -y python3-venv
   python3 -m venv /opt/companybrain/seed-venv
   /opt/companybrain/seed-venv/bin/pip install "psycopg[binary]" pypdf python-frontmatter python-dotenv
   /opt/companybrain/seed-venv/bin/python /opt/companybrain/backend/scripts/seed_data.py \
     --data-dir /opt/companybrain/data \
     --database-url "postgresql://companybrain:${DB_PASSWORD}@127.0.0.1:5432/companybrain"
   ```

## Security & Verification
- `ss -tlnp` confirms PostgreSQL listens on `0.0.0.0:5432` (`listen_addresses = '*'`, avoiding LXC DHCP boot-order races before `eth0` gets `10.0.3.121`), while ports `80` and `3306` are closed.
- `pg_hba.conf` permits network logins only from `10.0.3.120/32` (LXC 2) with `scram-sha-256`; connections from LXC 1 (`10.0.3.119`) are rejected.
- `systemctl is-enabled postgresql` reports `enabled` for reboot persistence.
