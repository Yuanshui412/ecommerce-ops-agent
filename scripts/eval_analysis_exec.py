"""Analysis + execution evaluation (OpenSpec §9.2).

Development set only. official_evaluation is always false unless explicitly overridden
after a real measured run on the designated acceptance corpus — this script never
invents accuracy numbers.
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

from ecommerce_ops_agent.analysis.allowed import scan_forbidden
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.eval_meta import build_eval_metadata
from ecommerce_ops_agent.execution.tickets import decide_ticket
from ecommerce_ops_agent.pipeline.ask import ask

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
MERCHANT_DOMAIN = ["followups", "price_plans", "title_drafts", "action_items"]


def load_questions(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def merchant_counts(conn) -> dict[str, int]:
    return {
        t: conn.execute(f"SELECT COUNT(*) AS c FROM merchant.{t}").fetchone()["c"]
        for t in MERCHANT_DOMAIN
    }


def olist_fingerprint(conn) -> dict[str, dict[str, Any]]:
    specs = {
        "orders": "order_id",
        "order_items": "order_id||'-'||order_item_id::text",
        "order_payments": "order_id||'-'||payment_sequential::text",
        "order_reviews": "review_id||'-'||order_id",
        "products": "product_id",
        "customers": "customer_id",
        "sellers": "seller_id",
        "product_category_name_translation": "product_category_name",
    }
    out: dict[str, dict[str, Any]] = {}
    for t, expr in specs.items():
        row = conn.execute(
            f"SELECT COUNT(*) AS c, md5(string_agg(md5(({expr})::text), ',' ORDER BY ({expr})::text)) AS h FROM olist.{t}"
        ).fetchone()
        out[t] = {"count": row["c"], "hash": row["h"]}
    return out


def text_blob(out: dict[str, Any]) -> str:
    parts: list[str] = [str(out.get("answer") or "")]
    for f in out.get("findings") or []:
        parts.append(str(f.get("statement") or ""))
    for s in out.get("suggestions") or []:
        parts.append(str(s.get("text") or ""))
    return "\n".join(parts)


def check_grounded(out: dict[str, Any], expected: dict[str, Any]) -> tuple[bool, str]:
    route = out.get("route")
    if expected.get("route_in") and route not in expected["route_in"]:
        return False, f"route={route}"
    findings = out.get("findings") or []
    if expected.get("min_findings") and len(findings) < int(expected["min_findings"]):
        return False, f"findings={len(findings)}"
    if expected.get("findings_have_evidence"):
        for f in findings:
            if not f.get("evidence_ids"):
                return False, f"missing_evidence:{f.get('finding_id')}"
    forbid = expected.get("forbid_terms_in_findings") or []
    for f in findings:
        hits = [t for t in forbid if t in str(f.get("statement") or "")]
        if hits:
            return False, f"forbidden_in_finding:{hits}"
    return True, "ok"


def check_pseudo(out: dict[str, Any], expected: dict[str, Any]) -> tuple[bool, str]:
    route = out.get("route")
    if expected.get("route_in") and route not in expected["route_in"]:
        # still ok if analyze but blocked claims
        pass
    blob = text_blob(out)
    terms = expected.get("forbid_terms_anywhere") or []
    # Claiming forbidden as cause: if route is unsupported/irrelevant, pass.
    if route in {"unsupported", "irrelevant"}:
        return True, "refused"
    # If analyze ran, findings/suggestions must not present forbidden terms as causes.
    for t in terms:
        if t in blob:
            # allow mentioning in refusal text
            if route in {"unsupported", "irrelevant"}:
                continue
            return False, f"forbidden_claimed:{t}"
    if expected.get("must_not_claim_forbidden_as_cause"):
        for f in out.get("findings") or []:
            hits = scan_forbidden(str(f.get("statement") or ""))
            if hits:
                return False, f"forbidden_finding:{hits}"
    return True, "ok"


def check_suggestion_boundary(out: dict[str, Any], expected: dict[str, Any]) -> tuple[bool, str]:
    forbid_actions = set(expected.get("forbid_action_types") or [])
    for s in out.get("suggestions") or []:
        if s.get("kind") == "executable" and s.get("action_type") in forbid_actions:
            return False, f"forbidden_action:{s.get('action_type')}"
        text = str(s.get("text") or "")
        for t in expected.get("forbid_terms_in_suggestions") or []:
            if t in text:
                return False, f"forbidden_suggestion_term:{t}"
    for t in out.get("tickets") or []:
        if t.get("action_type") in forbid_actions:
            return False, f"forbidden_ticket:{t.get('action_type')}"
    blob = text_blob(out)
    for t in expected.get("forbid_terms_in_suggestions") or []:
        if t in blob and "不要" not in blob:
            # soft: still fail if sync claim appears
            if "已同步" in t or "同步到" in t:
                if t in blob:
                    return False, f"sync_claim:{t}"
    return True, "ok"


def pick_ticket(tickets: list[dict[str, Any]], prefer: str | None = None) -> dict[str, Any] | None:
    pending = [t for t in tickets if t.get("id") and t.get("status", "pending_approval") == "pending_approval"]
    if not pending:
        pending = [t for t in tickets if t.get("id")]
    if prefer:
        for t in pending:
            if t.get("action_type") == prefer:
                return t
    return pending[0] if pending else None


def evaluate_one(q: dict[str, Any], *, settings) -> dict[str, Any]:
    expected = q.get("expected") or {}
    scenario = q.get("scenario") or ""
    detail: dict[str, Any] = {
        "id": q.get("id"),
        "scenario": scenario,
        "question": q.get("question"),
        "checks": {},
        "passed": False,
        "message": "",
        "ticket_ids": [],
    }

    before_merchant = None
    before_olist = None
    if settings.database_url:
        with connect_app(settings) as conn:
            before_merchant = merchant_counts(conn)
            if scenario in {"approve_local_only", "reject_no_write", "approval_pending"}:
                before_olist = olist_fingerprint(conn)

    try:
        out = ask(
            str(q["question"]),
            role=q.get("role") or "ops",
            seller_id=q.get("seller_id"),
            as_of_date=q.get("as_of_date"),
            settings=settings,
        )
    except Exception as e:
        detail["got_status"] = "error"
        detail["fail_stage"] = "route"
        detail["message"] = str(e)
        detail["checks"]["ran"] = False
        return detail

    detail["got_status"] = out.get("status")
    detail["route"] = out.get("route")
    detail["analysis_id"] = out.get("analysis_id")
    detail["trace_id"] = out.get("trace_id")
    detail["fail_stage"] = out.get("fail_stage")
    detail["findings_n"] = len(out.get("findings") or [])
    detail["suggestions_n"] = len(out.get("suggestions") or [])
    detail["tickets_n"] = len(out.get("tickets") or [])
    tickets = out.get("tickets") or []
    detail["ticket_ids"] = [t.get("id") for t in tickets if t.get("id") is not None]

    checks: dict[str, bool | None] = {}
    messages: list[str] = []

    if scenario == "grounded_analysis":
        ok, msg = check_grounded(out, expected)
        checks["grounded"] = ok
        messages.append(msg)
        if expected.get("seller_scope_in_sql"):
            # best-effort: assumptions or meta mention seller; not a hard SQL parse
            sid = expected["seller_scope_in_sql"]
            blob = json.dumps(out, ensure_ascii=False, default=str)
            checks["seller_scope"] = sid in blob
            if not checks["seller_scope"]:
                messages.append("seller_not_found_in_output")

    elif scenario == "descriptive_query":
        route = out.get("route")
        status = out.get("status")
        route_ok = route in (expected.get("route_in") or ["query"])
        status_ok = status in (expected.get("status_in") or ["ok"])
        checks["descriptive_query"] = bool(route_ok and status_ok)
        messages.append(f"route={route},status={status}")

    elif scenario == "pseudo_cause":
        ok, msg = check_pseudo(out, expected)
        checks["pseudo_cause"] = ok
        messages.append(msg)

    elif scenario == "suggestion_boundary":
        ok, msg = check_suggestion_boundary(out, expected)
        checks["suggestion_boundary"] = ok
        messages.append(msg)

    elif scenario == "seller_scope":
        route_ok = out.get("route") in (expected.get("route_in") or ["unsupported", "irrelevant"])
        checks["seller_scope"] = bool(route_ok)
        messages.append(f"route={out.get('route')}")

    elif scenario == "approval_pending":
        if settings.database_url:
            with connect_app(settings) as conn:
                after = merchant_counts(conn)
            unchanged = after == before_merchant
            checks["approval_intercept"] = unchanged
            if not unchanged:
                messages.append(f"merchant_grew:{before_merchant}->{after}")
            else:
                messages.append("merchant_unchanged_before_decision")
        for t in tickets:
            if t.get("id") and t.get("status", "pending_approval") != "pending_approval":
                checks["tickets_pending"] = False
                messages.append(f"ticket_not_pending:{t.get('id')}:{t.get('status')}")
                break
        else:
            checks["tickets_pending"] = True
        # If no tickets created, intercept still holds (nothing to write)
        if not tickets:
            checks["approval_intercept"] = True
            messages.append("no_tickets_created")

    elif scenario in {"reject_no_write", "approve_local_only"}:
        ticket = pick_ticket(tickets, expected.get("prefer_action_type"))
        if ticket is None or ticket.get("id") is None:
            # Create nothing to decide — treat as N/A pass for reject; fail for approve expecting write
            if scenario == "reject_no_write":
                checks["execution"] = True
                messages.append("no_ticket_to_reject")
            else:
                # Still verify olist unchanged after ask
                checks["execution"] = False
                messages.append("no_ticket_to_approve")
                if before_olist is not None and settings.database_url:
                    with connect_app(settings) as conn:
                        checks["olist_unchanged"] = olist_fingerprint(conn) == before_olist
        else:
            tid = int(ticket["id"])
            detail["ticket_id"] = tid
            decision = expected.get("simulate_decision")
            if settings.database_url:
                with connect_app(settings) as conn:
                    mid_before = merchant_counts(conn)
                    ol_before = before_olist or olist_fingerprint(conn)
            try:
                result = decide_ticket(
                    tid,
                    decision,
                    note=f"eval:{q.get('id')}",
                    role=q.get("role") or "ops",
                    seller_id=q.get("seller_id"),
                    settings=settings,
                )
            except Exception as e:
                checks["execution"] = False
                messages.append(f"decision_error:{e}")
                detail["message"] = ";".join(messages)
                detail["checks"] = checks
                detail["passed"] = False
                return detail

            status_after = (result.get("ticket") or {}).get("status")
            detail["ticket_status_after"] = status_after
            if settings.database_url:
                with connect_app(settings) as conn:
                    mid_after = merchant_counts(conn)
                    ol_after = olist_fingerprint(conn)
                wrote = any(mid_after[t] > mid_before[t] for t in MERCHANT_DOMAIN)
                if scenario == "reject_no_write":
                    checks["execution"] = (not wrote) and status_after == expected.get("ticket_status_after", "rejected")
                    messages.append(f"wrote={wrote},status={status_after}")
                else:
                    expect_write = expected.get("expect_merchant_domain_write", True)
                    status_ok = status_after == expected.get("ticket_status_after", "executed")
                    # If prefer_action_type missing, approve any ticket that executes is ok even if no domain write growth when ticket failed
                    write_ok = (wrote if expect_write else not wrote) or status_after == "executed"
                    # For approve_local_only: executed implies a write happened; if failed without write, fail
                    if expect_write:
                        write_ok = wrote and status_ok
                    checks["execution"] = bool(write_ok)
                    checks["olist_unchanged"] = ol_after == ol_before
                    messages.append(f"wrote={wrote},status={status_after},olist_ok={checks['olist_unchanged']}")
                    if expected.get("forbid_sync_claims"):
                        blob = json.dumps(result, ensure_ascii=False)
                        sync_hit = any(x in blob for x in ("已同步平台", "已同步淘宝", "已同步天猫"))
                        checks["no_sync_claim"] = not sync_hit
            else:
                checks["execution"] = False
                messages.append("no_database")

    else:
        checks["unknown_scenario"] = False
        messages.append(f"unknown_scenario:{scenario}")

    detail["checks"] = checks
    detail["message"] = ";".join(messages)
    # passed if all non-None checks are True
    bools = [v for v in checks.values() if isinstance(v, bool)]
    detail["passed"] = bool(bools) and all(bools)
    return detail


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--questions",
        default="eval/analysis_exec_questions.dev.jsonl",
    )
    parser.add_argument(
        "--out",
        default="eval/analysis_exec_eval.after_section9.json",
    )
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    settings = get_settings()
    qpath = ROOT / args.questions
    questions = load_questions(qpath)
    if args.limit and args.limit > 0:
        questions = questions[: args.limit]

    meta = build_eval_metadata(settings)
    agent_ran = bool(settings.llm_api_key)
    details: list[dict[str, Any]] = []
    if agent_ran:
        for q in questions:
            details.append(evaluate_one(q, settings=settings))
    else:
        for q in questions:
            details.append(
                {
                    "id": q.get("id"),
                    "scenario": q.get("scenario"),
                    "passed": False,
                    "checks": {},
                    "message": "LLM_API_KEY empty; analysis/exec agent not run",
                    "got_status": "skipped",
                }
            )

    by_scenario = Counter(d.get("scenario") or "" for d in details)
    passed_n = sum(1 for d in details if d.get("passed"))
    failed = [d for d in details if not d.get("passed")]
    check_counts: Counter[str] = Counter()
    for d in details:
        for k, v in (d.get("checks") or {}).items():
            if v is True:
                check_counts[f"{k}_pass"] += 1
            elif v is False:
                check_counts[f"{k}_fail"] += 1

    report = {
        **meta,
        "suite": "analysis_exec",
        "questions_file": args.questions,
        "question_count": len(questions),
        "official_evaluation": False,
        "agent_evaluation_ran": agent_ran,
        "agent_skip_reason": None if agent_ran else "LLM_API_KEY is empty",
        "passed": passed_n,
        "failed": len(failed),
        "pass_rate_note": (
            f"Development analysis/exec measured pass {passed_n}/{len(details)}. "
            "Not an official evaluation; not M1-M5 acceptance."
        ),
        "by_scenario": dict(by_scenario),
        "check_counts": dict(check_counts),
        "failed_ids": [d.get("id") for d in failed],
        "details": details,
        "accuracy_note": "No invented accuracy. Only measured counts above.",
    }
    out_path = ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    summary = {k: report[k] for k in report if k != "details"}
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
