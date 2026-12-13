"""FastAPI entry. POST /ask covers query + analyze; POST /metrics/query is P1 direct query."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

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
    """Structured metric direct query. Skips NL intent routing; reuses QueryEngine."""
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


@app.get("/traces/{trace_id}")
def get_trace(trace_id: str) -> dict[str, Any]:
    trace = get_query_trace(trace_id)
    if not trace:
        raise HTTPException(status_code=404, detail="trace not found")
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
    }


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
    }


@app.get("/")
def index_page() -> FileResponse:
    index = STATIC_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="static/index.html missing")
    return FileResponse(index)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
