"""7.3 / 7.4 Finding synthesis, grounding validation, forbidden-term filter."""

from __future__ import annotations

from typing import Any

from ecommerce_ops_agent.analysis.allowed import ALLOWED_CAUSE_LABELS, scan_forbidden
from ecommerce_ops_agent.analysis.evidence import (
    EvidenceIndex,
    FindingDraft,
    deterministic_findings,
    validate_finding,
)
from ecommerce_ops_agent.llm.client import LLMClient, LLMError

MAX_SYNTH_RETRIES = 2

_SYSTEM = """你是电商经营分析助手。只能根据提供的取数证据写原因结论。
硬性规则：
1. 每条 finding 必须引用证据里真实出现的 metric_id 与数值；不得编造数字。
2. 原因维度仅允许：""" + "、".join(ALLOWED_CAUSE_LABELS) + """。
3. 禁止提及：流量、转化率、曝光、库存、补货、竞品价格、广告投放、利润/毛利、未标注近似的退款金额。
4. 输出 JSON 对象：{"findings":[{"finding_id":"f1","statement":"...","metric_id":"gmv","cited_value":123.0,"time_start":"YYYY-MM-DD","time_end":"YYYY-MM-DD","relative_change":-0.12,"evidence_ids":["t01:scalar"]}]}
5. relative_change 为小数（如 -0.12 表示 -12%），若无把握可省略该字段。
6. 不要输出建议；只要 findings。
"""


def _parse_drafts(payload: dict[str, Any]) -> list[FindingDraft]:
    raw = payload.get("findings") or []
    drafts: list[FindingDraft] = []
    if not isinstance(raw, list):
        return drafts
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        cited = item.get("cited_value", item.get("value"))
        try:
            cited_f = float(cited) if cited is not None else None
        except (TypeError, ValueError):
            cited_f = None
        rel = item.get("relative_change")
        try:
            rel_f = float(rel) if rel is not None else None
        except (TypeError, ValueError):
            rel_f = None
        drafts.append(
            FindingDraft(
                finding_id=str(item.get("finding_id") or f"m{i+1}"),
                statement=str(item.get("statement") or ""),
                metric_id=str(item.get("metric_id") or ""),
                cited_value=cited_f,
                time_start=(str(item["time_start"]) if item.get("time_start") else None),
                time_end=(str(item["time_end"]) if item.get("time_end") else None),
                relative_change=rel_f,
                evidence_ids=[str(x) for x in (item.get("evidence_ids") or [])],
            )
        )
    return drafts


def _ground_drafts(
    drafts: list[FindingDraft], index: EvidenceIndex
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    kept: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    blocked_ungrounded = False
    for d in drafts:
        ok, reason, matched = validate_finding(d, index)
        if not ok or matched is None:
            blocked_ungrounded = True
            blocked.append({"finding_id": d.finding_id, "reason": reason, "statement": d.statement})
            continue
        kept.append(
            {
                "finding_id": d.finding_id,
                "statement": d.statement,
                "metric_id": d.metric_id,
                "metric_name": matched.metric_name,
                "value": matched.value,
                "cited_value": d.cited_value,
                "relative_change": d.relative_change,
                "time_range": {"start": matched.time_start, "end": matched.time_end},
                "evidence_ids": d.evidence_ids or [matched.evidence_id],
                "query_trace_ids": [matched.query_trace_id] if matched.query_trace_id else [],
                "unit": matched.unit,
            }
        )
    return kept, blocked, blocked_ungrounded


def synthesize_findings(
    *,
    question: str,
    index: EvidenceIndex,
    llm: LLMClient | None,
    assumptions: list[str] | None = None,
) -> dict[str, Any]:
    """Return findings / blocked / flags. Falls back to deterministic findings."""
    det = deterministic_findings(index)
    if llm is None or not getattr(llm, "available", False):
        return {
            "findings": det,
            "blocked": [],
            "blocked_ungrounded": False,
            "synth_source": "deterministic",
            "retries": 0,
        }

    feedback = ""
    last_blocked: list[dict[str, Any]] = []
    blocked_flag = False
    for attempt in range(MAX_SYNTH_RETRIES + 1):
        user = (
            f"用户问题：{question}\n"
            f"假设：{assumptions or []}\n"
            f"取数证据（只能引用这些数值与 metric_id）：\n{index.to_prompt_block()}\n"
            f"{feedback}"
        )
        try:
            payload = llm.chat_json(system=_SYSTEM, user=user, temperature=0.0)
        except LLMError as e:
            return {
                "findings": det,
                "blocked": [{"reason": f"llm_error:{e}"}],
                "blocked_ungrounded": False,
                "synth_source": "deterministic_fallback_llm_error",
                "retries": attempt,
            }
        drafts = _parse_drafts(payload)
        # Pre-drop forbidden before grounding
        cleaned: list[FindingDraft] = []
        for d in drafts:
            hits = scan_forbidden(d.statement)
            if hits:
                last_blocked.append({"finding_id": d.finding_id, "reason": f"forbidden:{','.join(hits)}"})
                blocked_flag = True
                continue
            cleaned.append(d)
        kept, blocked, ung = _ground_drafts(cleaned, index)
        last_blocked.extend(blocked)
        blocked_flag = blocked_flag or ung
        if kept and not blocked:
            return {
                "findings": kept,
                "blocked": last_blocked,
                "blocked_ungrounded": False,
                "synth_source": "llm",
                "retries": attempt,
            }
        if kept:
            # Partial success: keep grounded ones, do not retry forever
            return {
                "findings": kept,
                "blocked": last_blocked,
                "blocked_ungrounded": blocked_flag,
                "synth_source": "llm_partial",
                "retries": attempt,
            }
        feedback = (
            "上次输出全部被拦截。原因："
            + "; ".join(b.get("reason", "") for b in blocked[:8])
            + "。请只输出能在证据中精确匹配数值的结论，且不要出现禁止词。"
        )

    # Exhausted retries with nothing grounded → deterministic
    return {
        "findings": det,
        "blocked": last_blocked,
        "blocked_ungrounded": True if not det else blocked_flag,
        "synth_source": "deterministic_after_retry",
        "retries": MAX_SYNTH_RETRIES,
    }
