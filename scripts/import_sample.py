#!/usr/bin/env python3
"""Load handwritten development samples from data/sample/.

This is not the official Olist import. scripts/import_olist.py remains the
only path that checks AC-1 row counts and records a Kaggle Olist import.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = (ROOT / "data" / "sample").resolve()
OFFICIAL_DIR = (ROOT / "data" / "olist").resolve()

FILES = {
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "product_category_name_translation": "product_category_name_translation.csv",
}

AC1 = {
    "orders": 99441,
    "order_items": 112650,
    "order_payments": 103886,
    "order_reviews": 99224,
    "products": 32951,
    "customers": 99441,
    "sellers": 3095,
    "product_category_name_translation": 71,
}

SAMPLE_SOURCE = "handwritten development sample (not Olist public dataset)"
SAMPLE_LICENSE = "not an Olist import; development sample only"
OFFICIAL_SOURCE = "Kaggle Brazilian E-Commerce Public Dataset by Olist"


def count_csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)
        return sum(1 for _ in reader)


def main() -> int:
    if len(sys.argv) > 1:
        print("import_sample.py takes no directory argument; it only reads data/sample/.", file=sys.stderr)
        return 2

    dsn = os.environ.get("ADMIN_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        print("ADMIN_DATABASE_URL or DATABASE_URL missing", file=sys.stderr)
        return 2

    if SAMPLE_DIR == OFFICIAL_DIR or not SAMPLE_DIR.is_dir():
        print(f"Sample directory not found: {SAMPLE_DIR}", file=sys.stderr)
        return 2

    missing = [name for name in FILES.values() if not (SAMPLE_DIR / name).exists()]
    if missing:
        print("Missing sample CSV files:", ", ".join(missing), file=sys.stderr)
        return 2

    csv_counts = {table: count_csv_rows(SAMPLE_DIR / name) for table, name in FILES.items()}
    if all(csv_counts[table] == AC1[table] for table in FILES):
        print(
            "Sample files match every AC-1 row count. Refusing to load them as samples.",
            file=sys.stderr,
        )
        return 1

    ddl = (ROOT / "sql" / "002_olist_tables.sql").read_text(encoding="utf-8")
    views = (ROOT / "sql" / "003_views.sql").read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS olist")
        conn.execute(ddl)
        official = conn.execute(
            "SELECT 1 FROM olist.import_meta WHERE source = %s LIMIT 1",
            (OFFICIAL_SOURCE,),
        ).fetchone()
        if official:
            print(
                "Official Olist import_meta is present. Refusing to replace it with samples.",
                file=sys.stderr,
            )
            return 1

        for table, name in FILES.items():
            path = SAMPLE_DIR / name
            with path.open("r", encoding="utf-8", newline="") as f:
                cols = list(csv.DictReader(f).fieldnames or [])
            if not cols:
                print(f"No header in {name}", file=sys.stderr)
                return 1
            conn.execute(sql.SQL("TRUNCATE TABLE olist.{} CASCADE").format(sql.Identifier(table)))
            copy_sql = sql.SQL(
                "COPY olist.{} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)"
            ).format(
                sql.Identifier(table),
                sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            )
            with conn.cursor() as cur:
                with cur.copy(copy_sql) as copy:
                    copy.write(path.read_text(encoding="utf-8"))

        db_counts: dict[str, int] = {}
        for table in FILES:
            n = int(
                conn.execute(
                    sql.SQL("SELECT COUNT(*) FROM olist.{}").format(sql.Identifier(table))
                ).fetchone()[0]
            )
            db_counts[table] = n
            if n != csv_counts[table]:
                conn.rollback()
                print(f"Sample load count mismatch for {table}: db={n} csv={csv_counts[table]}", file=sys.stderr)
                return 1

        matches_ac1 = all(db_counts[table] == AC1[table] for table in FILES)
        if matches_ac1:
            conn.rollback()
            print("Loaded counts match AC-1. Not recording this as a sample import.", file=sys.stderr)
            return 1

        conn.execute(views)
        conn.execute("DELETE FROM olist.import_meta WHERE source = %s", (SAMPLE_SOURCE,))
        conn.execute(
            """
            INSERT INTO olist.import_meta(source, license, imported_at, table_counts, notes)
            VALUES (%s, %s, %s, %s::jsonb, %s)
            """,
            (
                SAMPLE_SOURCE,
                SAMPLE_LICENSE,
                datetime.now(timezone.utc),
                json.dumps(db_counts),
                "Development sample only. Not AC-1. Not Kaggle Olist. Not CC BY-NC-SA 4.0 official import.",
            ),
        )
        conn.commit()

    print("Sample load finished. This is NOT an official Olist import and NOT an AC-1 success.")
    print("Sample counts:", json.dumps(db_counts))
    print("AC-1 expected:", json.dumps(AC1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())