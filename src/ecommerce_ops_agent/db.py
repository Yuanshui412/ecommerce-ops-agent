"""PostgreSQL helpers. Query path uses readonly DSN when available."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from ecommerce_ops_agent.config import Settings, get_settings


def _require_dsn(dsn: str, name: str) -> str:
    if not dsn:
        raise RuntimeError(
            f"{name} is empty. Configure PostgreSQL and set the env var before DB operations."
        )
    return dsn


@contextmanager
def connect_app(settings: Settings | None = None) -> Iterator[psycopg.Connection]:
    s = settings or get_settings()
    dsn = _require_dsn(s.database_url, "DATABASE_URL")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        yield conn


@contextmanager
def connect_readonly(settings: Settings | None = None) -> Iterator[psycopg.Connection]:
    s = settings or get_settings()
    dsn = s.database_url_readonly or s.database_url
    dsn = _require_dsn(dsn, "DATABASE_URL_READONLY/DATABASE_URL")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        # Prefer read-only transaction + statement timeout
        # Applies to the transaction already opened by this connection.
        conn.execute("SET TRANSACTION READ ONLY")
        # SET does not accept bind parameters; set_config does.
        conn.execute(
            "SELECT set_config('statement_timeout', %s, false)",
            (f"{int(s.sql_statement_timeout_ms)}ms",),
        )
        yield conn
