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
                  blocked_ungrounded, status, fail_stage
                ) VALUES (
                  %(analysis_id)s, %(question)s, %(query_trace_ids)s::jsonb,
                  %(findings)s::jsonb, %(suggestions)s::jsonb,
                  %(blocked_ungrounded)s, %(status)s, %(fail_stage)s
                )
                ON CONFLICT (analysis_id) DO UPDATE SET
                  query_trace_ids = EXCLUDED.query_trace_ids,
                  findings = EXCLUDED.findings,
                  suggestions = EXCLUDED.suggestions,
                  blocked_ungrounded = EXCLUDED.blocked_ungrounded,
                  status = EXCLUDED.status,
                  fail_stage = EXCLUDED.fail_stage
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
                },
            )
            conn.commit()
    except Exception as exc:
        raise RuntimeError(f"failed to write agent_ops.analysis_traces: {exc}") from exc


def get_analysis_trace(analysis_id: str, settings: Settings | None = None) -> dict[str, Any] | None:
    mem = _MEMORY.get(analysis_id)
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
                SELECT analysis_id, question, query_trace_ids, findings, suggestions,
                       blocked_ungrounded, status, fail_stage, created_at
                FROM agent_ops.analysis_traces
                WHERE analysis_id = %s
                """,
                (analysis_id,),
            ).fetchone()
        if not row:
            return None
        mapping = dict(row) if hasattr(row, "keys") else None
        return json_ready(mapping) if mapping else None
    except Exception:
        return None


def get_memory_analysis(analysis_id: str) -> dict[str, Any] | None:
    return _MEMORY.get(analysis_id)
