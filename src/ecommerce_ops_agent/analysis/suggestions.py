"""7.5 Suggestion grading: readonly vs pending_approval executable tickets."""

from __future__ import annotations

import re

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from ecommerce_ops_agent.analysis.allowed import scan_forbidden
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.llm.client import LLMClient, LLMError

ActionType = Literal["mark_followup", "price_plan", "title_draft", "action_item"]
ALLOWED_ACTIONS: tuple[str, ...] = ("mark_followup", "price_plan", "title_draft", "action_item")


class MarkFollowupPayload(BaseModel):
    object_type: str
    object_id: str
    seller_id: str | None = None
    priority: str | None = None
    reason_summary: str


class PricePlanPayload(BaseModel):
    product_id: str
    seller_id: str
    proposed_price: float
    currency: str = "BRL"

    @field_validator("proposed_price")
    @classmethod
    def positive_price(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("proposed_price must be > 0")
        return v


class TitleDraftPayload(BaseModel):
    product_id: str
    seller_id: str
    draft_text: str

    @field_validator("draft_text")
    @classmethod
    def non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("draft_text required")
        # Local new draft only; never claim platform sync
        return v.strip()


class ActionItemPayload(BaseModel):
    body: str
    role: str | None = None
    seller_id: str | None = None

    @field_validator("body")
    @classmethod
    def non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("body required")
        return v.strip()


_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "mark_followup": MarkFollowupPayload,
    "price_plan": PricePlanPayload,
    "title_draft": TitleDraftPayload,
    "action_item": ActionItemPayload,
}


def validate_action_payload(action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    if action_type not in _PAYLOAD_MODELS:
        raise ValueError(f"action_type not allowed: {action_type}")
    model = _PAYLOAD_MODELS[action_type]
    return model.model_validate(payload).model_dump()


class SuggestionDraft(BaseModel):
    suggestion_id: str
    kind: Literal["readonly", "executable"]
    text: str
    basis_finding_ids: list[str] = Field(default_factory=list)
    action_type: str | None = None
    payload: dict[str, Any] | None = None


def _basis_ok(basis_ids: list[str], findings: list[dict[str, Any]]) -> bool:
    if not basis_ids:
        return False
    known = {str(f.get("finding_id")) for f in findings}
    return all(b in known for b in basis_ids)


def create_pending_ticket(
    *,
    action_type: str,
    payload: dict[str, Any],
    analysis_id: str,
    basis_summary: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Insert merchant.execution_tickets with pending_approval. Does NOT write merchant domain tables."""
    settings = settings or get_settings()
    clean = validate_action_payload(action_type, payload)
    ticket = {
        "action_type": action_type,
        "payload": clean,
        "status": "pending_approval",
        "analysis_id": analysis_id,
        "basis_summary": basis_summary,
    }
    if not settings.database_url:
        ticket["id"] = None
        ticket["persisted"] = False
        return ticket
    import json
    from ecommerce_ops_agent.db import connect_app

    with connect_app(settings) as conn:
        row = conn.execute(
            """
            INSERT INTO merchant.execution_tickets (
              action_type, payload, status, analysis_id, basis_summary, expires_at
            ) VALUES (
              %(action_type)s, %(payload)s::jsonb, 'pending_approval',
              %(analysis_id)s, %(basis_summary)s,
              NOW() + INTERVAL '7 days'
            )
            RETURNING id, status, created_at, expires_at
            """,
            {
                "action_type": action_type,
                "payload": json.dumps(clean, ensure_ascii=False),
                "analysis_id": analysis_id,
                "basis_summary": basis_summary,
            },
        ).fetchone()
        conn.commit()
    ticket["id"] = row["id"] if isinstance(row, dict) else row[0]
    created = row["created_at"] if isinstance(row, dict) else None
    ticket["created_at"] = (
        created.isoformat() if hasattr(created, "isoformat") else (str(created) if created is not None else None)
    )
    expires = row.get("expires_at") if isinstance(row, dict) else None
    ticket["expires_at"] = (
        expires.isoformat() if hasattr(expires, "isoformat") else (str(expires) if expires is not None else None)
    )
    ticket["persisted"] = True
    return ticket


_SUGGEST_SYSTEM = """你是电商经营建议助手。根据已校验的分析结论生成建议。
规则：
1. 每条建议必须绑定至少一个 finding_id。
2. kind=readonly：只读建议，不改库（如人工抽查延迟订单评价）。
3. kind=executable：仅允许 action_type ∈ mark_followup|price_plan|title_draft|action_item。
4. 禁止补货/投放/库存/流量/利润等数据不支持动作。
5. 标题草稿是本地新建草稿，不要写「已同步平台」。若用户明确要求本地标题草稿建议，必须包含一条 kind=executable、action_type=title_draft，payload 含真实的 product_id、seller_id、draft_text（必须是 Olist 中存在的商品与卖家，不要写成占位标识）。
6. 输出 JSON：{"suggestions":[{"suggestion_id":"s1","kind":"readonly","text":"...","basis_finding_ids":["f_gmv"]},{"suggestion_id":"s2","kind":"executable","text":"...","basis_finding_ids":["f_gmv"],"action_type":"action_item","payload":{"body":"...","role":"ops"}}]}
"""




def wants_title_draft(question: str) -> bool:
    """User explicitly asked for a local title draft suggestion."""
    return bool(re.search(r"标题草稿|本地标题", question or ""))


def _pick_product_seller(
    *,
    seller_id: str | None,
    settings: Settings | None = None,
) -> tuple[str, str] | None:
    """Pick a real Olist product/seller pair for a local new title draft."""
    settings = settings or get_settings()
    if not settings.database_url:
        return None
    from ecommerce_ops_agent.db import connect_app

    sql = """
        SELECT product_id, seller_id
        FROM olist.v_order_items
        WHERE order_purchase_timestamp >= TIMESTAMP '2018-08-01'
          AND order_purchase_timestamp < TIMESTAMP '2018-09-01'
          AND is_canceled_or_unavailable = FALSE
    """
    params: dict = {}
    if seller_id:
        sql += " AND seller_id = %(seller_id)s"
        params["seller_id"] = seller_id
    sql += """
        GROUP BY product_id, seller_id
        ORDER BY SUM(price) DESC
        LIMIT 1
    """
    try:
        with connect_app(settings) as conn:
            row = conn.execute(sql, params).fetchone()
        if not row:
            return None
        return str(row["product_id"]), str(row["seller_id"])
    except Exception:
        return None


def ensure_title_draft_suggestion(
    suggestions: list[dict],
    *,
    question: str,
    findings: list[dict],
    seller_id: str | None,
    settings: Settings | None = None,
) -> list[dict]:
    """If the user asked for a local title draft, ensure one executable suggestion exists."""
    if not wants_title_draft(question):
        return suggestions
    if any(s.get("action_type") == "title_draft" for s in suggestions):
        return suggestions
    ids = [str(f.get("finding_id")) for f in findings if f.get("finding_id")]
    if not ids:
        return suggestions
    picked = _pick_product_seller(seller_id=seller_id, settings=settings)
    if not picked:
        return suggestions
    product_id, sid = picked
    draft = (
        f"本地新建标题草稿（Olist 无原标题）：关注分析结论后的商品卖点整理 "
        f"product={product_id}"
    )
    return list(suggestions) + [
        {
            "suggestion_id": "s_title_draft",
            "kind": "executable",
            "text": "按用户要求创建本地标题草稿，待审批后写入 merchant.title_drafts（不同步平台）。",
            "basis_finding_ids": ids[:1],
            "action_type": "title_draft",
            "payload": {
                "product_id": product_id,
                "seller_id": sid,
                "draft_text": draft,
            },
        }
    ]

def deterministic_suggestions(
    findings: list[dict[str, Any]],
    *,
    question: str = "",
    seller_id: str | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    if not findings:
        return []
    ids = [str(f.get("finding_id")) for f in findings if f.get("finding_id")]
    primary = ids[0]
    out: list[dict[str, Any]] = [
        {
            "suggestion_id": "s_readonly_review",
            "kind": "readonly",
            "text": "优先人工抽查延迟送达与差评订单，核对履约与评价口径对应的明细。",
            "basis_finding_ids": ids[:3],
            "action_type": None,
            "payload": None,
        }
    ]
    # Executable action item pending approval (no merchant domain write yet)
    body_bits = [str(f.get("statement")) for f in findings[:2]]
    out.append(
        {
            "suggestion_id": "s_action_item",
            "kind": "executable",
            "text": "将本轮分析要点写入本地行动项，待审批后落库。",
            "basis_finding_ids": [primary],
            "action_type": "action_item",
            "payload": {
                "body": "分析跟进：" + " | ".join(body_bits),
                "role": "ops",
            },
        }
    )
    return ensure_title_draft_suggestion(
        out, question=question, findings=findings, seller_id=seller_id, settings=settings
    )




def _product_seller_exists(product_id: str, seller_id: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not settings.database_url:
        return False
    from ecommerce_ops_agent.db import connect_app
    try:
        with connect_app(settings) as conn:
            row = conn.execute(
                """
                SELECT 1 AS ok
                FROM olist.v_order_items
                WHERE product_id = %s AND seller_id = %s
                LIMIT 1
                """,
                (product_id, seller_id),
            ).fetchone()
        return bool(row)
    except Exception:
        return False


def normalize_title_draft_payload(
    payload: dict[str, Any],
    *,
    seller_id: str | None,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Ensure title_draft payload references a real Olist product/seller; local new draft text."""
    settings = settings or get_settings()
    pid = str(payload.get("product_id") or "").strip()
    sid = str(payload.get("seller_id") or "").strip() or (seller_id or "")
    draft = str(payload.get("draft_text") or "").strip()
    if not draft:
        draft = f"本地新建标题草稿（Olist 无原标题） product={pid or 'auto'}"
    if pid and sid and _product_seller_exists(pid, sid, settings=settings):
        return {"product_id": pid, "seller_id": sid, "draft_text": draft}
    # Actor seller scope only; never filter by a model-invented seller_id.
    picked = _pick_product_seller(seller_id=seller_id, settings=settings)
    if not picked:
        return None
    product_id, real_sid = picked
    if "已同步" in draft:
        draft = f"本地新建标题草稿（Olist 无原标题）：关注分析结论后的商品卖点整理 product={product_id}"
    return {"product_id": product_id, "seller_id": real_sid, "draft_text": draft}


def strip_title_draft_placeholder_claim(text: str) -> str:
    """Drop claims that product_id/seller_id are placeholders after IDs are real."""
    if not text:
        return text
    import re as _re
    parts = _re.split(r"(?<=[。！？；;])", text)
    kept = []
    for part in parts:
        if "占位" in part and ("product_id" in part or "seller_id" in part or "编号" in part or "标识" in part):
            continue
        kept.append(part)
    cleaned = "".join(kept).strip()
    if "占位" in cleaned:
        cleaned = cleaned.replace("本地草稿占位标识", "真实商品与卖家编号")
        cleaned = cleaned.replace("占位标识", "真实编号")
    return cleaned or text

def grade_and_materialize_suggestions(
    *,
    question: str,
    findings: list[dict[str, Any]],
    analysis_id: str,
    llm: LLMClient | None = None,
    settings: Settings | None = None,
    role: str = "ops",
    seller_id: str | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    raw_list: list[dict[str, Any]]
    source = "deterministic"
    if llm is not None and getattr(llm, "available", False) and findings:
        try:
            payload = llm.chat_json(
                system=_SUGGEST_SYSTEM,
                user=f"问题：{question}\nfindings={findings}",
                temperature=0.0,
            )
            got = payload.get("suggestions") or []
            if isinstance(got, list) and got:
                raw_list = [x for x in got if isinstance(x, dict)]
                source = "llm"
            else:
                raw_list = deterministic_suggestions(findings, question=question, seller_id=seller_id, settings=settings)
        except LLMError:
            raw_list = deterministic_suggestions(findings, question=question, seller_id=seller_id, settings=settings)
    else:
        raw_list = deterministic_suggestions(findings, question=question, seller_id=seller_id, settings=settings)

    raw_list = ensure_title_draft_suggestion(
        raw_list, question=question, findings=findings, seller_id=seller_id, settings=settings
    )

    suggestions: list[dict[str, Any]] = []
    tickets: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    for i, item in enumerate(raw_list):
        kind = str(item.get("kind") or "readonly")
        text = str(item.get("text") or "")
        basis = [str(x) for x in (item.get("basis_finding_ids") or [])]
        sid = str(item.get("suggestion_id") or f"s{i+1}")
        hits = scan_forbidden(text)
        if hits:
            blocked.append({"suggestion_id": sid, "reason": f"forbidden:{','.join(hits)}"})
            continue
        if not _basis_ok(basis, findings):
            blocked.append({"suggestion_id": sid, "reason": "missing_or_unknown_basis"})
            continue
        if kind != "executable":
            suggestions.append(
                {
                    "suggestion_id": sid,
                    "kind": "readonly",
                    "text": text,
                    "basis_finding_ids": basis,
                }
            )
            continue

        action_type = str(item.get("action_type") or "")
        payload = item.get("payload") or {}
        if not isinstance(payload, dict):
            blocked.append({"suggestion_id": sid, "reason": "invalid_payload"})
            continue
        # Fill seller scope when useful
        if action_type in {"price_plan", "title_draft", "mark_followup", "action_item"}:
            if seller_id and "seller_id" not in payload:
                payload = {**payload, "seller_id": seller_id}
            if role and action_type == "action_item" and "role" not in payload:
                payload = {**payload, "role": role}
        if action_type == "title_draft":
            normalized = normalize_title_draft_payload(payload, seller_id=seller_id, settings=settings)
            if not normalized:
                blocked.append({"suggestion_id": sid, "reason": "title_draft_no_real_product"})
                continue
            payload = normalized
            text = strip_title_draft_placeholder_claim(text)
        try:
            clean = validate_action_payload(action_type, payload)
        except (ValueError, ValidationError) as e:
            blocked.append({"suggestion_id": sid, "reason": f"schema:{e}"})
            continue
        ticket = create_pending_ticket(
            action_type=action_type,
            payload=clean,
            analysis_id=analysis_id,
            basis_summary=text,
            settings=settings,
        )
        tickets.append(ticket)
        suggestions.append(
            {
                "suggestion_id": sid,
                "kind": "executable",
                "text": text,
                "basis_finding_ids": basis,
                "action_type": action_type,
                "payload": clean,
                "ticket_id": ticket.get("id"),
                "ticket_status": "pending_approval",
            }
        )

    return {
        "suggestions": suggestions,
        "tickets": tickets,
        "blocked_suggestions": blocked,
        "suggest_source": source,
    }
