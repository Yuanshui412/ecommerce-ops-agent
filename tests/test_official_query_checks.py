"""Official-database checks for result validation, seller scope, and query traces.

These replace the old sample-only suite so scope/read-only/result checks run
against the loaded Olist data. They are development checks, not M1 acceptance.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import pytest

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.pipeline.ask import ask
from ecommerce_ops_agent.query.execute import execute_readonly, validate_result
from ecommerce_ops_agent.query.sql_validate import ensure_merchant_seller_column, validate_sql
from ecommerce_ops_agent.query.traces import QueryTrace, new_trace_id, save_query_trace

ADMIN = os.environ.get(
    "ADMIN_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/ecommerce_ops"
)


def _official_loaded() -> bool:
    try:
        with psycopg.connect(ADMIN) as conn:
            row = conn.execute(
                "SELECT source FROM olist.import_meta ORDER BY id DESC LIMIT 1"
            ).fetchone()
            n = conn.execute("SELECT COUNT(*) FROM olist.orders").fetchone()[0]
    except Exception:
        return False
    return bool(row) and "Olist" in str(row[0]) and int(n) >= 90000


pytestmark = pytest.mark.skipif(not _official_loaded(), reason="official Olist database is not loaded")


@pytest.fixture
def settings() -> Settings:
    get_settings.cache_clear()
    s = get_settings()
    # Force empty model key for deterministic ask paths in overflow tests.
    return Settings(
        DATABASE_URL=s.database_url,
        DATABASE_URL_READONLY=s.database_url_readonly or s.database_url,
        LLM_API_KEY="",
        SQL_DEFAULT_LIMIT=s.sql_default_limit,
        AS_OF_DATE=s.as_of_date,
    )


@pytest.fixture(scope="module")
def sellers() -> dict[str, str]:
    with psycopg.connect(ADMIN) as conn:
        rows = conn.execute(
            """
            SELECT seller_id
            FROM olist.v_order_items
            WHERE is_canceled_or_unavailable = FALSE
            GROUP BY seller_id
            HAVING COUNT(*) >= 5
            ORDER BY SUM(price) DESC
            LIMIT 3
            """
        ).fetchall()
    ids = [r[0] for r in rows]
    assert len(ids) >= 3
    return {"s1": ids[0], "s2": ids[1], "s3": ids[2]}


def test_gmv_query_returns_positive_number(settings: Settings):
    sql = (
        "SELECT SUM(price) AS gmv FROM olist.v_order_items "
        "WHERE is_canceled_or_unavailable = FALSE "
        "AND order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01'"
    )
    result = execute_readonly(sql, settings)
    assert result.ok, result.error
    assert result.empty is False
    assert validate_result(result, expect_single_value=True, expected_columns=["gmv"]) == []
    assert float(result.rows[0]["gmv"]) > 0


def test_empty_result_is_reasonable_but_not_a_single_value(settings: Settings):
    result = execute_readonly(
        "SELECT seller_id FROM olist.v_orders WHERE seller_id = '__missing_seller__'",
        settings,
    )
    assert result.ok, result.error
    assert result.empty is True
    assert validate_result(result) == []
    assert validate_result(result, expect_single_value=True)


def test_column_mismatch_and_multi_row_single_value(settings: Settings):
    result = execute_readonly(
        "SELECT seller_id, SUM(seller_gmv) AS seller_gmv FROM olist.v_orders "
        "WHERE order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01' "
        "GROUP BY seller_id LIMIT 20",
        settings,
    )
    assert result.ok, result.error
    errors = validate_result(result, expected_columns=["gmv"])
    assert any("column mismatch" in e for e in errors)
    errors = validate_result(result, expect_single_value=True)
    assert any("multiple rows" in e for e in errors)


def test_rate_and_negative_amount_are_rejected(settings: Settings):
    rate = execute_readonly("SELECT 1.5 AS cancel_rate", settings)
    assert any("rate out of range" in e for e in validate_result(rate))
    amount = execute_readonly("SELECT -1 AS gmv", settings)
    assert any("negative amount" in e for e in validate_result(amount))


def test_merchant_or_filter_rejected_and_result_scope(settings: Settings, sellers: dict[str, str]):
    s1, s2 = sellers["s1"], sellers["s2"]
    widened = validate_sql(
        f"SELECT seller_id, SUM(price) FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' OR seller_id = '{s2}'",
        role="merchant",
        seller_id=s1,
    )
    assert not widened.ok
    scoped = validate_sql(
        f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' AND is_canceled_or_unavailable = FALSE GROUP BY seller_id",
        role="merchant",
        seller_id=s1,
    )
    assert scoped.ok, scoped.errors
    result = execute_readonly(scoped.normalized_sql, settings)
    assert result.ok, result.error
    assert {row["seller_id"] for row in result.rows} == {s1}
    assert validate_result(result, role="merchant", seller_id=s1) == []

    leaked = execute_readonly(
        f"SELECT seller_id FROM olist.v_orders WHERE seller_id = '{s2}' LIMIT 5",
        settings,
    )
    errors = validate_result(leaked, role="merchant", seller_id=s1)
    assert any("another seller_id" in e for e in errors)


def test_query_trace_is_written_to_agent_ops(settings: Settings):
    trace_id = new_trace_id()
    save_query_trace(
        QueryTrace(
            trace_id=trace_id,
            question="official development trace",
            role="ops",
            seller_id=None,
            intent={"route": "query"},
            sql="SELECT 1",
            validation={"ok": True},
            retries=0,
            status="ok",
            fail_stage=None,
            latency_ms=3,
            result_preview={"columns": ["gmv"], "rows": []},
        ),
        settings,
    )
    with psycopg.connect(ADMIN) as conn:
        row = conn.execute(
            "SELECT question, status, sql, retries, latency_ms FROM agent_ops.query_traces WHERE trace_id = %s",
            (trace_id,),
        ).fetchone()
        conn.execute("DELETE FROM agent_ops.query_traces WHERE trace_id = %s", (trace_id,))
        conn.commit()
    assert row is not None
    assert row[0] == "official development trace"
    assert row[1] == "ok"
    assert row[2] == "SELECT 1"


def test_merchant_result_without_seller_id_is_not_scope_passed(settings: Settings, sellers: dict[str, str]):
    s1 = sellers["s1"]
    missing = execute_readonly(
        f"SELECT SUM(price) AS gmv FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' AND is_canceled_or_unavailable = FALSE",
        settings,
    )
    assert missing.ok, missing.error
    assert "seller_id" not in missing.columns
    errors = validate_result(missing, role="merchant", seller_id=s1, expect_single_value=True)
    assert any("cannot be verified" in e for e in errors)

    visible = execute_readonly(
        f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' AND is_canceled_or_unavailable = FALSE "
        f"GROUP BY seller_id",
        settings,
    )
    assert visible.ok, visible.error
    assert validate_result(
        visible, role="merchant", seller_id=s1, expect_single_value=True
    ) == []


def test_merchant_single_value_passes_after_seller_column_rewrite(settings: Settings, sellers: dict[str, str]):
    s1 = sellers["s1"]
    sql = (
        f"SELECT SUM(price) AS gmv FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' AND is_canceled_or_unavailable = FALSE"
    )
    checked = validate_sql(sql, role="merchant", seller_id=s1)
    assert checked.ok, checked.errors
    rewritten = ensure_merchant_seller_column(
        checked.normalized_sql, role="merchant", seller_id=s1
    )
    assert "seller_id" in rewritten.lower()
    assert f"'{s1}' AS seller_id" not in rewritten
    result = execute_readonly(rewritten, settings)
    assert result.ok, result.error
    assert "seller_id" in result.columns
    assert {row["seller_id"] for row in result.rows} == {s1}
    assert validate_result(
        result, expect_single_value=True, role="merchant", seller_id=s1
    ) == []

    raw = execute_readonly(checked.normalized_sql, settings)
    assert any(
        "cannot be verified" in e
        for e in validate_result(raw, role="merchant", seller_id=s1)
    )


def test_merchant_cross_seller_questions_are_unsupported_without_model(settings: Settings, sellers: dict[str, str]):
    rows = {
        json.loads(line)["id"]: json.loads(line)
        for line in Path("eval/query_questions.dev.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    for qid in ("dev-q-073", "dev-q-076", "dev-q-079"):
        item = rows[qid]
        assert item["expected_behavior"] == "unsupported"
        assert item["seller_id"] != "sample_s1"
        out = ask(
            item["question"],
            role="merchant",
            seller_id=item["seller_id"],
            settings=settings,
        )
        assert out["status"] == "unsupported", (qid, out)
        assert "无权查看其他卖家" in out["answer"]
        assert not out.get("rows")


def test_constant_seller_id_alias_is_not_scope_proof(settings: Settings, sellers: dict[str, str]):
    s1 = sellers["s1"]
    sql = (
        f"SELECT '{s1}' AS seller_id, SUM(price) AS gmv FROM olist.v_order_items "
        f"WHERE seller_id = '{s1}' AND is_canceled_or_unavailable = FALSE"
    )
    checked = validate_sql(sql, role="merchant", seller_id=s1)
    assert not checked.ok
    assert any("constant" in e for e in checked.errors)


def test_readonly_cannot_write_olist(settings: Settings):
    # Read-only DSN should reject writes.
    import psycopg

    dsn = settings.database_url_readonly or settings.database_url
    with psycopg.connect(dsn) as conn:
        with pytest.raises(Exception):
            conn.execute("UPDATE olist.import_meta SET notes = notes WHERE false")
            conn.commit()
