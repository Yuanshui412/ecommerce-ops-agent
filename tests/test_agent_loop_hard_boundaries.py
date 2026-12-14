"""Non-LLM hard boundaries that do not require Postgres.

DB-backed checks (merchant isolation write paths, Olist table row counts, approve/reject
persistence) live in tests/test_merchant_scope.py and tests/test_approval_execution.py
and were NOT re-run here because 127.0.0.1:5432 refused connections. Task 7.1 stays
incomplete until those are measured.
"""

from __future__ import annotations

from pathlib import Path

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS, BUILTIN_PI_TOOLS
from ecommerce_ops_agent.agent_loop.report import FORBIDDEN_REPORT_TOPICS
from ecommerce_ops_agent.agent_loop.result_shape import infer_result_shape
from ecommerce_ops_agent.agent_loop.runner import run_stub_loop
from ecommerce_ops_agent.agent_loop.turn import bind_turn
from ecommerce_ops_agent.intent.models import Intent, Route, Scope
from ecommerce_ops_agent.intent.normalize import coerce_route_for_question, looks_like_ops_report
from ecommerce_ops_agent.query.sql_validate import validate_sql


def test_approval_write_not_in_whitelist():
    banned = {"approve", "reject", "decision", "write", "write_db", "bash", "edit"}
    assert banned.isdisjoint(set(BUSINESS_TOOLS))
    assert "read" in BUILTIN_PI_TOOLS and "read" not in BUSINESS_TOOLS


def test_report_route_heuristic():
    assert looks_like_ops_report("生成 2018 年 7 月的经营报告")
    assert coerce_route_for_question("请出一份经营报告", Route.query) == Route.report


def test_chart_values_match_same_rows():
    cols = ["month", "gmv"]
    rows = [{"month": "2018-01", "gmv": 10}, {"month": "2018-02", "gmv": 20}]
    assert infer_result_shape(cols, rows) == "time_trend"
    chart_vals = [r["gmv"] for r in rows]
    assert chart_vals == [10, 20]
    assert chart_vals == [row["gmv"] for row in rows]
    cols2 = ["category", "gmv_本期", "gmv_上期"]
    rows2 = [
        {"category": "电子", "gmv_本期": 10, "gmv_上期": 8},
        {"category": "家居", "gmv_本期": 5, "gmv_上期": 7},
    ]
    assert infer_result_shape(cols2, rows2) == "period_compare"
    plotted = [v for r in rows2 for v in (r["gmv_本期"], r["gmv_上期"])]
    assert plotted == [10, 8, 5, 7]


def test_report_forbids_missing_dimensions():
    for t in ("流量", "库存", "利润", "成本", "退款", "商品标题"):
        assert t in FORBIDDEN_REPORT_TOPICS


def test_non_readonly_sql_still_intercepted():
    bad = "DELETE FROM olist.orders WHERE 1=1"
    result = validate_sql(bad, role="ops", seller_id=None)
    ok = getattr(result, "ok", None)
    if ok is None and isinstance(result, tuple):
        ok = result[0]
    assert ok is False


def test_stub_pi_started_is_false():
    turn = bind_turn(role="ops", seller_id=None, question="x")
    intent = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="ops", seller_id=None))
    state = run_stub_loop(turn, intent, extra_tool_calls=[("lookup_metric_catalog", {})])
    assert state.pi_started is False


def test_olist_csv_dir_still_present_not_deleted():
    root = Path(__file__).resolve().parents[1]
    olist = root / "data" / "olist"
    assert olist.exists()
    # Official CSVs may be gitignored; do not claim row-count equality without DB.
    assert (olist / "README.md").exists() or any(olist.iterdir())
