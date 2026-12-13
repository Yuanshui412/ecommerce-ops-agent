#!/usr/bin/env python3
"""Apply sql/*.sql as a PostgreSQL admin. Does not start Docker or install PostgreSQL."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
FILES = [
    "001_roles_and_schemas.sql",
    "002_olist_tables.sql",
    "003_views.sql",
    "004_merchant.sql",
    "005_agent_ops.sql",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--admin-url",
        default=os.environ.get("ADMIN_DATABASE_URL") or os.environ.get("DATABASE_URL"),
        help="Admin DSN (needs CREATE ROLE/SCHEMA privileges)",
    )
    parser.add_argument(
        "--verify-readonly",
        action="store_true",
        help="Attempt INSERT as ecom_readonly and expect failure",
    )
    args = parser.parse_args()
    if not args.admin_url:
        print(
            "ADMIN_DATABASE_URL/DATABASE_URL missing. "
            "Start PostgreSQL (or docker compose) first, then re-run.",
            file=sys.stderr,
        )
        return 2

    with psycopg.connect(args.admin_url, autocommit=True) as conn:
        for name in FILES:
            path = SQL_DIR / name
            print(f"Applying {path}...")
            conn.execute(path.read_text(encoding="utf-8"))
        # Re-grant SELECT on newly created objects
        conn.execute("GRANT SELECT ON ALL TABLES IN SCHEMA olist TO ecom_readonly, ecom_app")
        conn.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA merchant TO ecom_app"
        )
        conn.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent_ops TO ecom_app"
        )
        conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA merchant TO ecom_app")
        conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA agent_ops TO ecom_app")
        conn.execute(
            "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA olist "
            "FROM ecom_app, ecom_readonly"
        )

    if args.verify_readonly:
        ro = os.environ.get("DATABASE_URL_READONLY")
        if not ro:
            print("DATABASE_URL_READONLY missing for --verify-readonly", file=sys.stderr)
            return 2
        try:
            with psycopg.connect(ro, autocommit=True) as conn:
                conn.execute(
                    "INSERT INTO olist.import_meta(source, license, table_counts) "
                    "VALUES ('probe', 'n/a', '{}'::jsonb)"
                )
            print("ERROR: readonly role was able to write olist — privilege setup failed")
            return 1
        except psycopg.Error as e:
            print(f"OK: readonly write rejected: {e}")

    print("init_db complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
