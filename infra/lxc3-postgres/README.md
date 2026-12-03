# LXC 3 — PostgreSQL 16 Data Service

**Owner:** Emil (Track A)

## Purpose
Hosts all Company Brain relational tables, Markdown guide revisions, extracted text chunks with PostgreSQL Full-Text Search (`tsvector` + `GIN`), and raw agreement PDFs (`BYTEA`).

## Setup Checklist (Sprint 2)
1. Install PostgreSQL 16 (`apt install -y postgresql`).
2. Create database `companybrain` and application role `companybrain` with a strong password.
3. Edit `/etc/postgresql/16/main/postgresql.conf`:
   - Set `listen_addresses = 'localhost,<LXC3_IP>'` (or `'*'` on isolated Proxmox bridge).
4. Edit `/etc/postgresql/16/main/pg_hba.conf`:
   - Allow SCRAM-SHA-256 connections **only** from `<LXC2_IP>/32`:
     `host    companybrain    companybrain    <LXC2_IP>/32    scram-sha-256`
5. Enable and restart PostgreSQL: `systemctl enable --now postgresql && systemctl restart postgresql`.
6. Apply `backend/sql/schema.sql` and run `backend/scripts/seed_data.py` to load the sample dataset.
