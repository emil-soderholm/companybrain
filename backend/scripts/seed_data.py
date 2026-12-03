#!/usr/bin/env python3
"""Company Brain sample data verification and PostgreSQL importer (Starter Scaffold).

Track A Owner: Emil (Task CB-04)

Usage:
    python3 backend/scripts/seed_data.py --check
    python3 backend/scripts/seed_data.py
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

EXPECTED_FILES = [
    "README.md",
    "data/customers.csv",
    "data/laptops.csv",
    "data/support-tickets.json",
    "data/agreement-index.csv",
    "agreements/agr-001-2026.pdf",
    "agreements/agr-002-2026a.pdf",
    "agreements/agr-002-2026b.pdf",
    "agreements/agr-003-2026.pdf",
    "guides/current/loan-device-policy-v2.md",
    "guides/current/after-hours-support.md",
    "guides/current/laptop-will-not-start.md",
    "guides/current/device-replacement.md",
    "guides/current/sign-in-and-mfa.md",
    "guides/current/ticket-handover.md",
    "guides/archive/loan-device-policy-v1.md",
    "guides/drafts/loan-device-policy-v3.md",
    "optional/loan-inventory.csv",
    "optional/shift-handover-2026-11-20.txt",
]


def resolve_data_dir() -> Path:
    """Resolve sample data directory from SAMPLE_DATA_DIR or repo default."""
    env_dir = os.getenv("SAMPLE_DATA_DIR")
    return Path(env_dir).resolve() if env_dir else DEFAULT_DATA_DIR


def check_sample_data(data_dir: Path) -> bool:
    """Verify all expected sample data files exist before database seeding."""
    missing = [rel for rel in EXPECTED_FILES if not (data_dir / rel).is_file()]
    if missing:
        print(f"Missing {len(missing)} sample file(s) under {data_dir}:")
        for item in missing:
            print(f"  - {item}")
        return False
    print(f"Verified {len(EXPECTED_FILES)} sample data files under {data_dir}.")
    return True


def seed_customers(data_dir: Path) -> None:
    """TODO(CB-04): Parse data/customers.csv and upsert into customers table."""
    raise NotImplementedError("TODO(CB-04): Implement seed_customers")


def seed_laptops(data_dir: Path) -> None:
    """TODO(CB-04): Parse data/laptops.csv and upsert into laptops table."""
    raise NotImplementedError("TODO(CB-04): Implement seed_laptops")


def seed_tickets(data_dir: Path) -> None:
    """TODO(CB-04): Parse data/support-tickets.json (handling null device_id/resolution)."""
    raise NotImplementedError("TODO(CB-04): Implement seed_tickets")


def seed_agreements(data_dir: Path) -> None:
    """TODO(CB-04): Load agreement-index.csv, PDF BYTEA, pypdf text, and document_chunks."""
    raise NotImplementedError("TODO(CB-04): Implement seed_agreements")


def seed_guides(data_dir: Path) -> None:
    """TODO(CB-04): Parse YAML frontmatter & ## sections for current/archive/drafts guides."""
    raise NotImplementedError("TODO(CB-04): Implement seed_guides")


def seed_optional(data_dir: Path) -> None:
    """TODO(CB-04): Load optional/loan-inventory.csv and optional/shift-handover-2026-11-20.txt."""
    raise NotImplementedError("TODO(CB-04): Implement seed_optional")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Company Brain PostgreSQL database.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify sample data files exist without connecting to PostgreSQL.",
    )
    args = parser.parse_args()

    data_dir = resolve_data_dir()
    if not check_sample_data(data_dir):
        return 1

    if args.check:
        return 0

    # TODO(CB-04): Open psycopg connection using DATABASE_URL and invoke seed_* functions.
    print("Seeding pipeline is not implemented yet. Complete TODO(CB-04) in seed_data.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
