"""Process-local ask entry: intent first; Pi/stub loop for query/analyze/report."""

from __future__ import annotations

from typing import Any, Literal

from ecommerce_ops_agent.agent_loop.runner import loop_trace_fields, run_agent_loop
from ecommerce_ops_agent.agent_loop.turn import bind_turn, end_turn
from ecommerce_ops_agent.analysis.engine import AnalysisEngine
from ecommerce_ops_agent.analysis.traces import (
    AnalysisTrace,
    get_memory_analysis,
    save_analysis_trace,
)
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route
from ecommerce_ops_agent.intent.router import build_scope, route_question
from ecommerce_ops_agent.intent.session import SessionStore, get_session_store
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine
from ecommerce_ops_agent.query.traces import QueryTrace, get_memory_trace, new_trace_id, save_query_trace


def _should_persist_intent(intent: Intent, result_status: str | None) -> bool:
    if intent.route == Route.query and result_status == "ok":
        return True
    if intent.route == Route.analyze and result_status == "ok":
        return True
    if intent.route == Route.report and result_status == "ok":
        return True
    return False


def _routes_start_pi(route: Route) -> bool:
    return route in (Route.query, Route.analyze, Route.report)



def _soft_save_query_trace(tr: QueryTrace, settings: Settings) -> None:
    """Prefer durable write; if DB is down, keep the in-memory copy used by GET /traces."""
    try:
        save_query_trace(tr, settings)
    except Exception:
        from dataclasses import asdict

        from ecommerce_ops_agent.query.json_util import json_ready
        from ecommerce_ops_agent.query.traces import _MEMORY

        payload = json_ready(asdict(tr))
        assert isinstance(payload, dict)
        _MEMORY[tr.trace_id] = payload


def _attach_loop_to_query_trace(
    *,
    trace_id: str | None,
    question: str,
    intent: Intent,
    loop_fields: dict[str, Any],
    settings: Settings,
    status: str = "ok",
) -> str:
    """Ensure a query_traces row carries loop fields (create shell row if needed)."""
    tid = trace_id or new_trace_id()
    existing = get_memory_trace(tid) if trace_id else None
    scope = intent.scope
    base = {
        "question": question,
        "role": scope.role if scope else None,
        "seller_id": scope.seller_id if scope else None,
        "intent": intent.model_dump(mode="json"),
        "sql": None,
        "validation": None,
        "retries": 0,
        "status": status,
        "fail_stage": None,
        "latency_ms": None,
        "result_preview": None,
    }
    if existing:
        base.update(
            {
                "question": existing.get("question") or question,
                "role": existing.get("role") or base["role"],
                "seller_id": (
                    existing.get("seller_id")
                    if existing.get("seller_id") is not None
                    else base["seller_id"]
                ),
                "intent": existing.get("intent") or base["intent"],
                "sql": existing.get("sql"),
                "validation": existing.get("validation"),
                "retries": int(existing.get("retries") or 0),
                "status": existing.get("status") or status,
                "fail_stage": existing.get("fail_stage"),
                "latency_ms": existing.get("latency_ms"),
                "result_preview": existing.get("result_preview"),
            }
        )
        base["intent"] = intent.model_dump(mode="json")
    tr = QueryTrace(
        trace_id=tid,
        question=base["question"],
        role=base["role"],
        seller_id=base["seller_id"],
        intent=base["intent"],
        sql=base["sql"],
        validation=base["validation"],
        retries=int(base["retries"] or 0),
        status=str(base["status"] or status),
        fail_stage=base["fail_stage"],
        latency_ms=base["latency_ms"],
        result_preview=base["result_preview"],
        turn_id=loop_fields.get("turn_id"),
        pi_started=loop_fields.get("pi_started"),
        outer_tool_calls=loop_fields.get("outer_tool_calls"),
        stop_reason=loop_fields.get("stop_reason"),
        tool_calls=list(loop_fields.get("tool_calls") or []),
    )
    _soft_save_query_trace(tr, settings)
    mem = get_memory_trace(tid)
    if mem is not None:
        mem.update(loop_fields)
    return tid


def _attach_loop_to_analysis_trace(
    *,
    analysis_id: str | None,
    question: str,
    intent: Intent,
    loop_fields: dict[str, Any],
    settings: Settings,
    result: dict[str, Any],
) -> None:
    if not analysis_id:
        return
    intent_dump = intent.model_dump(mode="json")
    mem = get_memory_analysis(analysis_id)
    if mem is not None:
        mem.update(loop_fields)
        mem["intent"] = intent_dump
        # Re-persist so DB gets loop + intent columns
        tr = AnalysisTrace(
            analysis_id=analysis_id,
            question=mem.get("question") or question,
            query_trace_ids=list(mem.get("query_trace_ids") or result.get("query_trace_ids") or []),
            findings=list(mem.get("findings") or result.get("findings") or []),
            suggestions=list(mem.get("suggestions") or result.get("suggestions") or []),
            blocked_ungrounded=bool(mem.get("blocked_ungrounded", result.get("blocked_ungrounded"))),
            status=str(mem.get("status") or result.get("status") or "ok"),
            fail_stage=mem.get("fail_stage") or result.get("fail_stage"),
            extra=dict(mem.get("extra") or {}),
            intent=intent_dump,
            turn_id=loop_fields.get("turn_id"),
            pi_started=loop_fields.get("pi_started"),
            outer_tool_calls=loop_fields.get("outer_tool_calls"),
            stop_reason=loop_fields.get("stop_reason"),
            tool_calls=list(loop_fields.get("tool_calls") or []),
        )
        try:
            save_analysis_trace(tr, settings)
        except Exception:
            mem.update(loop_fields)
            mem["intent"] = intent_dump
        return
    tr = AnalysisTrace(
        analysis_id=analysis_id,
        question=question,
        query_trace_ids=list(result.get("query_trace_ids") or []),
        findings=list(result.get("findings") or []),
        suggestions=list(result.get("suggestions") or []),
        blocked_ungrounded=bool(result.get("blocked_ungrounded")),
        status=str(result.get("status") or "ok"),
        fail_stage=result.get("fail_stage"),
        extra={"loop": loop_fields},
        intent=intent_dump,
        turn_id=loop_fields.get("turn_id"),
        pi_started=loop_fields.get("pi_started"),
        outer_tool_calls=loop_fields.get("outer_tool_calls"),
        stop_reason=loop_fields.get("stop_reason"),
        tool_calls=list(loop_fields.get("tool_calls") or []),
    )
    try:
        save_analysis_trace(tr, settings)
    except Exception:
        pass
    mem2 = get_memory_analysis(analysis_id)
    if mem2 is not None:
        mem2.update(loop_fields)
        mem2["intent"] = intent_dump

def ask(
    question: str,
    *,
    role: Literal["merchant", "ops"] = "ops",
    seller_id: str | None = None,
    as_of_date: str | None = None,
    session_id: str | None = None,
    settings: Settings | None = None,
    allow_heuristic_only: bool = False,
    session_store: SessionStore | None = None,
    previous_intent: Intent | None = None,
) -> dict[str, Any]:
    """Ask entry. session_id enables FR-15 reuse of the last successful intent.

    Scope always comes from the current role/seller_id. previous_intent may be
    injected by unit tests; production path loads it from session_store when
    bound_scope matches.

    clarify / unsupported / irrelevant / execute_followup never start Pi.
    query / analyze / report go through the constrained agent loop when enabled.
    """
    settings = settings or get_settings()
    catalog = load_metric_catalog()
    llm = LLMClient(settings)
    store = session_store or get_session_store()
    scope = build_scope(role, seller_id)

    prior = previous_intent
    if prior is None and session_id:
        prior = store.get_reusable_intent(session_id, scope)

    intent = route_question(
        question,
        role=role,
        seller_id=seller_id,
        as_of_date=as_of_date,
        catalog=catalog,
        llm=llm,
        settings=settings,
        allow_heuristic_only=allow_heuristic_only,
        previous_intent=prior,
    )
    intent.scope = scope

    base: dict[str, Any] = {
        "route": intent.route.value,
        "intent": intent.model_dump(mode="json"),
        "assumptions": intent.assumptions,
        "scope": intent.scope.model_dump() if intent.scope else None,
    }
    if session_id:
        base["session_id"] = session_id

    def _maybe_persist(status: str | None) -> None:
        if not session_id:
            return
        if _should_persist_intent(intent, status):
            store.put(session_id, bound_scope=scope, last_intent=intent)

    # Direct returns: never start Pi
    if intent.route == Route.clarify:
        turn = bind_turn(
            role=role,
            seller_id=seller_id,
            question=question,
            as_of_date=as_of_date,
            session_id=session_id,
        )
        loop_fields = {
            "turn_id": turn.turn_id,
            "pi_started": False,
            "outer_tool_calls": 0,
            "stop_reason": None,
            "tool_calls": [],
        }
        tid = _attach_loop_to_query_trace(
            trace_id=None,
            question=question,
            intent=intent,
            loop_fields=loop_fields,
            settings=settings,
            status="clarify",
        )
        end_turn(turn.turn_id)
        return {
            **base,
            "status": "clarify",
            "answer": intent.clarify.question if intent.clarify else "需要补充信息",
            "clarification": intent.clarify.model_dump() if intent.clarify else None,
            "trace_id": tid,
            **loop_fields,
        }
    if intent.route in (Route.unsupported, Route.irrelevant):
        turn = bind_turn(
            role=role,
            seller_id=seller_id,
            question=question,
            as_of_date=as_of_date,
            session_id=session_id,
        )
        loop_fields = {
            "turn_id": turn.turn_id,
            "pi_started": False,
            "outer_tool_calls": 0,
            "stop_reason": None,
            "tool_calls": [],
        }
        tid = _attach_loop_to_query_trace(
            trace_id=None,
            question=question,
            intent=intent,
            loop_fields=loop_fields,
            settings=settings,
            status=intent.route.value,
        )
        end_turn(turn.turn_id)
        return {
            **base,
            "status": intent.route.value,
            "answer": intent.unsupported_reason or "无法处理该问题",
            "trace_id": tid,
            **loop_fields,
        }
    if intent.route == Route.execute_followup:
        turn = bind_turn(
            role=role,
            seller_id=seller_id,
            question=question,
            as_of_date=as_of_date,
            session_id=session_id,
        )
        loop_fields = {
            "turn_id": turn.turn_id,
            "pi_started": False,
            "outer_tool_calls": 0,
            "stop_reason": None,
            "tool_calls": [],
        }
        tid = _attach_loop_to_query_trace(
            trace_id=None,
            question=question,
            intent=intent,
            loop_fields=loop_fields,
            settings=settings,
            status="not_implemented",
        )
        end_turn(turn.turn_id)
        return {
            **base,
            "status": "not_implemented",
            "answer": "route=execute_followup 不启动 Pi，不写库；审批仍只走 POST /tickets/{id}/decision。",
            "trace_id": tid,
            **loop_fields,
        }

    # query / analyze / report
    if _routes_start_pi(intent.route) and getattr(settings, "agent_loop_enabled", True):
        turn = bind_turn(
            role=role,
            seller_id=seller_id,
            question=question,
            as_of_date=as_of_date or settings.as_of_date,
            session_id=session_id,
        )
        state = run_agent_loop(turn, intent, settings=settings)
        loop_fields = loop_trace_fields(state)
        result = dict(state.result or {})
        # Structured Python result wins over any prose
        out = {
            **base,
            **{k: v for k, v in result.items() if k not in {"intent", "scope", "route"}},
            "route": intent.route.value,
            **loop_fields,
        }
        status = out.get("status")
        _maybe_persist(status if isinstance(status, str) else None)

        tid = _attach_loop_to_query_trace(
            trace_id=out.get("trace_id"),
            question=question,
            intent=intent,
            loop_fields=loop_fields,
            settings=settings,
            status=str(status or "ok"),
        )
        out["trace_id"] = tid
        if out.get("analysis_id"):
            _attach_loop_to_analysis_trace(
                analysis_id=out.get("analysis_id"),
                question=question,
                intent=intent,
                loop_fields=loop_fields,
                settings=settings,
                result=out,
            )
        if intent.route == Route.report and "route" not in result:
            out["route"] = "report"
        return out

    # Legacy direct engines when agent loop disabled
    if intent.route == Route.query:
        result = QueryEngine(catalog=catalog, llm=llm, settings=settings).run(
            intent, question=question
        )
        _maybe_persist(result.status)
        return {
            **base,
            "status": result.status,
            "answer": result.answer,
            "sql": result.sql,
            "columns": result.columns,
            "rows": result.rows,
            "trace_id": result.trace_id,
            "fail_stage": result.fail_stage,
            "retries": result.retries,
            "pi_started": False,
        }
    if intent.route == Route.analyze:
        result = AnalysisEngine(catalog=catalog, llm=llm, settings=settings).run(
            intent, question=question
        )
        _maybe_persist(result.status)
        return {
            **base,
            "status": result.status,
            "answer": result.answer,
            "analysis_id": result.analysis_id,
            "findings": result.findings,
            "suggestions": result.suggestions,
            "tickets": result.tickets,
            "query_trace_ids": result.query_trace_ids,
            "trace_id": result.query_trace_ids[0] if result.query_trace_ids else None,
            "assumptions": result.assumptions or intent.assumptions,
            "fail_stage": result.fail_stage,
            "blocked_ungrounded": result.blocked_ungrounded,
            "meta": result.meta,
            "pi_started": False,
        }

    return {
        **base,
        "status": "not_implemented",
        "answer": f"route={intent.route.value} 尚未实现。",
        "pi_started": False,
    }
