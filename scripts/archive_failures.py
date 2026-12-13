"""Export failure cases by fail_stage with back-references to traces."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# Canonical stages required by ops-tracing / evaluation specs
CANONICAL_STAGES = [
    "理解错误",
    "口径错误",
    "SQL错误",
    "校验误拦",
    "分析无依据",
    "建议越界",
    "审批未拦住写操作",
    "执行失败",
]


def map_fail_stage(raw: str | None, *, kind: str | None = None) -> str:
    """Map internal fail_stage / scenario labels to archive stage names."""
    if not raw:
        if kind == "behavior_mismatch":
            return "理解错误"
        return "理解错误"
    s = str(raw)
    table = {
        "route": "理解错误",
        "intent": "理解错误",
        "clarify": "理解错误",
        "metric": "口径错误",
        "catalog": "口径错误",
        "sql_gen": "SQL错误",
        "sql": "SQL错误",
        "execute": "SQL错误",
        "validation": "校验误拦",
        "validate": "校验误拦",
        "fetch": "SQL错误",
        "synthesize": "分析无依据",
        "ungrounded": "分析无依据",
        "suggestion": "建议越界",
        "forbidden": "建议越界",
        "approval": "审批未拦住写操作",
        "write_guard": "审批未拦住写操作",
        "execute_ticket": "执行失败",
        "execution": "执行失败",
        "executor": "执行失败",
    }
    if s in table:
        return table[s]
    for k, v in table.items():
        if k in s.lower():
            return v
    # Chinese passthrough if already canonical
    if s in CANONICAL_STAGES:
        return s
    return s


def cases_from_query_report(report: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for d in report.get("agent_details") or []:
        failed = False
        stage = None
        if d.get("behavior_match") is False:
            failed = True
            stage = map_fail_stage(d.get("fail_stage"), kind="behavior_mismatch")
        if d.get("numeric_compared") and not d.get("numeric_match"):
            failed = True
            stage = map_fail_stage(d.get("fail_stage") or "sql")
        if d.get("got_status") == "failed":
            failed = True
            stage = map_fail_stage(d.get("fail_stage") or "sql")
        if not failed:
            continue
        out.append(
            {
                "suite": "query",
                "question_id": d.get("id"),
                "fail_stage": stage,
                "raw_fail_stage": d.get("fail_stage"),
                "trace_id": d.get("trace_id"),
                "analysis_id": d.get("analysis_id"),
                "ticket_id": d.get("ticket_id"),
                "got_status": d.get("got_status"),
                "expected_behavior": d.get("expected_behavior"),
                "notes": d.get("note") or d.get("mismatch_kind"),
            }
        )
    return out


def cases_from_analysis_report(report: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for d in report.get("details") or []:
        if d.get("passed"):
            continue
        checks = d.get("checks") or {}
        stage = d.get("fail_stage_mapped") or map_fail_stage(d.get("fail_stage"))
        if checks.get("approval_intercept") is False:
            stage = "审批未拦住写操作"
        elif checks.get("suggestion_boundary") is False:
            stage = "建议越界"
        elif checks.get("grounded") is False:
            # Expected analyze but routed to query/clarify => understanding error
            if d.get("route") in {"query", "clarify", "unsupported", "irrelevant"}:
                stage = "理解错误"
            else:
                stage = "分析无依据"
        elif checks.get("pseudo_cause") is False:
            stage = "建议越界"
        elif checks.get("execution") is False:
            stage = "执行失败"
        out.append(
            {
                "suite": "analysis_exec",
                "question_id": d.get("id"),
                "fail_stage": stage,
                "raw_fail_stage": d.get("fail_stage"),
                "trace_id": d.get("trace_id"),
                "analysis_id": d.get("analysis_id"),
                "ticket_ids": d.get("ticket_ids") or ([] if d.get("ticket_id") is None else [d.get("ticket_id")]),
                "ticket_id": d.get("ticket_id"),
                "got_status": d.get("got_status"),
                "scenario": d.get("scenario"),
                "failed_checks": [k for k, v in checks.items() if v is False],
                "notes": d.get("message"),
            }
        )
    return out


def archive_failures(
    *,
    query_report_path: Path | None,
    analysis_report_path: Path | None,
    out_path: Path,
) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    sources: list[str] = []
    if query_report_path and query_report_path.exists():
        report = json.loads(query_report_path.read_text(encoding="utf-8"))
        cases.extend(cases_from_query_report(report))
        sources.append(str(query_report_path))
    if analysis_report_path and analysis_report_path.exists():
        report = json.loads(analysis_report_path.read_text(encoding="utf-8"))
        cases.extend(cases_from_analysis_report(report))
        sources.append(str(analysis_report_path))

    by_stage: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in cases:
        by_stage[c["fail_stage"]].append(c)

    # Ensure all canonical stages appear (empty list if none)
    staged = {s: by_stage.get(s, []) for s in CANONICAL_STAGES}
    for s, items in by_stage.items():
        if s not in staged:
            staged[s] = items

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": sources,
        "canonical_stages": CANONICAL_STAGES,
        "case_count": len(cases),
        "by_fail_stage": staged,
        "cases": cases,
        "note": "Each case includes trace_id / analysis_id / ticket_id when available for backtracking.",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    p = argparse.ArgumentParser(description="Archive eval failures by fail_stage")
    p.add_argument("--query-report", default="")
    p.add_argument("--analysis-report", default="")
    p.add_argument(
        "--out",
        default="eval/failure_archive/failures.after_section9.json",
    )
    args = p.parse_args()
    payload = archive_failures(
        query_report_path=Path(args.query_report) if args.query_report else None,
        analysis_report_path=Path(args.analysis_report) if args.analysis_report else None,
        out_path=ROOT / args.out,
    )
    summary = {
        "out": args.out,
        "case_count": payload["case_count"],
        "stages_present": {k: len(v) for k, v in payload["by_fail_stage"].items() if v},
        "canonical_stage_coverage": {
            s: len(payload["by_fail_stage"].get(s) or []) for s in CANONICAL_STAGES
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
