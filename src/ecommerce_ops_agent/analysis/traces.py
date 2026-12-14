"""7.6 Persist analysis_traces (memory + agent_ops)."""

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
class AnalysisTrace:
    analysis_id: str
    question: str | None
    query_trace_ids: list[str]
    findings: list[dict[str, Any]]
    suggestions: list[dict[str, Any]]
    blocked_ungrounded: bool
    status: str
    fail_stage: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    intent: dict[str, Any] | None = None
    turn_id: str | None = None
    pi_started: bool | None = None
    outer_tool_calls: int | None = None
    stop_reason: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


def new_analysis_id() -> str:
    return uuid.uuid4().hex


def save_analysis_trace(trace: AnalysisTrace, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    payload = json_ready(asdict(trace))
    assert isinstance(payload, dict)
    _MEMORY[trace.analysis_id] = payload
    if not settings.database_url:
        return
    try:
        from ecommerce_ops_agent.db import connect_app

        with connect_app(settings) as conn:
            conn.execute(
                """
                INSERT INTO agent_ops.analysis_traces (
                  analysis_id, question, query_trace_ids, findings, suggestions,
                  blocked_ungrounded, status, fail_stage,
                  intent, turn_id, pi_started, outer_tool_calls, stop_reason, tool_calls
                ) VALUES (
                  %(analysis_id)s, %(question)s, %(query_trace_ids)s::jsonb,
                  %(findings)s::jsonb, %(suggestions)s::jsonb,
                  %(blocked_ungrounded)s, %(status)s, %(fail_stage)s,
                  %(intent)s::jsonb, %(turn_id)s, %(pi_started)s, %(outer_tool_calls)s,
                  %(stop_reason)s, %(tool_calls)s::jsonb
                )
                ON CONFLICT (analysis_id) DO UPDATE SET
                  query_trace_ids = EXCLUDED.query_trace_ids,
                  findings = EXCLUDED.findings,
                  suggestions = EXCLUDED.suggestions,
                  blocked_ungrounded = EXCLUDED.blocked_ungrounded,
                  status = EXCLUDED.status,
                  fail_stage = EXCLUDED.fail_stage,
                  intent = COALESCE(EXCLUDED.intent, agent_ops.analysis_traces.intent),
                  turn_id = COALESCE(EXCLUDED.turn_id, agent_ops.analysis_traces.turn_id),
                  pi_started = COALESCE(EXCLUDED.pi_started, agent_ops.analysis_traces.pi_started),
                  outer_tool_calls = COALESCE(EXCLUDED.outer_tool_calls, agent_ops.analysis_traces.outer_tool_calls),
                  stop_reason = COALESCE(EXCLUDED.stop_reason, agent_ops.analysis_traces.stop_reason),
                  tool_calls = COALESCE(EXCLUDED.tool_calls, agent_ops.analysis_traces.tool_calls)
                """,
                {
                    "analysis_id": payload["analysis_id"],
                    "question": payload.get("question"),
                    "query_trace_ids": json.dumps(payload.get("query_trace_ids") or [], ensure_ascii=False),
                    "findings": json.dumps(payload.get("findings") or [], ensure_ascii=False),
                    "suggestions": json.dumps(payload.get("suggestions") or [], ensure_ascii=False),
                    "blocked_ungrounded": bool(payload.get("blocked_ungrounded")),
                    "status": payload.get("status"),
                    "fail_stage": payload.get("fail_stage"),
                    "intent": json.dumps(payload.get("intent"), ensure_ascii=False),
                    "turn_id": payload.get("turn_id"),
                    "pi_started": payload.get("pi_started"),
                    "outer_tool_calls": payload.get("outer_tool_calls"),
                    "stop_reason": payload.get("stop_reason"),
                    "tool_calls": json.dumps(payload.get("tool_calls"), ensure_ascii=False),
                },
            )
            conn.commit()
    except Exception as exc:
        raise RuntimeError(f"failed to write agent_ops.analysis_traces: {exc}") from exc


_ANALYSIS_COLS = [
    "analysis_id",
    "question",
    "query_trace_ids",
    "findings",
    "suggestions",
    "blocked_ungrounded",
    "status",
    "fail_stage",
    "created_at",
    "intent",
    "turn_id",
    "pi_started",
    "outer_tool_calls",
    "stop_reason",
    "tool_calls",
]


def get_analysis_trace(analysis_id: str, settings: Settings | None = None) -> dict[str, Any] | None:
    mem = _MEMORY.get(analysis_id)
    if mem:
        return mem
    settings = settings or get_settings()
    if not settings.database_url:
        return None
    try:
        from ecommerce_ops_agent.db import connect_app

        cols_sql = ", ".join(_ANALYSIS_COLS)
        with connect_app(settings) as conn:
            row = conn.execute(
                f"""
                SELECT {cols_sql}
                FROM agent_ops.analysis_traces
                WHERE analysis_id = %s
                """,
                (analysis_id,),
            ).fetchone()
        if not row:
            return None
        mapping = dict(row) if hasattr(row, "keys") else dict(zip(_ANALYSIS_COLS, row))
        return json_ready(mapping)
    except Exception:
        return None


def get_memory_analysis(analysis_id: str) -> dict[str, Any] | None:
    return _MEMORY.get(analysis_id)
