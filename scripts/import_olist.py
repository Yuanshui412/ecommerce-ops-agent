#!/usr/bin/env python3
"""Idempotent Olist CSV import into schema olist. No fake data; requires real CSVs."""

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

EXPECTED = {
    "orders": ("olist_orders_dataset.csv", 99441),
    "order_items": ("olist_order_items_dataset.csv", 112650),
    "order_payments": ("olist_order_payments_dataset.csv", 103886),
    "order_reviews": ("olist_order_reviews_dataset.csv", 99224),
    "products": ("olist_products_dataset.csv", 32951),
    "customers": ("olist_customers_dataset.csv", 99441),
    "sellers": ("olist_sellers_dataset.csv", 3095),
    "product_category_name_translation": ("product_category_name_translation.csv", 71),
}

FORBIDDEN_FILES = {"olist_geolocation_dataset.csv", "geolocation.csv"}


def csv_dir() -> Path:
    raw = os.environ.get("OLIST_CSV_DIR", "data/olist")
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def count_csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)
        return sum(1 for _ in reader)


def main() -> int:
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("ADMIN_DATABASE_URL")
    if not dsn:
        print("DATABASE_URL missing", file=sys.stderr)
        return 2

    base = csv_dir()
    if not base.is_dir():
        print(f"CSV directory not found: {base}", file=sys.stderr)
        return 2

    for bad in FORBIDDEN_FILES:
        if (base / bad).exists():
            print(
                f"Note: {bad} is present but will NOT be imported (M1 excludes geolocation).",
                file=sys.stderr,
            )

    missing = [fname for (_t, (fname, _n)) in EXPECTED.items() if not (base / fname).exists()]
    if missing:
        print("Missing CSV files (will not use fake data):", ", ".join(missing), file=sys.stderr)
        print("See data/olist/README.md (CC BY-NC-SA 4.0).", file=sys.stderr)
        return 2

    mismatches = []
    for _table, (fname, expected) in EXPECTED.items():
        n = count_csv_rows(base / fname)
        if n != expected:
            mismatches.append(f"{fname}: csv={n} expected={expected}")
    if mismatches:
        print("AC-1 CSV row count mismatch:", file=sys.stderr)
        for m in mismatches:
            print(" -", m, file=sys.stderr)
        return 1

    ddl = (ROOT / "sql" / "002_olist_tables.sql").read_text(encoding="utf-8")
    views = (ROOT / "sql" / "003_views.sql").read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS olist")
        conn.execute(ddl)
        for table, (fname, _expected) in EXPECTED.items():
            path = base / fname
            print(f"Importing {fname} -> olist.{table}")
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                cols = [c.lstrip("﻿") if isinstance(c, str) else c for c in (reader.fieldnames or [])]
                if not cols:
                    raise RuntimeError(f"No header in {fname}")
            conn.execute(sql.SQL("TRUNCATE TABLE olist.{} CASCADE").format(sql.Identifier(table)))
            copy_sql = sql.SQL("COPY olist.{} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)").format(
                sql.Identifier(table),
                sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            )
            with conn.cursor() as cur:
                with cur.copy(copy_sql) as copy:
                    with path.open("r", encoding="utf-8-sig", newline="") as f:
                        # utf-8-sig strips BOM so COPY HEADER matches DB columns
                        data = f.read()
                        copy.write(data)

        counts: dict[str, int] = {}
        for table, (_fname, expected) in EXPECTED.items():
            row = conn.execute(
                sql.SQL("SELECT COUNT(*) AS n FROM olist.{}").format(sql.Identifier(table))
            ).fetchone()
            n = int(row[0])
            counts[table] = n
            if n != expected:
                conn.rollback()
                print(f"DB count mismatch for {table}: {n} != {expected}", file=sys.stderr)
                return 1

        # Ensure geolocation table was not created by us
        geo = conn.execute(
            """
            SELECT 1 FROM information_schema.tables
            WHERE table_schema='olist' AND table_name='geolocation'
            """
        ).fetchone()
        if geo:
            conn.rollback()
            print("olist.geolocation exists but must not be an M1 data source", file=sys.stderr)
            return 1

        conn.execute(views)
        conn.execute(
            """
            INSERT INTO olist.import_meta(source, license, imported_at, table_counts, notes)
            VALUES (%s, %s, %s, %s::jsonb, %s)
            """,
            (
                "Kaggle Brazilian E-Commerce Public Dataset by Olist",
                "CC BY-NC-SA 4.0",
                datetime.now(timezone.utc),
                json.dumps(counts),
                "Not a Taobao/Tmall/live shop integration. Geolocation not imported.",
            ),
        )
        sample = conn.execute(
            "SELECT order_id, order_purchase_timestamp, order_status FROM olist.orders LIMIT 3"
        ).fetchall()
        print("Sample orders:", sample)
        item_sample = conn.execute(
            "SELECT order_id, price, freight_value, seller_id FROM olist.order_items LIMIT 3"
        ).fetchall()
        print("Sample order_items:", item_sample)
        conn.commit()

    print("Import OK. Counts:", json.dumps(counts))
    print("Source=Kaggle Olist; license=CC BY-NC-SA 4.0; geolocation not imported.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
