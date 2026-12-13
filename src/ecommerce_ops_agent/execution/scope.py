"""Merchant seller-scope rules shared by decision, executor, and ticket reads."""

from __future__ import annotations

from typing import Any


def _norm(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def merchant_scope_check(
    action_type: str,
    payload: dict[str, Any],
    actor_seller_id: str | None,
) -> tuple[str | None, dict[str, Any]]:
    """Return (error_reason, payload_to_use).

    - Merchant must supply actor_seller_id.
    - If payload.seller_id is set and differs from the merchant: seller_scope_mismatch.
    - If payload.seller_id is missing: for mark_followup / action_item bind the
      merchant's seller_id (written row must not be seller-less); for price_plan /
      title_draft treat as mismatch (schema requires seller_id anyway).
    """
    actor = _norm(actor_seller_id)
    if not actor:
        return "merchant_requires_seller_id", payload
    ps = _norm(payload.get("seller_id"))
    if ps is None:
        if action_type in {"mark_followup", "action_item"}:
            return None, {**payload, "seller_id": actor}
        return "seller_scope_mismatch", payload
    if ps != actor:
        return "seller_scope_mismatch", payload
    return None, payload


def merchant_can_read(payload: dict[str, Any], actor_seller_id: str | None) -> bool:
    actor = _norm(actor_seller_id)
    if not actor:
        return False
    ps = _norm(payload.get("seller_id")) if isinstance(payload, dict) else None
    # Seller-less tickets are not owned by another seller; readable by a merchant.
    return ps is None or ps == actor
