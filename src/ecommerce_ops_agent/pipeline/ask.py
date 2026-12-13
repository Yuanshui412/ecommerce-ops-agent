"""Process-local ask entry for query + analyze routes."""

from __future__ import annotations

from typing import Any, Literal

from ecommerce_ops_agent.analysis.engine import AnalysisEngine
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route
from ecommerce_ops_agent.intent.router import build_scope, route_question
from ecommerce_ops_agent.intent.session import SessionStore, get_session_store
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine


def _should_persist_intent(intent: Intent, result_status: str | None) -> bool:
    """Persist only successful query/analyze intents. failed/unsupported/clarify do not overwrite."""
    if intent.route == Route.query and result_status == "ok":
        return True
    if intent.route == Route.analyze and result_status == "ok":
        return True
    return False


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
    # Hard guarantee: scope is always current request.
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

    if intent.route == Route.clarify:
        # Do not overwrite a prior successful intent.
        return {
            **base,
            "status": "clarify",
            "answer": intent.clarify.question if intent.clarify else "需要补充信息",
            "clarification": intent.clarify.model_dump() if intent.clarify else None,
        }
    if intent.route in (Route.unsupported, Route.irrelevant):
        return {
            **base,
            "status": intent.route.value,
            "answer": intent.unsupported_reason or "无法处理该问题",
        }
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
        }

    return {
        **base,
        "status": "not_implemented",
        "answer": f"route={intent.route.value} 尚未在本里程碑实现（执行跟进见第 8 节）。",
    }
