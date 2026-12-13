"""8.1–8.2 execution_tickets state machine and decision API logic."""

from __future__ import annotations

import json
from typing import Any, Literal

from ecommerce_ops_agent.analysis.suggestions import ALLOWED_ACTIONS, validate_action_payload
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.execution.executor import (
    ExecutionRejected,
    execute_approved_ticket,
    is_ticket_expired,
    mark_ticket_failed,
)
from ecommerce_ops_agent.execution.scope import merchant_can_read, merchant_scope_check
from ecommerce_ops_agent.execution.traces import related_trace_ids_for_analysis, write_execution_trace
from ecommerce_ops_agent.query.json_util import json_ready

Decision = Literal["approve", "reject"]

VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending_approval": {"approved", "rejected"},
    "approved": {"executed", "failed"},
    "rejected": set(),
    "executed": set(),
    "failed": set(),
}


class TicketDecisionError(Exception):
    def __init__(self, reason: str, http_status: int = 400):
        super().__init__(reason)
        self.reason = reason
        self.http_status = http_status


def _row_to_ticket(row: Any) -> dict[str, Any]:
    d = dict(row)
    payload = d.get("payload")
    if isinstance(payload, str):
        try:
            d["payload"] = json.loads(payload)
        except json.JSONDecodeError:
            pass
    for key in ("created_at", "decided_at", "executed_at", "expires_at"):
        val = d.get(key)
        if hasattr(val, "isoformat"):
            d[key] = val.isoformat()
    return json_ready(d)  # type: ignore[return-value]


def get_ticket(
    ticket_id: int,
    settings: Settings | None = None,
    *,
    role: str | None = None,
    seller_id: str | None = None,
) -> dict[str, Any] | None:
    """Read a ticket. With role=merchant, another seller's ticket raises
    TicketDecisionError(seller_scope_mismatch, 403) and no payload is returned."""
    ticket = _get_ticket_raw(ticket_id, settings=settings)
    if ticket is None or role != "merchant":
        return ticket
    if not seller_id:
        raise TicketDecisionError("merchant_requires_seller_id", http_status=400)
    payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
    if not merchant_can_read(payload, seller_id):
        raise TicketDecisionError("seller_scope_mismatch", http_status=403)
    return ticket


def _get_ticket_raw(ticket_id: int, settings: Settings | None = None) -> dict[str, Any] | None:
    settings = settings or get_settings()
    if not settings.database_url:
        return None
    with connect_app(settings) as conn:
        row = conn.execute(
            """
            SELECT id, action_type, payload, status, analysis_id, basis_summary,
                   decision_note, created_at, decided_at, executed_at, error, expires_at
            FROM merchant.execution_tickets
            WHERE id = %s
            """,
            (ticket_id,),
        ).fetchone()
    return _row_to_ticket(row) if row else None


def decide_ticket(
    ticket_id: int,
    decision: Decision,
    *,
    note: str | None = None,
    role: str | None = None,
    seller_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Apply approve/reject. Reject never writes merchant domain tables.
    Approve sets approved then runs executor in the same transaction path.
    """
    settings = settings or get_settings()
    if not settings.database_url:
        raise TicketDecisionError("database_unavailable", http_status=503)
    if decision not in ("approve", "reject"):
        raise TicketDecisionError("decision_must_be_approve_or_reject")

    with connect_app(settings) as conn:
        row = conn.execute(
            """
            SELECT id, action_type, payload, status, analysis_id, basis_summary,
                   decision_note, created_at, decided_at, executed_at, error, expires_at
            FROM merchant.execution_tickets
            WHERE id = %s
            FOR UPDATE
            """,
            (ticket_id,),
        ).fetchone()
        if not row:
            raise TicketDecisionError("ticket_not_found", http_status=404)
        ticket = dict(row)
        status = str(ticket["status"])
        if status != "pending_approval":
            raise TicketDecisionError(f"not_pending:{status}")

        analysis_id = ticket.get("analysis_id")
        related = related_trace_ids_for_analysis(analysis_id, settings=settings)
        raw_payload = ticket["payload"]
        if isinstance(raw_payload, str):
            raw_payload = json.loads(raw_payload)
        payload_dict = raw_payload if isinstance(raw_payload, dict) else {}

        # Merchant scope applies to reject exactly as to approve.
        scoped = payload_dict
        if role == "merchant":
            reason, scoped = merchant_scope_check(str(ticket["action_type"]), payload_dict, seller_id)
            if reason:
                raise TicketDecisionError(reason, http_status=403 if reason == "seller_scope_mismatch" else 400)

        if decision == "reject":
            conn.execute(
                """
                UPDATE merchant.execution_tickets
                SET status = 'rejected', decided_at = NOW(), decision_note = %s
                WHERE id = %s
                """,
                (note, ticket_id),
            )
            trace_id = write_execution_trace(
                ticket_id=ticket_id,
                decision="reject",
                payload=payload_dict,
                result={"wrote": False, "message": "已拒绝，未写入商家库"},
                error=None,
                analysis_id=analysis_id,
                related_trace_ids=related,
                settings=settings,
                conn=conn,
            )
            conn.commit()
            updated = _get_ticket_raw(ticket_id, settings=settings)
            return {
                "ticket": updated,
                "decision": "reject",
                "wrote": False,
                "execution_result": None,
                "execution_trace_id": trace_id,
                "message": "已拒绝，未写入商家库",
            }

        # approve path
        if is_ticket_expired(ticket):
            raise TicketDecisionError("ticket_expired")

        action_type = str(ticket["action_type"])
        if action_type not in ALLOWED_ACTIONS:
            raise TicketDecisionError(f"action_type_not_allowed:{action_type}")
        try:
            validate_action_payload(action_type, payload_dict)
        except Exception as e:
            raise TicketDecisionError(f"payload_schema:{e}") from e

        if role == "merchant" and scoped.get("seller_id") != payload_dict.get("seller_id"):
            # Missing seller_id on followup/action_item is bound to this merchant.
            conn.execute(
                "UPDATE merchant.execution_tickets SET payload = %s::jsonb WHERE id = %s",
                (json.dumps(scoped, ensure_ascii=False), ticket_id),
            )
            payload_dict = scoped

        conn.execute(
            """
            UPDATE merchant.execution_tickets
            SET status = 'approved', decided_at = NOW(), decision_note = %s
            WHERE id = %s
            """,
            (note, ticket_id),
        )
        decision_trace_id = write_execution_trace(
            ticket_id=ticket_id,
            decision="approve",
            payload=payload_dict,
            result={"phase": "approved", "message": "已批准，开始本地执行"},
            analysis_id=analysis_id,
            related_trace_ids=related,
            settings=settings,
            conn=conn,
        )

        try:
            receipt = execute_approved_ticket(
                ticket_id,
                settings=settings,
                conn=conn,
                actor_role=role,
                actor_seller_id=seller_id,
            )
        except ExecutionRejected as e:
            mark_ticket_failed(conn, ticket_id, e.reason)
            exec_trace_id = write_execution_trace(
                ticket_id=ticket_id,
                decision="approve",
                payload=payload_dict,
                result={"wrote": False},
                error=e.reason,
                analysis_id=analysis_id,
                related_trace_ids=related,
                settings=settings,
                conn=conn,
            )
            conn.commit()
            updated = _get_ticket_raw(ticket_id, settings=settings)
            return {
                "ticket": updated,
                "decision": "approve",
                "wrote": False,
                "execution_result": {"status": "failed", "error": e.reason},
                "execution_trace_id": exec_trace_id,
                "decision_trace_id": decision_trace_id,
                "message": f"批准后执行被拒绝：{e.reason}",
            }
        except Exception as e:
            mark_ticket_failed(conn, ticket_id, str(e))
            exec_trace_id = write_execution_trace(
                ticket_id=ticket_id,
                decision="approve",
                payload=payload_dict,
                result={"wrote": False},
                error=str(e),
                analysis_id=analysis_id,
                related_trace_ids=related,
                settings=settings,
                conn=conn,
            )
            conn.commit()
            updated = _get_ticket_raw(ticket_id, settings=settings)
            return {
                "ticket": updated,
                "decision": "approve",
                "wrote": False,
                "execution_result": {"status": "failed", "error": str(e)},
                "execution_trace_id": exec_trace_id,
                "decision_trace_id": decision_trace_id,
                "message": f"批准后执行失败：{e}",
            }

        exec_trace_id = write_execution_trace(
            ticket_id=ticket_id,
            decision="approve",
            payload=payload_dict,
            result=receipt,
            analysis_id=analysis_id,
            related_trace_ids=related,
            settings=settings,
            conn=conn,
        )
        conn.commit()
        updated = _get_ticket_raw(ticket_id, settings=settings)
        return {
            "ticket": updated,
            "decision": "approve",
            "wrote": True,
            "execution_result": receipt,
            "execution_trace_id": exec_trace_id,
            "decision_trace_id": decision_trace_id,
            "message": receipt.get("message") or "已写入本地商家库",
        }
