# -*- coding: utf-8 -*-
"""Non-LLM: chart axes, period bars, sticky report failure, suggestion filter."""

from __future__ import annotations

import json
from pathlib import Path

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ecommerce_ops_agent.agent_loop.loop_recorder import LoopRecorder, prefer_structured_result
from ecommerce_ops_agent.agent_loop.report import (
    _build_period_compare_table,
    _filter_redundant_chart_suggestions,
    _strip_redundant_chart_advice_lines,
)
from ecommerce_ops_agent.agent_loop.result_shape import chart_kind_for_shape, infer_result_shape
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError
from ecommerce_ops_agent.agent_loop.turn import TurnBinding, clear_turn, end_turn
from ecommerce_ops_agent.api import _run_internal_tool, app
from ecommerce_ops_agent.api import InternalToolRequest


def test_period_compare_single_metric_is_grouped_bar():
    cols = ["period", "gmv"]
    rows = [{"period": "本期", "gmv": 13481}, {"period": "上期", "gmv": 11369}]
    shape = infer_result_shape(cols, rows, compare_with="previous_period")
    assert shape == "period_compare"
    assert chart_kind_for_shape(shape, cols, rows) == "grouped_bar"
    table = _build_period_compare_table(
        metric_id="gmv",
        current_result=SimpleNamespace(status="ok", rows=[{"gmv": 13481}], columns=["gmv"], sql="c", trace_id="a"),
        baseline_result=SimpleNamespace(status="ok", rows=[{"gmv": 11369}], columns=["gmv"], sql="b", trace_id="b"),
        current_label="本期",
        baseline_label="上期",
    )
    assert table is not None
    assert table["chart_kind"] == "grouped_bar"
    assert table["rows"] == rows


def test_filter_chart_suggestions_when_report_already_has_charts():
    suggestions = [
        {"suggestion_id": "s_report_viz", "text": "建议在2018年7月经营报告中加入以下图表：①对比柱状图"},
        {"suggestion_id": "s_ok", "text": "关注客单价下降"},
        {"suggestion_id": "s2", "text": "请加入图表到经营报告"},
        # mentions 经营报告中加入 and 图, but does not ask to add charts: keep
        {"suggestion_id": "s_keep_note", "text": "建议在经营报告中加入 RJ 地区下降原因的说明，并引用已有图表中的数值。"},
        {"suggestion_id": "s_keep_pic", "text": "建议在经营报告中加入新品图片的人工核对结论。"},
    ]
    filtered = _filter_redundant_chart_suggestions(suggestions, has_chartable_tables=True)
    assert [s["suggestion_id"] for s in filtered] == ["s_ok", "s_keep_note", "s_keep_pic"]
    kept = _filter_redundant_chart_suggestions(suggestions, has_chartable_tables=False)
    assert len(kept) == 5


def test_recorder_preserves_failed_report_over_later_ok_query():
    rec = LoopRecorder(role="merchant", seller_id="s1")
    rec.begin_outer_call("generate_ops_report")
    rec.finish_error(
        "generate_ops_report",
        status="failed",
        error_kind="other",
        message="ImportError: chart_kind_for_shape",
    )
    assert rec.preserve_final_result is True
    assert rec.last_structured["status"] == "failed"
    assert rec.last_structured["failed_tool"] == "generate_ops_report"
    # later query "ok" / skipped must not replace final structured result
    rec.begin_outer_call("query_metrics")
    rec.finish_ok(
        "query_metrics",
        {"status": "skipped", "answer": "route=report 不走问数引擎"},
    )
    assert rec.last_structured["status"] == "failed"
    assert "不走问数引擎" not in str(rec.last_structured.get("answer"))
    names = [c["tool_name"] for c in rec.tool_calls]
    assert names == ["generate_ops_report", "query_metrics"]
    assert rec.tool_calls[0]["status"] == "failed"
    assert rec.tool_calls[1]["status"] == "ok"


def test_internal_tool_unexpected_exception_recorded(monkeypatch):
    clear_turn("turn-fail-report")
    binding = TurnBinding(
        turn_id="turn-fail-report",
        role="merchant",
        seller_id="s1",
        question="请生成经营报告，要有图表。",
        as_of_date="2018-08-31",
    )
    # register turn
    from ecommerce_ops_agent.agent_loop import turn as turn_mod

    turn_mod._TURNS[binding.turn_id] = binding  # type: ignore[attr-defined]
    rec = LoopRecorder(role="merchant", seller_id="s1")
    binding.meta["loop_recorder"] = rec
    loop_state = SimpleNamespace(outer_tool_calls=0, tool_calls=[], result={}, stop_reason=None)
    binding.meta["loop_state"] = loop_state

    def boom(*a, **k):
        raise RuntimeError("chart_kind_for_shape missing")

    monkeypatch.setattr("ecommerce_ops_agent.api.dispatch_tool", boom)

    req = MagicMock()
    req.client = SimpleNamespace(host="127.0.0.1")
    body = InternalToolRequest(turn_id="turn-fail-report", params={})
    with pytest.raises(HTTPException) as ei:
        _run_internal_tool("generate_ops_report", body, req)
    assert ei.value.status_code == 500
    assert rec.tool_calls and rec.tool_calls[0]["status"] == "failed"
    assert rec.tool_calls[0]["tool_name"] == "generate_ops_report"
    assert rec.preserve_final_result is True
    assert loop_state.result.get("status") == "failed"
    assert loop_state.result.get("failed_tool") == "generate_ops_report"

    # subsequent query ok must not overwrite
    def ok_query(tool_name, turn_id, params, **kwargs):
        return {"status": "skipped", "answer": "route=report 不走问数引擎"}

    monkeypatch.setattr("ecommerce_ops_agent.api.dispatch_tool", ok_query)
    out = _run_internal_tool("query_metrics", body, req)
    assert out["status"] == "skipped"
    assert loop_state.result.get("status") == "failed"
    assert "不走问数引擎" not in str(loop_state.result.get("answer"))
    assert [c["tool_name"] for c in rec.tool_calls] == [
        "generate_ops_report",
        "query_metrics",
    ]
    end_turn("turn-fail-report")


def test_prefer_structured_keeps_failed_report_payload():
    failed = {
        "status": "failed",
        "answer": "ImportError: chart_kind_for_shape",
        "fail_stage": "agent_tool",
        "error_kind": "other",
        "failed_tool": "generate_ops_report",
        "route": "report",
    }
    out = prefer_structured_result(failed, pi_prose="Pi says ok")
    assert out["status"] == "failed"
    assert out["failed_tool"] == "generate_ops_report"


SAVED_REPORT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "eval_73_Q3_report_rerun_raw.json"


def _saved_report():
    if not SAVED_REPORT.exists():
        pytest.skip("saved report response not present")
    return json.loads(SAVED_REPORT.read_text(encoding="utf-8"))


def test_saved_report_answer_drops_add_chart_advice_when_charts_exist():
    raw = _saved_report()
    before = raw["answer"]
    assert "建议在2018年7月经营报告中加入以下图表" in before
    chartable = [
        t for t in raw["tables"]
        if t.get("status") == "ok" and t.get("chart_kind") in {"line", "bar", "grouped_bar"}
    ]
    assert chartable
    after = _strip_redundant_chart_advice_lines(before, has_chartable_tables=True)
    assert "加入以下图表" not in after
    assert "建议在2018年7月经营报告中加入以下图表" not in after
    # other body content is untouched
    before_lines = before.split(chr(10))
    after_lines = after.split(chr(10))
    removed = [ln for ln in before_lines if ln not in after_lines]
    assert len(removed) == 1
    assert "加入以下图表" in removed[0]
    for ln in before_lines:
        if "加入以下图表" not in ln:
            assert ln in after_lines
    # findings and remaining suggestions in the body stay
    assert "watches_gifts 单类目占本月全店商品销售额约91.3%" in after
    assert "ticket_id=655" in after
    # without charts, nothing is removed
    assert _strip_redundant_chart_advice_lines(before, has_chartable_tables=False) == before

    sug_after = _filter_redundant_chart_suggestions(raw["suggestions"], has_chartable_tables=True)
    assert [s["suggestion_id"] for s in sug_after] == [
        s["suggestion_id"] for s in raw["suggestions"] if s["suggestion_id"] != "s_report_viz"
    ]


def test_saved_report_period_compare_is_grouped_bar():
    raw = _saved_report()
    cmp = next(t for t in raw["tables"] if t["title"] == "gmv_period_compare")
    assert chart_kind_for_shape(cmp["result_shape"], cmp["columns"], cmp["rows"]) == "grouped_bar"
