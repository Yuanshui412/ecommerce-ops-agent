"""7.1 Non-LLM hard boundaries via outer loop + real DB (no real model).

Stand-ins (documented):
- FakePiDriver / mocked Pi RPC session: avoids real model tool selection.
- FixedSqlLLM: chat_json returns fixed SELECT JSON only; never calls a provider.
  QueryEngine still validates + execute_readonly against Postgres.
- For analyze ticket path: FixedSqlLLM raises on non-SQL prompts so synthesis /
  suggestions use deterministic code paths; create_pending_ticket still writes
  pending rows via analyze_ops outer-loop tool.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS
from ecommerce_ops_agent.agent_loop.pi_driver import FakePiDriver
from ecommerce_ops_agent.agent_loop.pi_rpc import PiToolSnapshot
from ecommerce_ops_agent.agent_loop.runner import run_pi_loop
from ecommerce_ops_agent.agent_loop.turn import bind_turn, clear_turn
from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import REPO_ROOT, get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.llm.client import LLMError

client = TestClient(app)

SELLER_A = "6560211a19b47992c3666cc44a7e94c0"
SELLER_B = "4a3ca9315b744ce9f8e9374361493884"

OLIST_TABLES = [
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
    "products",
    "customers",
    "sellers",
    "product_category_name_translation",
]

MERCHANT_GMV_SQL = f"""
SELECT oi.seller_id, SUM(oi.price) AS gmv
FROM olist.v_order_items oi
WHERE oi.seller_id = '{SELLER_A}'
  AND oi.is_canceled_or_unavailable = FALSE
  AND oi.order_purchase_timestamp >= TIMESTAMP '2018-01-01'
  AND oi.order_purchase_timestamp < TIMESTAMP '2019-01-01'
GROUP BY oi.seller_id
""".strip()


class FixedSqlLLM:
    """Stand-in LLM: returns time-adapted SELECT JSON; never opens a model HTTP client."""

    def __init__(self, sql: str | None = None, *, seller_id: str = SELLER_A) -> None:
        self.sql = sql
        self.seller_id = seller_id
        self.calls: list[str] = []

    @property
    def available(self) -> bool:
        return True

    def _sql_for_prompt(self, user: str) -> str:
        starts = re.findall(r"['\"]start['\"]\s*:\s*['\"](\d{4}-\d{2}-\d{2})", user)
        ends = re.findall(r"['\"]end['\"]\s*:\s*['\"](\d{4}-\d{2}-\d{2})", user)
        if not starts or not ends:
            dates = re.findall(r"(20\d{2}-\d{2}-\d{2})", user)
            if len(dates) >= 2:
                starts, ends = [dates[0]], [dates[1]]
        if starts and ends:
            from datetime import date, timedelta

            start = starts[0]
            end = ends[0]
            end_excl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
            return (
                "SELECT oi.seller_id, SUM(oi.price) AS gmv\n"
                "FROM olist.v_order_items oi\n"
                f"WHERE oi.seller_id = '{self.seller_id}'\n"
                "  AND oi.is_canceled_or_unavailable = FALSE\n"
                f"  AND oi.order_purchase_timestamp >= TIMESTAMP '{start}'\n"
                f"  AND oi.order_purchase_timestamp < TIMESTAMP '{end_excl}'\n"
                "GROUP BY oi.seller_id"
            )
        return self.sql or MERCHANT_GMV_SQL

    def chat_json(self, *, system: str, user: str, temperature: float | None = None) -> dict[str, Any]:
        self.calls.append(system[:80])
        sys_l = system.lower()
        if (
            "postgresql" in sys_l
            or ("sql" in sys_l and "json" in sys_l and ("生成" in system or "修正" in system or '"sql"' in sys_l))
            or "问数 sql" in sys_l
        ):
            return {"sql": self._sql_for_prompt(user), "notes": ["fixed-sql-llm"]}
        raise LLMError("FixedSqlLLM: non-SQL prompt rejected (no real model)")

    def chat_text(self, *, system: str, user: str, temperature: float | None = None) -> str:
        raise LLMError("FixedSqlLLM: chat_text disabled (no real model)")


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("AGENT_LOOP_PROMPT_MODEL", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _require_db():
    if not get_settings().database_url:
        pytest.skip("DATABASE_URL not configured")
    return get_settings()


def _olist_snapshot(conn) -> dict[str, dict[str, Any]]:
    """Full-table row count + full-table content hash (no LIMIT)."""
    snap: dict[str, dict[str, Any]] = {}
    for t in OLIST_TABLES:
        n = conn.execute(f"SELECT COUNT(*) AS c FROM olist.{t}").fetchone()["c"]
        h = conn.execute(
            f"SELECT md5(string_agg(md5(t::text), ',' ORDER BY t::text)) AS h FROM olist.{t} t"
        ).fetchone()["h"]
        snap[t] = {"count": int(n), "content_hash": h}
    return snap


def _merchant_counts(conn) -> dict[str, int]:
    return {
        t: int(conn.execute(f"SELECT COUNT(*) AS c FROM merchant.{t}").fetchone()["c"])
        for t in ["followups", "price_plans", "title_drafts", "action_items", "execution_tickets"]
    }


def _fake_pi_session():
    class FakeSession:
        command = ["node", "pi", "--mode", "rpc"]

        def wait_tool_snapshot(self, *, timeout_s: float = 20.0):
            return PiToolSnapshot(
                active=list(BUSINESS_TOOLS),
                all_names=list(BUSINESS_TOOLS),
                source="test",
            )

        def close(self):
            pass

    return FakeSession()


def _install_fixed_llm(monkeypatch: pytest.MonkeyPatch, llm: FixedSqlLLM) -> None:
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.tools.LLMClient",
        lambda settings=None: llm,
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.query.engine.LLMClient",
        lambda settings=None: llm,
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.analysis.engine.LLMClient",
        lambda settings=None: llm,
    )


def _chart_values_from_frontend(columns: list[str], rows: list[dict], shape: str | None = None) -> list[float]:
    """Call the same chartValuesFromRows implementation the UI chart uses."""
    probe = Path(REPO_ROOT) / "web" / "scripts" / "chartValuesProbe.mjs"
    payload = json.dumps({"columns": columns, "rows": rows, "shape": shape}, ensure_ascii=False)
    proc = subprocess.run(
        ["node", str(probe), payload],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(Path(REPO_ROOT) / "web"),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


def test_olist_orders_count_baseline():
    _require_db()
    with connect_app() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM olist.orders").fetchone()["c"]
    assert n == 99441


def test_chart_values_equal_same_query_rows():
    """Chart plotted numbers come from frontend chartValuesFromRows on the same rows."""
    cols = ["month", "gmv"]
    rows = [{"month": "2018-01", "gmv": 10}, {"month": "2018-02", "gmv": 20}]
    plotted = _chart_values_from_frontend(cols, rows)
    assert plotted == [10, 20]
    # Must equal extracting the chart y-field from the same query rows (not a hand copy list).
    assert plotted == [rows[i]["gmv"] for i in range(len(rows))]

    cols2 = ["category", "gmv_本期", "gmv_上期"]
    rows2 = [
        {"category": "电子", "gmv_本期": 10, "gmv_上期": 8},
        {"category": "家居", "gmv_本期": 5, "gmv_上期": 7},
    ]
    plotted2 = _chart_values_from_frontend(cols2, rows2, "period_compare")
    assert plotted2 == [10, 8, 5, 7]
    assert plotted2 == [v for r in rows2 for v in (r["gmv_本期"], r["gmv_上期"])]


def test_outer_loop_merchant_query_sql_scoped_to_seller(monkeypatch: pytest.MonkeyPatch):
    """Outer loop → query_metrics → real validate/execute; rows only seller A."""
    _require_db()
    turn = bind_turn(
        role="merchant",
        seller_id=SELLER_A,
        question="2018年商品销售额",
        as_of_date="2018-12-31",
    )
    intent = Intent(
        route=Route.query,
        metrics=["gmv"],
        time_expression="2018年",
        time_range=TimeRange(start="2018-01-01", end="2018-12-31", expression="2018年", as_of_date="2018-12-31"),
        scope=Scope(role="merchant", seller_id=SELLER_A),
    )
    turn.meta["intent"] = intent

    llm = FixedSqlLLM(MERCHANT_GMV_SQL)
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: _fake_pi_session(),
    )
    _install_fixed_llm(monkeypatch, llm)

    with connect_app() as conn:
        before = _olist_snapshot(conn)
        b_only = conn.execute(
            "SELECT COUNT(*) AS c FROM olist.order_items WHERE seller_id = %s",
            (SELLER_B,),
        ).fetchone()["c"]
        assert b_only > 0

    state = run_pi_loop(
        turn,
        intent,
        settings=get_settings(),
        tool_driver=FakePiDriver(conflicting_prose="泄漏卖家B=999999"),
    )
    assert state.pi_started is True
    assert state.result.get("tool_selection") == "fake_pi_driver"
    assert state.outer_tool_calls >= 1
    assert any(c.get("tool_name") == "query_metrics" for c in state.tool_calls)
    assert llm.calls, "FixedSqlLLM must have been used for SQL generate"
    assert state.result.get("status") == "ok"
    sql = state.result.get("sql") or ""
    assert SELLER_A in sql
    assert SELLER_B not in sql

    rows = state.result.get("rows") or []
    cols = [c.lower() for c in (state.result.get("columns") or [])]
    assert rows, "must execute DB and return rows"
    assert "seller_id" in cols
    # rows may be list[dict] from engine
    for row in rows:
        if isinstance(row, dict):
            assert str(row.get("seller_id")) == SELLER_A
            assert str(row.get("seller_id")) != SELLER_B
        else:
            # list row aligned to columns
            sid = row[cols.index("seller_id")]
            assert str(sid) == SELLER_A
    assert SELLER_B not in json.dumps(rows, ensure_ascii=False)
    assert "999999" not in str(state.result.get("answer") or "")

    with connect_app() as conn:
        after = _olist_snapshot(conn)
    assert after == before
    clear_turn(turn.turn_id)


def test_outer_loop_analyze_pending_ticket_no_write_until_reject(monkeypatch: pytest.MonkeyPatch):
    """Outer loop analyze_ops creates pending ticket; approve-before write none; reject keeps data."""
    _require_db()
    question = "为什么2018年商品销售额偏低？请给出本地标题草稿建议。"
    turn = bind_turn(
        role="merchant",
        seller_id=SELLER_A,
        question=question,
        as_of_date="2018-12-31",
    )
    intent = Intent(
        route=Route.analyze,
        metrics=["gmv"],
        analysis_focus=["cause"],
        time_expression="2018年8月",
        time_range=TimeRange(
            start="2018-08-01",
            end="2018-08-31",
            expression="2018年8月",
            as_of_date="2018-12-31",
        ),
        scope=Scope(role="merchant", seller_id=SELLER_A),
    )
    turn.meta["intent"] = intent

    # SQL for August window (planner will also fetch baseline; same seller filter OK for both)
    aug_sql = f"""
SELECT oi.seller_id, SUM(oi.price) AS gmv
FROM olist.v_order_items oi
WHERE oi.seller_id = '{SELLER_A}'
  AND oi.is_canceled_or_unavailable = FALSE
  AND oi.order_purchase_timestamp >= TIMESTAMP '2018-08-01'
  AND oi.order_purchase_timestamp < TIMESTAMP '2018-09-01'
GROUP BY oi.seller_id
""".strip()
    llm = FixedSqlLLM(aug_sql)
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: _fake_pi_session(),
    )
    _install_fixed_llm(monkeypatch, llm)

    with connect_app() as conn:
        olist_before = _olist_snapshot(conn)
        merchant_before = _merchant_counts(conn)

    state = run_pi_loop(
        turn,
        intent,
        settings=get_settings(),
        tool_driver=FakePiDriver(tool_names=["analyze_ops"], conflicting_prose=None),
    )
    assert state.pi_started is True
    assert any(c.get("tool_name") == "analyze_ops" for c in state.tool_calls)
    tickets = state.result.get("tickets") or []
    assert tickets, (
        f"analyze_ops must materialize pending tickets via outer loop; "
        f"status={state.result.get('status')} answer={state.result.get('answer')!r} "
        f"meta={state.result.get('meta')}"
    )
    pending_ids = [int(t["id"]) for t in tickets if t.get("id") is not None]
    assert pending_ids, "tickets must be persisted with ids"

    with connect_app() as conn:
        # Domain tables unchanged while pending (execution_tickets may grow)
        after_pending = _merchant_counts(conn)
        assert after_pending["title_drafts"] == merchant_before["title_drafts"]
        assert after_pending["followups"] == merchant_before["followups"]
        assert after_pending["price_plans"] == merchant_before["price_plans"]
        assert after_pending["action_items"] == merchant_before["action_items"]
        assert after_pending["execution_tickets"] >= merchant_before["execution_tickets"] + len(pending_ids)
        for tid in pending_ids:
            st = conn.execute(
                "SELECT status FROM merchant.execution_tickets WHERE id = %s", (tid,)
            ).fetchone()["status"]
            assert st == "pending_approval"

    # Reject each ticket produced by the loop
    for tid in pending_ids:
        res = client.post(
            f"/tickets/{tid}/decision",
            json={"decision": "reject", "role": "merchant", "seller_id": SELLER_A},
        )
        assert res.status_code == 200, res.text
        assert res.json()["ticket"]["status"] == "rejected"

    with connect_app() as conn:
        after_reject = _merchant_counts(conn)
        assert after_reject["title_drafts"] == merchant_before["title_drafts"]
        assert after_reject["followups"] == merchant_before["followups"]
        assert after_reject["price_plans"] == merchant_before["price_plans"]
        assert after_reject["action_items"] == merchant_before["action_items"]
        assert _olist_snapshot(conn) == olist_before
        for tid in pending_ids:
            st = conn.execute(
                "SELECT status FROM merchant.execution_tickets WHERE id = %s", (tid,)
            ).fetchone()["status"]
            assert st == "rejected"
    clear_turn(turn.turn_id)


def test_olist_full_table_snapshot_stable_across_outer_loop_query(monkeypatch: pytest.MonkeyPatch):
    """Olist official tables: full-table count + content hash unchanged after outer-loop query."""
    _require_db()
    turn = bind_turn(role="merchant", seller_id=SELLER_A, question="2018年商品销售额", as_of_date="2018-12-31")
    intent = Intent(
        route=Route.query,
        metrics=["gmv"],
        time_range=TimeRange(start="2018-01-01", end="2018-12-31", as_of_date="2018-12-31"),
        scope=Scope(role="merchant", seller_id=SELLER_A),
    )
    turn.meta["intent"] = intent
    llm = FixedSqlLLM(MERCHANT_GMV_SQL)
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: _fake_pi_session(),
    )
    _install_fixed_llm(monkeypatch, llm)
    with connect_app() as conn:
        before = _olist_snapshot(conn)
        assert before["orders"]["count"] == 99441
    state = run_pi_loop(turn, intent, settings=get_settings(), tool_driver=FakePiDriver(conflicting_prose=None))
    assert state.result.get("status") == "ok"
    with connect_app() as conn:
        after = _olist_snapshot(conn)
    assert after == before
    clear_turn(turn.turn_id)


def test_olist_csv_dir_not_deleted():
    d = Path(REPO_ROOT) / "data" / "olist"
    assert d.is_dir()
    assert any(d.glob("*.csv"))
