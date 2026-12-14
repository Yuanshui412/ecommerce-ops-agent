"""Tool-call record helpers for agent_ops tracing."""

from __future__ import annotations

from typing import Any, Literal

from ecommerce_ops_agent.agent_loop.constants import TOOL_LABELS

ToolStatus = Literal["ok", "rejected", "failed", "stopped"]


def make_tool_call_record(
    *,
    seq: int,
    tool_name: str,
    status: ToolStatus,
    role: str | None,
    seller_id: str | None,
    retry_count: int = 0,
    error_kind: str | None = None,
    related_trace_id: str | None = None,
    related_analysis_id: str | None = None,
    related_ticket_ids: list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "seq": seq,
        "tool_name": tool_name,
        "tool_label": TOOL_LABELS.get(tool_name, tool_name),
        "status": status,
        "retry_count": int(retry_count),
        "error_kind": error_kind,
        "role": role,
        "seller_id": seller_id,
        "related_trace_id": related_trace_id,
        "related_analysis_id": related_analysis_id,
        "related_ticket_ids": list(related_ticket_ids or []),
    }
