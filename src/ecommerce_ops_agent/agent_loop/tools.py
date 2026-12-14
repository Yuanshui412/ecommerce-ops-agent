"""Business tool handlers (localhost HTTP and in-process)."""

from __future__ import annotations

from typing import Any

from ecommerce_ops_agent.agent_loop.constants import (
    BUSINESS_TOOLS,
    TOOL_ANALYZE_OPS,
    TOOL_GENERATE_OPS_REPORT,
    TOOL_LOOKUP_METRIC_CATALOG,
    TOOL_QUERY_METRICS,
)
from ecommerce_ops_agent.agent_loop.result_shape import attach_result_shape
from ecommerce_ops_agent.agent_loop.turn import TurnRejected, reject_model_scope, require_active_turn
from ecommerce_ops_agent.analysis.engine import AnalysisEngine
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Scope
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine


class ToolExecutionError(Exception):
    def __init__(self, message: str, *, error_kind: str = "other", http_status: int = 400):
        super().__init__(message)
        self.error_kind = error_kind
        self.http_status = http_status


def assert_whitelisted(tool_name: str) -> None:
    if tool_name not in BUSINESS_TOOLS:
        raise ToolExecutionError(
            f"tool not in business whitelist: {tool_name}",
            error_kind="bad_parameters",
            http_status=403,
        )


def _prepare(turn_id: str, params: dict[str, Any] | None) -> tuple[Any, dict[str, Any]]:
    binding = require_active_turn(turn_id)
    clean = dict(params or {})
    try:
        reject_model_scope(clean)
    except TurnRejected as exc:
        raise ToolExecutionError(str(exc), error_kind="privilege_violation", http_status=403) from exc
    return binding, clean


def lookup_metric_catalog(turn_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wrap existing YAML metric catalog. Read-only."""
    _prepare(turn_id, params)
    catalog = load_metric_catalog()
    metrics = []
    for mid, m in catalog.metrics.items():
        metrics.append(
            {
                "id": mid,
                "name": getattr(m, "name", None) or mid,
                "description": getattr(m, "description", None),
                "synonyms": list(getattr(m, "synonyms", None) or []),
                "default_filters": getattr(m, "default_filters", None),
            }
        )
    return {"status": "ok", "metrics": metrics, "count": len(metrics)}


def query_metrics(
    turn_id: str,
    params: dict[str, Any] | None = None,
    *,
    intent: Intent | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    binding, clean = _prepare(turn_id, params)
    settings = settings or get_settings()
    catalog = load_metric_catalog()
    llm = LLMClient(settings)
    if intent is None:
        intent = binding.meta.get("intent")
    if intent is None:
        raise ToolExecutionError(
            "query_metrics requires server-built intent",
            error_kind="bad_parameters",
        )
    intent.scope = Scope(role=binding.role, seller_id=binding.seller_id)
    result = QueryEngine(catalog=catalog, llm=llm, settings=settings).run(
        intent, question=binding.question
    )
    payload: dict[str, Any] = {
        "status": result.status,
        "answer": result.answer,
        "sql": result.sql,
        "columns": result.columns,
        "rows": result.rows,
        "trace_id": result.trace_id,
        "fail_stage": result.fail_stage,
        "retries": result.retries,
        "assumptions": result.assumptions if hasattr(result, "assumptions") else None,
    }
    payload = attach_result_shape(
        payload,
        intent=intent.model_dump(mode="json") if intent else None,
    )
    return payload


def analyze_ops(
    turn_id: str,
    params: dict[str, Any] | None = None,
    *,
    intent: Intent | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    binding, clean = _prepare(turn_id, params)
    settings = settings or get_settings()
    catalog = load_metric_catalog()
    llm = LLMClient(settings)
    if intent is None:
        intent = binding.meta.get("intent")
    if intent is None:
        raise ToolExecutionError(
            "analyze_ops requires server-built intent",
            error_kind="bad_parameters",
        )
    intent.scope = Scope(role=binding.role, seller_id=binding.seller_id)
    result = AnalysisEngine(catalog=catalog, llm=llm, settings=settings).run(
        intent, question=binding.question
    )
    return {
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


def dispatch_tool(
    tool_name: str,
    turn_id: str,
    params: dict[str, Any] | None = None,
    *,
    intent: Intent | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    assert_whitelisted(tool_name)
    if tool_name == TOOL_LOOKUP_METRIC_CATALOG:
        return lookup_metric_catalog(turn_id, params)
    if tool_name == TOOL_QUERY_METRICS:
        return query_metrics(turn_id, params, intent=intent, settings=settings)
    if tool_name == TOOL_ANALYZE_OPS:
        return analyze_ops(turn_id, params, intent=intent, settings=settings)
    if tool_name == TOOL_GENERATE_OPS_REPORT:
        from ecommerce_ops_agent.agent_loop.report import generate_ops_report

        return generate_ops_report(turn_id, params, intent=intent, settings=settings)
    raise ToolExecutionError(f"unknown tool {tool_name}", error_kind="bad_parameters")
