"""Section 9: eval metadata + failure archive (no live LLM)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from ecommerce_ops_agent.eval_meta import build_eval_metadata, load_prompt_versions

ROOT = Path(__file__).resolve().parents[1]


def _af():
    spec = importlib.util.spec_from_file_location(
        "archive_failures",
        ROOT / "scripts" / "archive_failures.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_prompt_versions_loaded():
    data = load_prompt_versions()
    assert data.get("version")
    assert "intent" in (data.get("prompts") or {})


def test_build_eval_metadata_fields():
    meta = build_eval_metadata()
    for key in (
        "generated_at",
        "model_name",
        "metric_catalog_version",
        "prompt_versions",
        "prompt_bundle_version",
    ):
        assert key in meta
    assert meta["metric_catalog_version"] == "0.1.0"
    assert meta["prompt_versions"]["sql_gen"] == "sql_v1"


def test_map_fail_stage_covers_canonical_set():
    af = _af()
    assert af.map_fail_stage("route") == "理解错误"
    assert af.map_fail_stage("validation") == "校验误拦"
    assert af.map_fail_stage("synthesize") == "分析无依据"
    assert af.map_fail_stage("suggestion") == "建议越界"
    assert af.map_fail_stage("approval") == "审批未拦住写操作"
    assert af.map_fail_stage("execution") == "执行失败"
    assert set(af.CANONICAL_STAGES) >= {
        "理解错误",
        "口径错误",
        "SQL错误",
        "校验误拦",
        "分析无依据",
        "建议越界",
        "审批未拦住写操作",
        "执行失败",
    }


def test_archive_from_synthetic_reports(tmp_path):
    af = _af()
    query = {
        "agent_details": [
            {
                "id": "dev-q-086",
                "behavior_match": False,
                "fail_stage": None,
                "trace_id": "tr-1",
                "got_status": "not_implemented",
                "expected_behavior": "answer",
            },
            {
                "id": "dev-q-010",
                "behavior_match": True,
                "numeric_compared": True,
                "numeric_match": False,
                "fail_stage": "sql",
                "trace_id": "tr-2",
            },
        ]
    }
    analysis = {
        "details": [
            {
                "id": "ae-015",
                "passed": False,
                "scenario": "suggestion_boundary",
                "fail_stage": None,
                "analysis_id": "an-1",
                "ticket_ids": [9],
                "checks": {"suggestion_boundary": False},
                "message": "forbidden_action",
            },
            {
                "id": "ae-019",
                "passed": False,
                "scenario": "reject_no_write",
                "analysis_id": "an-2",
                "ticket_id": 10,
                "checks": {"execution": False, "approval_intercept": False},
            },
        ]
    }
    qp = tmp_path / "q.json"
    ap = tmp_path / "a.json"
    qp.write_text(json.dumps(query), encoding="utf-8")
    ap.write_text(json.dumps(analysis), encoding="utf-8")
    out = tmp_path / "fail.json"
    payload = af.archive_failures(query_report_path=qp, analysis_report_path=ap, out_path=out)
    assert payload["case_count"] == 4
    assert out.exists()
    for c in payload["cases"]:
        assert c.get("question_id")
        assert c.get("trace_id") or c.get("analysis_id") or c.get("ticket_id") or c.get("ticket_ids")
    assert any(payload["by_fail_stage"]["理解错误"])
    assert any(payload["by_fail_stage"]["SQL错误"])
    assert any(payload["by_fail_stage"]["建议越界"])
    assert any(payload["by_fail_stage"]["审批未拦住写操作"])


def test_cases_helpers_ignore_passes():
    af = _af()
    assert af.cases_from_query_report({"agent_details": [{"id": "x", "behavior_match": True}]}) == []
    assert af.cases_from_analysis_report({"details": [{"id": "y", "passed": True, "checks": {}}]}) == []


def test_analysis_questions_file_min_size_and_coverage():
    path = ROOT / "eval" / "analysis_exec_questions.dev.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) >= 30
    scenarios = {r["scenario"] for r in rows}
    for need in (
        "grounded_analysis",
        "pseudo_cause",
        "suggestion_boundary",
        "approval_pending",
        "reject_no_write",
        "approve_local_only",
    ):
        assert need in scenarios
