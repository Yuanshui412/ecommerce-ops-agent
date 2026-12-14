"""Persist query_traces to agent_ops when DB is available; else keep in-memory."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.query.json_util import json_ready

_MEMORY: dict[str, dict[str, Any]] = {}


@dataclass
class QueryTrace:
    trace_id: str
    question: str | None
    role: str | None
    seller_id: str | None
    intent: dict[str, Any] | None
    sql: str | None
    validation: dict[str, Any] | None
    retries: int
    status: str
    fail_stage: str | None
    latency_ms: int | None
    result_preview: dict[str, Any] | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    # Agent-loop extensions (nullable / optional for older rows)
    turn_id: str | None = None
    pi_started: bool | None = None
    outer_tool_calls: int | None = None
    stop_reason: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


def new_trace_id() -> str:
    return uuid.uuid4().hex


def save_query_trace(trace: QueryTrace, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    payload = json_ready(asdict(trace))
    assert isinstance(payload, dict)
    _MEMORY[trace.trace_id] = payload
    if not settings.database_url:
        return
    try:
        from ecommerce_ops_agent.db import connect_app

        with connect_app(settings) as conn:
            conn.execute(
                """
                INSERT INTO agent_ops.query_traces (
                  trace_id, question, role, seller_id, intent, sql, validation,
                  retries, status, fail_stage, latency_ms, result_preview,
                  turn_id, pi_started, outer_tool_calls, stop_reason, tool_calls
                ) VALUES (
                  %(trace_id)s, %(question)s, %(role)s, %(seller_id)s,
                  %(intent)s::jsonb, %(sql)s, %(validation)s::jsonb,
                  %(retries)s, %(status)s, %(fail_stage)s, %(latency_ms)s,
                  %(result_preview)s::jsonb,
                  %(turn_id)s, %(pi_started)s, %(outer_tool_calls)s, %(stop_reason)s,
                  %(tool_calls)s::jsonb
                )
                ON CONFLICT (trace_id) DO UPDATE SET
                  sql = EXCLUDED.sql,
                  validation = EXCLUDED.validation,
                  retries = EXCLUDED.retries,
                  status = EXCLUDED.status,
                  fail_stage = EXCLUDED.fail_stage,
                  latency_ms = EXCLUDED.latency_ms,
                  result_preview = EXCLUDED.result_preview,
                  intent = COALESCE(EXCLUDED.intent, agent_ops.query_traces.intent),
                  turn_id = COALESCE(EXCLUDED.turn_id, agent_ops.query_traces.turn_id),
                  pi_started = COALESCE(EXCLUDED.pi_started, agent_ops.query_traces.pi_started),
                  outer_tool_calls = COALESCE(EXCLUDED.outer_tool_calls, agent_ops.query_traces.outer_tool_calls),
                  stop_reason = COALESCE(EXCLUDED.stop_reason, agent_ops.query_traces.stop_reason),
                  tool_calls = COALESCE(EXCLUDED.tool_calls, agent_ops.query_traces.tool_calls)
                """,
                {
                    **payload,
                    "intent": json.dumps(payload.get("intent"), ensure_ascii=False),
                    "validation": json.dumps(payload.get("validation"), ensure_ascii=False),
                    "result_preview": json.dumps(payload.get("result_preview"), ensure_ascii=False),
                    "tool_calls": json.dumps(payload.get("tool_calls"), ensure_ascii=False),
                },
            )
            conn.commit()
    except Exception as exc:
        raise RuntimeError(f"failed to write agent_ops.query_traces: {exc}") from exc


def get_memory_trace(trace_id: str) -> dict[str, Any] | None:
    return _MEMORY.get(trace_id)


_QUERY_TRACE_COLS = [
    "trace_id",
    "question",
    "role",
    "seller_id",
    "intent",
    "sql",
    "validation",
    "retries",
    "status",
    "fail_stage",
    "latency_ms",
    "result_preview",
    "created_at",
    "turn_id",
    "pi_started",
    "outer_tool_calls",
    "stop_reason",
    "tool_calls",
]


def get_query_trace(trace_id: str, settings: Settings | None = None) -> dict[str, Any] | None:
    """Load a trace summary from memory or agent_ops.query_traces."""
    mem = _MEMORY.get(trace_id)
    if mem:
        return mem
    settings = settings or get_settings()
    if not settings.database_url:
        return None
    try:
        from ecommerce_ops_agent.db import connect_app

        cols_sql = ", ".join(_QUERY_TRACE_COLS)
        with connect_app(settings) as conn:
            row = conn.execute(
                f"""
                SELECT {cols_sql}
                FROM agent_ops.query_traces
                WHERE trace_id = %s
                """,
                (trace_id,),
            ).fetchone()
        if not row:
            return None
        mapping = dict(row) if hasattr(row, "keys") else dict(zip(_QUERY_TRACE_COLS, row))
        return json_ready(mapping)
    except Exception:
        return None
