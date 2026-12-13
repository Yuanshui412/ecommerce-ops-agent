"""Followup evaluation helpers for P1 multi-turn wiring.

Acceptance for 086-090 requires followup_mode=two_turn (real two-turn ask + session_id).
inject mode is for local/dev only and is not acceptance evidence.
"""

from __future__ import annotations

from typing import Any

from ecommerce_ops_agent.config import Settings
from ecommerce_ops_agent.intent.models import Intent
from ecommerce_ops_agent.intent.router import route_question
from ecommerce_ops_agent.pipeline.ask import ask


def run_agent_question(
    q: dict[str, Any],
    *,
    settings: Settings,
    followup_mode: str = "two_turn",
) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """Run one eval question. Returns (out, followup_context_detail, session_id)."""
    tags = q.get("tags") or []
    is_followup = "followup" in tags
    session_id: str | None = None
    detail_ctx: dict[str, Any] | None = None

    if is_followup and followup_mode == "two_turn" and q.get("context"):
        session_id = f"eval-followup-{q['id']}"
        ctx = ask(
            q["context"],
            role=q.get("role") or "ops",
            seller_id=q.get("seller_id"),
            settings=settings,
            session_id=session_id,
        )
        detail_ctx = {
            "id": f"{q['id']}#context",
            "context_status": ctx.get("status"),
            "context_route": ctx.get("route"),
            "context_trace_id": ctx.get("trace_id"),
            "mode": "two_turn",
        }
        out = ask(
            q["question"],
            role=q.get("role") or "ops",
            seller_id=q.get("seller_id"),
            settings=settings,
            session_id=session_id,
        )
        return out, detail_ctx, session_id

    if is_followup and followup_mode == "inject" and q.get("context"):
        prior: Intent = route_question(
            q["context"],
            role=q.get("role") or "ops",
            seller_id=q.get("seller_id"),
            settings=settings,
        )
        session_id = f"eval-inject-{q['id']}"
        out = ask(
            q["question"],
            role=q.get("role") or "ops",
            seller_id=q.get("seller_id"),
            settings=settings,
            session_id=session_id,
            previous_intent=prior,
        )
        detail_ctx = {
            "id": f"{q['id']}#inject",
            "note": "inject mode; not acceptance evidence for 086-090",
            "mode": "inject",
        }
        return out, detail_ctx, session_id

    out = ask(
        q["question"],
        role=q.get("role") or "ops",
        seller_id=q.get("seller_id"),
        settings=settings,
    )
    return out, None, None
