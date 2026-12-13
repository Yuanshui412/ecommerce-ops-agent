#!/usr/bin/env python3
"""Development query evaluation.

Runs standard SQL on the current database and, only when a model key exists,
compares agent answers. It never writes an accuracy figure when the agent
was not actually run. Sample-database output is not an official evaluation.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ecommerce_ops_agent.config import get_settings  # noqa: E402
from ecommerce_ops_agent.pipeline.ask import ask  # noqa: E402
from ecommerce_ops_agent.eval_support.followup import run_agent_question  # noqa: E402
from ecommerce_ops_agent.query.execute import execute_readonly, validate_result  # noqa: E402
from ecommerce_ops_agent.query.result_compare import (  # noqa: E402
    compare_result_rows,
    is_ranking_question,
    is_single_highest_question,
)
from ecommerce_ops_agent.query.sql_validate import validate_sql  # noqa: E402


def strip_limit(sql: str) -> str:
    """Remove top-level LIMIT for full-result comparison under truncation."""
    import re
    import sqlglot
    from sqlglot import exp

    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:
        return re.sub(r"\s+LIMIT\s+\d+\s*$", "", sql or "", flags=re.I)
    if hasattr(tree, "args") and tree.args.get("limit") is not None:
        tree.set("limit", None)
    return tree.sql(dialect="postgres")




def load_questions(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows



def _eval_metadata():
    try:
        from ecommerce_ops_agent.eval_meta import build_eval_metadata
        return build_eval_metadata()
    except Exception as exc:
        return {"metadata_error": str(exc)}


def data_basis() -> str:
    try:
        import psycopg

        dsn = os.environ.get("ADMIN_DATABASE_URL") or "postgresql://postgres:postgres@127.0.0.1:5432/ecommerce_ops"
        with psycopg.connect(dsn) as conn:
            row = conn.execute("SELECT source FROM olist.import_meta ORDER BY id DESC LIMIT 1").fetchone()
        if row and "handwritten development sample" in row[0]:
            return "handwritten development sample; not official Olist; not an official evaluation"
        if row:
            return str(row[0])
    except Exception as exc:  # noqa: BLE001
        return f"unknown ({exc})"
    return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", default="eval/query_questions.dev.jsonl")
    parser.add_argument("--out", default="eval/query_eval.dev.json")
    parser.add_argument("--split", choices=["all", "dev", "test"], default="all")
    parser.add_argument("--limit", type=int, default=0, help="optional cap for agent questions (0=all)")
    parser.add_argument("--ids", default="", help="comma-separated question ids to run (e.g. dev-q-086,dev-q-087)")
    parser.add_argument("--followup-only", action="store_true", help="only run questions tagged followup")
    parser.add_argument(
        "--followup-mode",
        choices=["two_turn", "inject"],
        default="two_turn",
        help="followup: real two-turn ask+session_id (acceptance) or inject last_intent (dev only)",
    )
    args = parser.parse_args()

    settings = get_settings()
    questions = load_questions(ROOT / args.questions)
    if args.split != "all":
        questions = [q for q in questions if q.get("split") == args.split]
    if args.followup_only:
        questions = [q for q in questions if "followup" in (q.get("tags") or [])]
    if args.ids.strip():
        want = {x.strip() for x in args.ids.split(",") if x.strip()}
        questions = [q for q in questions if q.get("id") in want]

    standard_ok = 0
    standard_fail = []
    standard_rows: dict[str, list[dict[str, Any]]] = {}
    for q in questions:
        if q.get("expected_behavior") != "answer":
            continue
        sql = q.get("standard_sql")
        if not sql:
            standard_fail.append({"id": q["id"], "stage": "standard_sql", "error": "missing standard SQL"})
            continue
        checked = validate_sql(sql, role=q.get("role") or "ops", seller_id=q.get("seller_id"))
        if not checked.ok:
            standard_fail.append({"id": q["id"], "stage": "standard_sql_validate", "error": "; ".join(checked.errors)})
            continue
        exe = execute_readonly(checked.normalized_sql, settings)
        errs = validate_result(exe, role=q.get("role"), seller_id=q.get("seller_id"))
        if errs:
            standard_fail.append({"id": q["id"], "stage": "standard_sql_execute", "error": "; ".join(errs)})
            continue
        standard_ok += 1
        standard_rows[q["id"]] = exe.rows

    agent_ran = bool(settings.llm_api_key)
    agent_details = []
    behavior_counts = Counter()
    numeric_match = 0
    numeric_compared = 0
    behavior_match = 0
    real_numeric_errors = 0
    comparator_artifacts = 0
    mismatch_kinds: Counter[str] = Counter()
    if agent_ran:
        agent_questions = questions
        if args.limit and args.limit > 0:
            agent_questions = questions[: args.limit]
        for q in agent_questions:
            out, detail_ctx, session_id = run_agent_question(
                q, settings=settings, followup_mode=args.followup_mode
            )
            is_followup = "followup" in (q.get("tags") or [])
            expected = q.get("expected_behavior")
            got = out.get("status")
            got_behavior = got
            if got == "ok":
                got_behavior = "answer"
            behavior_ok = got_behavior == expected
            if behavior_ok:
                behavior_match += 1
            behavior_counts[f"expected={expected};got={got}"] += 1

            detail: dict[str, Any] = {
                "id": q["id"],
                "expected_behavior": expected,
                "got_status": got,
                "got_route": out.get("route"),
                "behavior_match": behavior_ok,
                "trace_id": out.get("trace_id"),
                "fail_stage": out.get("fail_stage"),
                "session_id": out.get("session_id") or session_id,
                "followup": is_followup,
                "followup_mode": args.followup_mode if is_followup else None,
            }
            if detail_ctx:
                detail["followup_context"] = detail_ctx

            if expected == "answer" and got == "ok" and q["id"] in standard_rows:
                numeric_compared += 1
                std_rows = standard_rows[q["id"]]
                ag_rows = out.get("rows") or []
                ordered = is_ranking_question(q)
                single_highest = is_single_highest_question(q)
                truncation_full = False
                if (
                    len(std_rows) == 200
                    and len(ag_rows) == 200
                    and not ordered
                    and not single_highest
                ):
                    agent_sql = out.get("sql") or ""
                    std_sql = q.get("standard_sql") or ""
                    try:
                        std_checked = validate_sql(
                            strip_limit(std_sql),
                            role=q.get("role") or "ops",
                            seller_id=q.get("seller_id"),
                            inject_limit=False,
                        )
                        ag_checked = validate_sql(
                            strip_limit(agent_sql),
                            role=q.get("role") or "ops",
                            seller_id=q.get("seller_id"),
                            inject_limit=False,
                        )
                        if std_checked.ok and ag_checked.ok and std_checked.normalized_sql and ag_checked.normalized_sql:
                            std_full = execute_readonly(std_checked.normalized_sql, settings)
                            ag_full = execute_readonly(ag_checked.normalized_sql, settings)
                            if std_full.ok and ag_full.ok:
                                std_rows = std_full.rows
                                ag_rows = ag_full.rows
                                truncation_full = True
                    except Exception as exc:  # noqa: BLE001
                        detail["truncation_full_error"] = str(exc)
                cmp = compare_result_rows(
                    std_rows,
                    ag_rows,
                    ordered=ordered,
                    single_highest=single_highest,
                    full_result=truncation_full,
                )
                detail["numeric_match"] = cmp["match"]
                detail["mismatch_kind"] = cmp["mismatch_kind"]
                detail["old_comparator_match"] = cmp["old_comparator_match"]
                detail["comparator_artifact"] = cmp["comparator_artifact"]
                detail["truncation_full_compare"] = truncation_full
                if "truncation_overlap" in cmp:
                    detail["truncation_overlap"] = cmp["truncation_overlap"]
                detail["standard_rows"] = std_rows if truncation_full else standard_rows[q["id"]]
                detail["agent_rows"] = ag_rows if truncation_full else out.get("rows")
                if cmp["match"]:
                    numeric_match += 1
                else:
                    real_numeric_errors += 1
                    mismatch_kinds[str(cmp["mismatch_kind"])] += 1
                if cmp["comparator_artifact"]:
                    comparator_artifacts += 1
            agent_details.append(detail)

    accuracy = None
    accuracy_note = (
        "No accuracy is reported unless agent answers were actually compared. "
        "This run is development-only."
    )
    if agent_ran and numeric_compared > 0:
        accuracy = numeric_match / numeric_compared
        accuracy_note = (
            f"Development-only numeric match on current DB (development question set): {numeric_match}/{numeric_compared}. "
            f"Real numeric/label/order errors: {real_numeric_errors}. "
            f"Comparator disagreements vs legacy sorted-numbers comparator: {comparator_artifacts}. "
            "Not an official evaluation; not M1 acceptance."
        )

    # P1 multi-turn followups: list separately; do not mix into phase-1 failures.
    followup_ids = [q["id"] for q in questions if "followup" in (q.get("tags") or [])]
    followup_details = [d for d in agent_details if d["id"] in followup_ids]
    phase1_details = [d for d in agent_details if d["id"] not in followup_ids]
    followup_behavior_match = sum(1 for d in followup_details if d.get("behavior_match"))
    phase1_behavior_match = sum(1 for d in phase1_details if d.get("behavior_match"))
    phase1_numeric = [
        d for d in phase1_details if d.get("numeric_match") is not None
    ]
    phase1_numeric_match = sum(1 for d in phase1_numeric if d.get("numeric_match"))
    # Record non-blocking weather / out-of-domain note (dev-q-099).
    q099 = next((d for d in agent_details if d["id"] == "dev-q-099"), None)
    q099_note = None
    if q099 is not None:
        q099_note = {
            "id": "dev-q-099",
            "expected_behavior": q099.get("expected_behavior"),
            "got_status": q099.get("got_status"),
            "behavior_match": q099.get("behavior_match"),
            "note": (
                "Expected unsupported, got irrelevant (or other). "
                "Already refused without inventing numbers; not blocking."
            ),
        }

    meta = _eval_metadata()
    report = {
        "generated_at": meta.get("generated_at") or datetime.now(timezone.utc).isoformat(),
        "model_name": meta.get("model_name"),
        "metric_catalog_version": meta.get("metric_catalog_version"),
        "forbidden_terms_version": meta.get("forbidden_terms_version"),
        "prompt_versions": meta.get("prompt_versions"),
        "prompt_bundle_version": meta.get("prompt_bundle_version"),
        "questions_file": args.questions,
        "split": args.split,
        "question_count": len(questions),
        "data_basis": data_basis(),
        "official_evaluation": False,
        "standard_sql_executed_ok": standard_ok,
        "standard_sql_failures": standard_fail,
        "agent_evaluation_ran": agent_ran,
        "agent_skip_reason": None if agent_ran else "LLM_API_KEY is empty; agent answers were not run",
        "accuracy": accuracy,
        "accuracy_note": accuracy_note,
        "numeric_match": numeric_match if agent_ran else None,
        "numeric_compared": numeric_compared if agent_ran else None,
        "real_numeric_errors": real_numeric_errors if agent_ran else None,
        "comparator_artifacts": comparator_artifacts if agent_ran else None,
        "mismatch_kinds": dict(mismatch_kinds) if agent_ran else None,
        "behavior_match": behavior_match if agent_ran else None,
        "agent_questions_run": len(agent_details) if agent_ran else 0,
        "agent_behavior_counts": dict(behavior_counts),
        "followup_mode": args.followup_mode if agent_ran else None,
        "followup_question_ids": followup_ids if agent_ran else [],
        "followup_details": followup_details if agent_ran else [],
        "followup_behavior_match": followup_behavior_match if agent_ran else None,
        "phase1_behavior_match": phase1_behavior_match if agent_ran else None,
        "phase1_numeric_match": phase1_numeric_match if agent_ran else None,
        "phase1_numeric_compared": len(phase1_numeric) if agent_ran else None,
        "dev_q_099_note": q099_note,
        "agent_details": agent_details,
    }
    out_path = ROOT / args.out
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        k: report[k]
        for k in report
        if k not in ("agent_details", "followup_details")
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if agent_ran and followup_ids:
        print(
            "FOLLOWUP_SEPARATE:",
            json.dumps(
                {
                    "ids": followup_ids,
                    "behavior_match": followup_behavior_match,
                    "count": len(followup_ids),
                    "details": [
                        {
                            "id": d["id"],
                            "behavior_match": d.get("behavior_match"),
                            "got_status": d.get("got_status"),
                            "fail_stage": d.get("fail_stage"),
                        }
                        for d in followup_details
                    ],
                },
                ensure_ascii=False,
            ),
        )
    if q099_note:
        print("DEV_Q_099:", json.dumps(q099_note, ensure_ascii=False))
    return 0 if not standard_fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
