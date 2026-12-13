"""8.7 Persist agent_ops.execution_traces linked to analysis/query traces."""

from __future__ import annotations

import json
from typing import Any

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.query.json_util import json_ready


def related_trace_ids_for_analysis(analysis_id: str | None, settings: Settings | None = None) -> list[str]:
    if not analysis_id:
        return []
    settings = settings or get_settings()
    if not settings.database_url:
        return []
    with connect_app(settings) as conn:
        row = conn.execute(
            "SELECT query_trace_ids FROM agent_ops.analysis_traces WHERE analysis_id = %s",
            (analysis_id,),
        ).fetchone()
    if not row:
        return []
    raw = row["query_trace_ids"] if isinstance(row, dict) else row[0]
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    return []


def write_execution_trace(
    *,
    ticket_id: int,
    decision: str,
    payload: dict[str, Any] | None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
    analysis_id: str | None = None,
    related_trace_ids: list[str] | None = None,
    settings: Settings | None = None,
    conn: Any | None = None,
) -> int | None:
    """Insert one execution_traces row. Pass conn to join an open transaction."""
    settings = settings or get_settings()
    if related_trace_ids is None:
        related_trace_ids = related_trace_ids_for_analysis(analysis_id, settings=settings)

    params = {
        "ticket_id": ticket_id,
        "decision": decision,
        "payload": json.dumps(json_ready(payload) or {}, ensure_ascii=False),
        "result": json.dumps(json_ready(result) or {}, ensure_ascii=False) if result is not None else None,
        "error": error,
        "analysis_id": analysis_id,
        "related_trace_ids": json.dumps(related_trace_ids, ensure_ascii=False),
    }
    sql = """
        INSERT INTO agent_ops.execution_traces (
          ticket_id, decision, payload, result, error, analysis_id, related_trace_ids
        ) VALUES (
          %(ticket_id)s, %(decision)s, %(payload)s::jsonb,
          %(result)s::jsonb, %(error)s, %(analysis_id)s, %(related_trace_ids)s::jsonb
        )
        RETURNING id
    """

    if conn is not None:
        row = conn.execute(sql, params).fetchone()
        return int(row["id"] if isinstance(row, dict) else row[0])

    if not settings.database_url:
        return None
    with connect_app(settings) as c:
        row = c.execute(sql, params).fetchone()
        c.commit()
        return int(row["id"] if isinstance(row, dict) else row[0])
