# -*- coding: utf-8 -*-
"""Non-LLM tests for report chartable tables and Pi model default."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ecommerce_ops_agent.agent_loop import pi_cmd
from ecommerce_ops_agent.agent_loop.pi_cmd import build_pi_rpc_command, resolve_pi_model_arg
from ecommerce_ops_agent.agent_loop.report import _build_period_compare_table, generate_ops_report
from ecommerce_ops_agent.agent_loop.result_shape import chart_kind_for_shape, infer_result_shape
from ecommerce_ops_agent.agent_loop.turn import bind_turn, clear_turn, end_turn
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange


def test_chart_kind_mapping():
    assert chart_kind_for_shape("time_trend") == "line"
    assert chart_kind_for_shape("ranking_or_category") == "bar"
    # period_compare is grouped_bar, including a single metric (period + one measure).
    assert chart_kind_for_shape("period_compare") == "grouped_bar"
    assert chart_kind_for_shape(
        "period_compare",
        ["period", "gmv"],
        [{"period": "本期", "gmv": 1}, {"period": "上期", "gmv": 2}],
    ) == "grouped_bar"
    assert chart_kind_for_shape("scalar") == "none"


def test_period_compare_table_from_validated_queries():
    cur = SimpleNamespace(
        status="ok",
        rows=[{"seller_id": "s1", "gmv": 13481}],
        columns=["seller_id", "gmv"],
        sql="SELECT ... current",
        trace_id="t_cur",
    )
    base = SimpleNamespace(
        status="ok",
        rows=[{"seller_id": "s1", "gmv": 11369}],
        columns=["seller_id", "gmv"],
        sql="SELECT ... baseline",
        trace_id="t_base",
    )
    table = _build_period_compare_table(
        metric_id="gmv",
        current_result=cur,
        baseline_result=base,
        current_label="本期",
        baseline_label="上期",
    )
    assert table is not None
    assert table["result_shape"] == "period_compare"
    assert table["chart_kind"] == "grouped_bar"
    assert table["rows"] == [
        {"period": "本期", "gmv": 13481},
        {"period": "上期", "gmv": 11369},
    ]
    # chart values equal rows
    plotted = [r["gmv"] for r in table["rows"]]
    assert plotted == [13481, 11369]


def test_resolve_pi_model_falls_back_to_llm_model(monkeypatch):
    monkeypatch.delenv("ECOM_OPS_PI_MODEL", raising=False)
    from ecommerce_ops_agent.config import Settings, get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    monkeypatch.setenv("LLM_API_BASE", "https://api.deepseek.com")
    get_settings.cache_clear()
    model = resolve_pi_model_arg()
    assert model == "deepseek/deepseek-flash"
    cmd = build_pi_rpc_command()
    assert "--model" in cmd
    assert cmd[cmd.index("--model") + 1] == "deepseek/deepseek-flash"
    get_settings.cache_clear()


def test_resolve_pi_model_override(monkeypatch):
    monkeypatch.setenv("ECOM_OPS_PI_MODEL", "deepseek/custom-model")
    assert resolve_pi_model_arg() == "deepseek/custom-model"


def test_generate_ops_report_includes_chartable_tables(monkeypatch):
    clear_turn("turn-report-chart")
    turn = bind_turn(
        role="merchant",
        seller_id="6560211a19b47992c3666cc44a7e94c0",
        question="请生成2018年7月我店的经营报告，要有图表。",
        as_of_date="2018-08-31",
        turn_id="turn-report-chart",
    )
    intent = Intent(
        route=Route.report,
        metrics=["gmv", "order_count", "aov"],
        time_range=TimeRange(start="2018-07-01", end="2018-07-31", expression="2018年7月", as_of_date="2018-08-31"),
        time_expression="2018年7月",
        scope=Scope(role="merchant", seller_id="6560211a19b47992c3666cc44a7e94c0"),
    )
    turn.meta["intent"] = intent

    calls: list[dict] = []

    def fake_run(self, q_intent, *, question):  # noqa: ANN001
        dims = list(q_intent.dimensions or [])
        mid = (q_intent.metrics or ["gmv"])[0]
        start = q_intent.time_range.start if q_intent.time_range else None
        calls.append({"metric": mid, "dims": dims, "start": start, "question": question})
        if dims == ["category"]:
            return SimpleNamespace(
                status="ok",
                columns=["category", mid],
                rows=[
                    {"category": "watches_gifts", mid: 12301},
                    {"category": "other", mid: 1180},
                ],
                sql="SELECT category...",
                trace_id="tr_cat",
            )
        # baseline June
        if start == "2018-06-01":
            return SimpleNamespace(
                status="ok",
                columns=["seller_id", mid],
                rows=[{"seller_id": "6560211a19b47992c3666cc44a7e94c0", mid: 11369}],
                sql="SELECT baseline...",
                trace_id="tr_base",
            )
        # current KPI
        val = {"gmv": 13481, "order_count": 200, "aov": 83.86}.get(mid, 1)
        return SimpleNamespace(
            status="ok",
            columns=["seller_id", mid],
            rows=[{"seller_id": "6560211a19b47992c3666cc44a7e94c0", mid: val}],
            sql=f"SELECT {mid}...",
            trace_id=f"tr_{mid}",
        )

    class FakeAnalysis:
        def __init__(self, *a, **k):
            pass

        def run(self, intent, *, question):  # noqa: ANN001
            return SimpleNamespace(
                analysis_id="a1",
                findings=[{"text": "ok", "metric_id": "gmv", "value": 13481}],
                suggestions=[],
                tickets=[],
                answer="分析结论（mock）",
                status="ok",
                blocked_ungrounded=False,
                query_trace_ids=[],
            )

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.report.QueryEngine.run",
        fake_run,
        raising=True,
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.report.AnalysisEngine",
        FakeAnalysis,
        raising=True,
    )

    out = generate_ops_report(
        "turn-report-chart",
        {"question": turn.question, "period": "2018年7月"},
        intent=intent,
    )
    end_turn("turn-report-chart")

    assert out["status"] == "ok"
    assert "图表见结构化结果" not in (out.get("answer") or "")
    shapes = {t.get("result_shape") for t in out["tables"]}
    kinds = {t.get("chart_kind") for t in out["tables"]}
    assert "ranking_or_category" in shapes
    assert "period_compare" in shapes
    assert "bar" in kinds
    # single-metric period_compare stays grouped_bar
    compare_kind = next(t for t in out["tables"] if t.get("result_shape") == "period_compare")
    assert compare_kind["chart_kind"] == "grouped_bar"
    assert out.get("chartable_tables")
    assert out.get("chart_kind") in {"bar", "grouped_bar", "line"}
    # chart values from period compare rows
    compare = next(t for t in out["tables"] if t.get("result_shape") == "period_compare")
    assert [r["gmv"] for r in compare["rows"]] == [13481, 11369]
    cat = next(t for t in out["tables"] if t.get("result_shape") == "ranking_or_category")
    assert len(cat["rows"]) >= 2
    assert infer_result_shape(cat["columns"], cat["rows"], intent_dimensions=["category"]) == "ranking_or_category"
