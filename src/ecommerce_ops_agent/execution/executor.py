"""8.3–8.4 Local merchant executor: approved + not expired + whitelist only."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ecommerce_ops_agent.analysis.suggestions import ALLOWED_ACTIONS, validate_action_payload
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.execution.scope import merchant_scope_check

# Phrases that must never appear in local write receipts / draft text claims
FORBIDDEN_SYNC_PHRASES = (
    "已同步平台",
    "已同步淘宝",
    "已同步天猫",
    "已同步线上店铺",
    "已在平台上架",
    "已真实扣减库存",
)


class ExecutionRejected(Exception):
    """Raised when executor refuses to write (status/expiry/schema/scope)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_ticket_expired(ticket: dict[str, Any], now: datetime | None = None) -> bool:
    expires = _as_aware(ticket.get("expires_at"))
    if expires is None:
        # Missing expires_at: treat as expired to fail closed after migration expectation
        return True
    now = _as_aware(now or _now_utc())
    assert now is not None
    return now >= expires


def _assert_no_sync_claim(text: str) -> None:
    for phrase in FORBIDDEN_SYNC_PHRASES:
        if phrase in text:
            raise ExecutionRejected(f"forbidden_sync_claim:{phrase}")


def _insert_followup(conn: Any, payload: dict[str, Any], basis_refs: Any) -> dict[str, Any]:
    row = conn.execute(
        """
        INSERT INTO merchant.followups (
          object_type, object_id, seller_id, priority, reason_summary, status, basis_refs
        ) VALUES (
          %(object_type)s, %(object_id)s, %(seller_id)s, %(priority)s,
          %(reason_summary)s, 'open', %(basis_refs)s::jsonb
        )
        RETURNING id
        """,
        {
            "object_type": payload["object_type"],
            "object_id": payload["object_id"],
            "seller_id": payload.get("seller_id"),
            "priority": payload.get("priority"),
            "reason_summary": payload["reason_summary"],
            "basis_refs": json.dumps(basis_refs, ensure_ascii=False),
        },
    ).fetchone()
    return {"table": "merchant.followups", "id": int(row["id"] if isinstance(row, dict) else row[0])}


def _insert_price_plan(conn: Any, payload: dict[str, Any], basis_refs: Any) -> dict[str, Any]:
    row = conn.execute(
        """
        INSERT INTO merchant.price_plans (
          product_id, seller_id, proposed_price, currency, basis_refs, active
        ) VALUES (
          %(product_id)s, %(seller_id)s, %(proposed_price)s, %(currency)s,
          %(basis_refs)s::jsonb, TRUE
        )
        RETURNING id
        """,
        {
            "product_id": payload["product_id"],
            "seller_id": payload["seller_id"],
            "proposed_price": payload["proposed_price"],
            "currency": payload.get("currency") or "BRL",
            "basis_refs": json.dumps(basis_refs, ensure_ascii=False),
        },
    ).fetchone()
    return {"table": "merchant.price_plans", "id": int(row["id"] if isinstance(row, dict) else row[0])}


def _insert_title_draft(conn: Any, payload: dict[str, Any], basis_refs: Any) -> dict[str, Any]:
    draft = payload["draft_text"]
    _assert_no_sync_claim(draft)
    # Local new draft only — Olist has no original product titles
    row = conn.execute(
        """
        INSERT INTO merchant.title_drafts (
          product_id, seller_id, draft_text, basis_refs
        ) VALUES (
          %(product_id)s, %(seller_id)s, %(draft_text)s, %(basis_refs)s::jsonb
        )
        RETURNING id
        """,
        {
            "product_id": payload["product_id"],
            "seller_id": payload["seller_id"],
            "draft_text": draft,
            "basis_refs": json.dumps(basis_refs, ensure_ascii=False),
        },
    ).fetchone()
    return {
        "table": "merchant.title_drafts",
        "id": int(row["id"] if isinstance(row, dict) else row[0]),
        "note": "本地新建标题草稿（Olist 无原商品标题），未同步任何平台",
    }


def _insert_action_item(conn: Any, payload: dict[str, Any], basis_refs: Any) -> dict[str, Any]:
    body = payload["body"]
    _assert_no_sync_claim(body)
    row = conn.execute(
        """
        INSERT INTO merchant.action_items (
          body, role, seller_id, status, basis_refs
        ) VALUES (
          %(body)s, %(role)s, %(seller_id)s, 'open', %(basis_refs)s::jsonb
        )
        RETURNING id
        """,
        {
            "body": body,
            "role": payload.get("role"),
            "seller_id": payload.get("seller_id"),
            "basis_refs": json.dumps(basis_refs, ensure_ascii=False),
        },
    ).fetchone()
    return {"table": "merchant.action_items", "id": int(row["id"] if isinstance(row, dict) else row[0])}


_WRITERS = {
    "mark_followup": _insert_followup,
    "price_plan": _insert_price_plan,
    "title_draft": _insert_title_draft,
    "action_item": _insert_action_item,
}


def _load_ticket(conn: Any, ticket_id: int) -> dict[str, Any] | None:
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
    return dict(row) if row else None


def execute_approved_ticket(
    ticket_id: int,
    *,
    settings: Settings | None = None,
    conn: Any | None = None,
    actor_role: str | None = None,
    actor_seller_id: str | None = None,
) -> dict[str, Any]:
    """Execute a ticket that is already approved. Refuses pending/rejected/expired/invalid.

    When conn is provided, caller owns the transaction. Otherwise opens one and commits/rolls back.
    """
    settings = settings or get_settings()
    if not settings.database_url and conn is None:
        raise ExecutionRejected("database_unavailable")

    owns = conn is None
    if owns:
        ctx = connect_app(settings)
        conn = ctx.__enter__()
    try:
        ticket = _load_ticket(conn, ticket_id)
        if not ticket:
            raise ExecutionRejected("ticket_not_found")
        status = str(ticket["status"])
        if status != "approved":
            raise ExecutionRejected(f"status_not_approved:{status}")
        if is_ticket_expired(ticket):
            raise ExecutionRejected("ticket_expired")

        action_type = str(ticket["action_type"])
        if action_type not in ALLOWED_ACTIONS:
            raise ExecutionRejected(f"action_type_not_allowed:{action_type}")

        raw_payload = ticket["payload"]
        if isinstance(raw_payload, str):
            raw_payload = json.loads(raw_payload)
        if not isinstance(raw_payload, dict):
            raise ExecutionRejected("invalid_payload_type")

        try:
            clean = validate_action_payload(action_type, raw_payload)
        except Exception as e:
            raise ExecutionRejected(f"payload_schema:{e}") from e

        # Merchant role writes stay within that seller
        if actor_role == "merchant":
            reason, scoped = merchant_scope_check(action_type, clean, actor_seller_id)
            if reason:
                raise ExecutionRejected(reason)
            if scoped.get("seller_id") != clean.get("seller_id"):
                conn.execute(
                    "UPDATE merchant.execution_tickets SET payload = %s::jsonb WHERE id = %s",
                    (json.dumps(scoped, ensure_ascii=False), ticket_id),
                )
            clean = scoped

        basis_refs = {
            "ticket_id": ticket_id,
            "analysis_id": ticket.get("analysis_id"),
            "basis_summary": ticket.get("basis_summary"),
        }
        writer = _WRITERS[action_type]
        written = writer(conn, clean, basis_refs)

        conn.execute(
            """
            UPDATE merchant.execution_tickets
            SET status = 'executed', executed_at = NOW(), error = NULL
            WHERE id = %s
            """,
            (ticket_id,),
        )

        receipt = {
            "ticket_id": ticket_id,
            "status": "executed",
            "action_type": action_type,
            "written": written,
            "message": "已写入本地商家库；未同步任何电商平台",
        }
        if owns:
            conn.commit()
        return receipt
    except ExecutionRejected as e:
        if owns:
            # Avoid leaving tickets stuck in approved after a refused execute.
            try:
                conn.execute(
                    """
                    UPDATE merchant.execution_tickets
                    SET status = 'failed', executed_at = NOW(), error = %s
                    WHERE id = %s AND status = 'approved'
                    """,
                    (e.reason, ticket_id),
                )
                conn.commit()
            except Exception:
                conn.rollback()
        raise
    except Exception as e:
        if owns:
            try:
                conn.execute(
                    """
                    UPDATE merchant.execution_tickets
                    SET status = 'failed', executed_at = NOW(), error = %s
                    WHERE id = %s AND status = 'approved'
                    """,
                    (str(e), ticket_id),
                )
                conn.commit()
            except Exception:
                conn.rollback()
        raise
    finally:
        if owns:
            ctx.__exit__(None, None, None)


def mark_ticket_failed(conn: Any, ticket_id: int, error: str) -> None:
    conn.execute(
        """
        UPDATE merchant.execution_tickets
        SET status = 'failed', executed_at = NOW(), error = %s
        WHERE id = %s
        """,
        (error, ticket_id),
    )
