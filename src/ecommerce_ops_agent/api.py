"""FastAPI entry. Browser uses product routes; Pi uses localhost /internal/agent-tools/*."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS
from ecommerce_ops_agent.agent_loop.loop_recorder import prefer_structured_result
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError, dispatch_tool
from ecommerce_ops_agent.agent_loop.turn import TurnRejected, get_turn
from ecommerce_ops_agent.analysis.traces import get_analysis_trace
from ecommerce_ops_agent.execution.tickets import TicketDecisionError, decide_ticket, get_ticket
from ecommerce_ops_agent.pipeline.ask import ask
from ecommerce_ops_agent.query.direct import DirectQueryError, run_direct_query
from ecommerce_ops_agent.query.traces import get_query_trace

app = FastAPI(title="ecommerce-ops-agent")

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    role: Literal["merchant", "ops"] = "ops"
    seller_id: str | None = None
    session_id: str | None = None
    as_of_date: str | None = None


class TicketDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = None
    role: Literal["merchant", "ops"] | None = None
    seller_id: str | None = None


class MetricsQueryRequest(BaseModel):
    metric_id: str = Field(min_length=1)
    role: Literal["merchant", "ops"] = "ops"
    seller_id: str | None = None
    time_start: str | None = None
    time_end: str | None = None
    time_expression: str | None = None
    dimensions: list[str] | None = None
    filters: dict[str, Any] | None = None
    order_by: list[str] | None = None
    limit: int | None = None
    as_of_date: str | None = None


class InternalToolRequest(BaseModel):
    turn_id: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


def _client_is_loopback(request: Request) -> bool:
    client = request.client.host if request.client else ""
    return client in {"127.0.0.1", "::1", "localhost", "testclient"}


def _require_loopback(request: Request) -> None:
    if not _client_is_loopback(request):
        raise HTTPException(status_code=403, detail="internal agent tools are localhost-only")


@app.post("/ask")
def post_ask(body: AskRequest) -> dict[str, Any]:
    if body.role == "merchant" and not body.seller_id:
        raise HTTPException(status_code=400, detail="merchant role requires seller_id")
    result = ask(
        body.question,
        role=body.role,
        seller_id=body.seller_id,
        as_of_date=body.as_of_date,
        session_id=body.session_id,
    )
    if body.session_id and "session_id" not in result:
        result["session_id"] = body.session_id
    return result


@app.post("/metrics/query")
def post_metrics_query(body: MetricsQueryRequest) -> dict[str, Any]:
    if body.role == "merchant" and not body.seller_id:
        raise HTTPException(status_code=400, detail="merchant role requires seller_id")
    try:
        intent, result = run_direct_query(
            body.metric_id,
            role=body.role,
            seller_id=body.seller_id,
            time_start=body.time_start,
            time_end=body.time_end,
            time_expression=body.time_expression,
            dimensions=body.dimensions,
            filters=body.filters,
            order_by=body.order_by,
            limit=body.limit,
            as_of_date=body.as_of_date,
        )
    except DirectQueryError as e:
        raise HTTPException(status_code=e.http_status, detail=e.message) from e
    return {
        "status": result.status,
        "route": "query",
        "metric_id": body.metric_id,
        "answer": result.answer,
        "sql": result.sql,
        "columns": result.columns,
        "rows": result.rows,
        "trace_id": result.trace_id,
        "fail_stage": result.fail_stage,
        "retries": result.retries,
        "assumptions": result.assumptions or intent.assumptions,
        "scope": intent.scope.model_dump() if intent.scope else None,
        "intent": intent.model_dump(mode="json"),
        "direct_query": True,
    }


@app.post("/tickets/{ticket_id}/decision")
def post_ticket_decision(ticket_id: int, body: TicketDecisionRequest) -> dict[str, Any]:
    role = body.role or "ops"
    if role == "merchant" and not body.seller_id:
        raise HTTPException(status_code=400, detail="merchant role requires seller_id")
    try:
        return decide_ticket(
            ticket_id,
            body.decision,
            note=body.note,
            role=role,
            seller_id=body.seller_id,
        )
    except TicketDecisionError as e:
        raise HTTPException(status_code=e.http_status, detail=e.reason) from e


@app.get("/tickets/{ticket_id}")
def get_ticket_endpoint(
    ticket_id: int,
    role: Literal["merchant", "ops"] | None = None,
    seller_id: str | None = None,
) -> dict[str, Any]:
    try:
        ticket = get_ticket(ticket_id, role=role, seller_id=seller_id)
    except TicketDecisionError as e:
        raise HTTPException(status_code=e.http_status, detail=e.reason) from e
    if not ticket:
        raise HTTPException(status_code=404, detail="ticket not found")
    return ticket


def _trace_public_fields(trace: dict[str, Any]) -> dict[str, Any]:
    preview = trace.get("result_preview") or {}
    return {
        "trace_id": trace.get("trace_id"),
        "question": trace.get("question"),
        "role": trace.get("role"),
        "seller_id": trace.get("seller_id"),
        "status": trace.get("status"),
        "fail_stage": trace.get("fail_stage"),
        "retries": trace.get("retries"),
        "latency_ms": trace.get("latency_ms"),
        "sql": trace.get("sql"),
        "validation": trace.get("validation"),
        "result_preview": preview,
        "created_at": trace.get("created_at"),
        "intent": trace.get("intent"),
        "turn_id": trace.get("turn_id"),
        "pi_started": trace.get("pi_started"),
        "outer_tool_calls": trace.get("outer_tool_calls"),
        "stop_reason": trace.get("stop_reason"),
        "tool_calls": trace.get("tool_calls"),
    }


@app.get("/traces/{trace_id}")
def get_trace(trace_id: str) -> dict[str, Any]:
    trace = get_query_trace(trace_id)
    if not trace:
        raise HTTPException(status_code=404, detail="trace not found")
    return _trace_public_fields(trace)


@app.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: str) -> dict[str, Any]:
    trace = get_analysis_trace(analysis_id)
    if not trace:
        raise HTTPException(status_code=404, detail="analysis not found")
    return {
        "analysis_id": trace.get("analysis_id"),
        "question": trace.get("question"),
        "status": trace.get("status"),
        "fail_stage": trace.get("fail_stage"),
        "blocked_ungrounded": trace.get("blocked_ungrounded"),
        "query_trace_ids": trace.get("query_trace_ids"),
        "findings": trace.get("findings"),
        "suggestions": trace.get("suggestions"),
        "created_at": trace.get("created_at"),
        "extra": trace.get("extra"),
        "intent": trace.get("intent"),
        "turn_id": trace.get("turn_id"),
        "pi_started": trace.get("pi_started"),
        "outer_tool_calls": trace.get("outer_tool_calls"),
        "stop_reason": trace.get("stop_reason"),
        "tool_calls": trace.get("tool_calls"),
    }


def _sync_loop_state_from_recorder(binding: Any, recorder: Any) -> None:
    loop_state = binding.meta.get("loop_state") if binding is not None else None
    if loop_state is None or recorder is None:
        return
    loop_state.outer_tool_calls = recorder.outer_tool_calls
    loop_state.tool_calls = list(recorder.tool_calls)
    # Always expose recorder's authoritative structured result (may be sticky failure).
    loop_state.result = prefer_structured_result(recorder.last_structured, pi_prose=None)
    if isinstance(loop_state.result, dict):
        loop_state.result["tool_selection"] = "pi_model_http"
        if recorder.preserve_final_result:
            loop_state.result["preserve_final_result"] = True
            loop_state.stop_reason = loop_state.stop_reason or (
                f"terminal tool failure: {recorder.failed_tool_name}"
            )


def _run_internal_tool(tool_name: str, body: InternalToolRequest, request: Request) -> dict[str, Any]:
    _require_loopback(request)
    if tool_name not in BUSINESS_TOOLS:
        raise HTTPException(status_code=404, detail="unknown business tool")
    binding = get_turn(body.turn_id)
    if binding is None:
        raise HTTPException(status_code=400, detail="turn_id invalid or ended")
    recorder = binding.meta.get("loop_recorder")
    try:
        if recorder is not None:
            recorder.begin_outer_call(tool_name)
        # Intent / role / seller_id come from the server-bound turn (meta + binding).
        # Pi must not pass role/seller_id; reject_model_scope runs inside dispatch.
        payload = dispatch_tool(tool_name, body.turn_id, body.params)
        if recorder is not None:
            recorder.finish_ok(tool_name, payload)
            _sync_loop_state_from_recorder(binding, recorder)
        return payload
    except ToolExecutionError as e:
        if recorder is not None and e.error_kind != "tool_limit":
            status = (
                "rejected"
                if e.error_kind in {"privilege_violation", "bad_parameters"}
                else "failed"
            )
            recorder.finish_error(
                tool_name,
                status=status,
                error_kind=e.error_kind,
                message=str(e),
            )
            _sync_loop_state_from_recorder(binding, recorder)
        elif recorder is not None and e.error_kind == "tool_limit":
            _sync_loop_state_from_recorder(binding, recorder)
        raise HTTPException(status_code=e.http_status, detail=str(e)) from e
    except TurnRejected as e:
        if recorder is not None:
            recorder.finish_error(
                tool_name,
                status="rejected",
                error_kind="privilege_violation",
                message=str(e),
            )
            _sync_loop_state_from_recorder(binding, recorder)
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001 — unexpected tool errors must still be traced
        if recorder is not None:
            recorder.finish_error(
                tool_name,
                status="failed",
                error_kind="other",
                message=f"{type(e).__name__}: {e}",
            )
            _sync_loop_state_from_recorder(binding, recorder)
        raise HTTPException(status_code=500, detail=f"internal tool error: {type(e).__name__}: {e}") from e

@app.post("/internal/agent-tools/metric-catalog")
def internal_metric_catalog(body: InternalToolRequest, request: Request) -> dict[str, Any]:
    return _run_internal_tool("lookup_metric_catalog", body, request)


@app.post("/internal/agent-tools/query")
def internal_query(body: InternalToolRequest, request: Request) -> dict[str, Any]:
    return _run_internal_tool("query_metrics", body, request)


@app.post("/internal/agent-tools/analyze")
def internal_analyze(body: InternalToolRequest, request: Request) -> dict[str, Any]:
    return _run_internal_tool("analyze_ops", body, request)


@app.post("/internal/agent-tools/report")
def internal_report(body: InternalToolRequest, request: Request) -> dict[str, Any]:
    return _run_internal_tool("generate_ops_report", body, request)


@app.get("/")
def index_page() -> FileResponse:
    index = STATIC_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="static/index.html missing")
    return FileResponse(index)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
