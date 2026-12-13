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
                  retries, status, fail_stage, latency_ms, result_preview
                ) VALUES (
                  %(trace_id)s, %(question)s, %(role)s, %(seller_id)s,
                  %(intent)s::jsonb, %(sql)s, %(validation)s::jsonb,
                  %(retries)s, %(status)s, %(fail_stage)s, %(latency_ms)s,
                  %(result_preview)s::jsonb
                )
                ON CONFLICT (trace_id) DO UPDATE SET
                  sql = EXCLUDED.sql,
                  validation = EXCLUDED.validation,
                  retries = EXCLUDED.retries,
                  status = EXCLUDED.status,
                  fail_stage = EXCLUDED.fail_stage,
                  latency_ms = EXCLUDED.latency_ms,
                  result_preview = EXCLUDED.result_preview
                """,
                {
                    **payload,
                    "intent": json.dumps(payload.get("intent"), ensure_ascii=False),
                    "validation": json.dumps(payload.get("validation"), ensure_ascii=False),
                    "result_preview": json.dumps(payload.get("result_preview"), ensure_ascii=False),
                },
            )
            conn.commit()
    except Exception as exc:
        # Memory copy is retained, but a configured database must not hide a failed write.
        raise RuntimeError(f"failed to write agent_ops.query_traces: {exc}") from exc


def get_memory_trace(trace_id: str) -> dict[str, Any] | None:
    return _MEMORY.get(trace_id)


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

        with connect_app(settings) as conn:
            row = conn.execute(
                """
                SELECT trace_id, question, role, seller_id, intent, sql, validation,
                       retries, status, fail_stage, latency_ms, result_preview, created_at
                FROM agent_ops.query_traces
                WHERE trace_id = %s
                """,
                (trace_id,),
            ).fetchone()
        if not row:
            return None
        mapping = dict(row) if hasattr(row, "keys") else None
        if mapping is None:
            cols = [
                "trace_id", "question", "role", "seller_id", "intent", "sql", "validation",
                "retries", "status", "fail_stage", "latency_ms", "result_preview", "created_at",
            ]
            mapping = dict(zip(cols, row))
        return json_ready(mapping)
    except Exception:
        return None
