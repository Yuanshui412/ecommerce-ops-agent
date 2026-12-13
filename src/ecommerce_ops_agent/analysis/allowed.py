"""Allowed cause dimensions and forbidden-term scanning (AC-9)."""

from __future__ import annotations

import re
from typing import Any

from ecommerce_ops_agent.metrics.loader import load_forbidden_terms

# Metric ids the analysis planner may pull for cause decomposition.
ALLOWED_CAUSE_METRICS: tuple[str, ...] = (
    "gmv",
    "gmv_with_freight",
    "order_count",
    "units_sold",
    "aov",
    "unit_price",
    "canceled_orders",
    "cancel_rate",
    "unavailable_orders",
    "avg_review_score",
    "review_count",
    "bad_review_count",
    "bad_review_rate",
    "late_delivery_count",
    "late_delivery_rate",
    "avg_delivery_days",
    "customer_count",
    "payment_type_orders",
    "payment_type_value",
)

ALLOWED_BREAKDOWN_DIMENSIONS: tuple[str, ...] = (
    "category",
    "customer_state",
    "payment_type",
    "order_status",
    "seller_id",
    "product_id",
)

# Human-readable allowed cause labels (for prompts / answers).
ALLOWED_CAUSE_LABELS: tuple[str, ...] = (
    "订单量",
    "商品销售额",
    "客单价",
    "件单价",
    "取消与无法履约",
    "类目结构变化",
    "评分与差评",
    "延迟送达与送达天数",
    "客户地区结构",
    "支付方式结构",
)


def _normalize(text: str) -> str:
    return (text or "").lower()


def collect_forbidden_lexicon(data: dict[str, Any] | None = None) -> list[str]:
    data = data or load_forbidden_terms()
    terms: list[str] = []
    for key in ("forbidden_dimensions", "forbidden_terms"):
        for item in data.get(key) or []:
            s = str(item).strip()
            if s and s not in terms:
                terms.append(s)
    # Extra English / common variants used in model drafts
    extras = [
        "traffic",
        "库存",
        "补货",
        "转化率",
        "曝光",
        "竞品价格",
        "广告投放",
        "利润",
        "毛利",
        "退款金额",
        "ROI",
    ]
    for e in extras:
        if e not in terms:
            terms.append(e)
    # Longer phrases first for scanning
    terms.sort(key=len, reverse=True)
    return terms


def scan_forbidden(text: str, lexicon: list[str] | None = None) -> list[str]:
    """Return forbidden terms found in text (case-insensitive for ASCII)."""
    if not text:
        return []
    lex = lexicon or collect_forbidden_lexicon()
    hits: list[str] = []
    # Approximate refund without marker is forbidden; allow if marked 近似
    hay = text
    hay_lower = _normalize(text)
    for term in lex:
        t = term.strip()
        if not t:
            continue
        if t.isascii():
            if re.search(re.escape(t), hay_lower, flags=re.IGNORECASE):
                if t not in hits:
                    hits.append(t)
        else:
            if t in hay:
                if t == "退款金额" and ("近似" in hay or "不支持" in hay):
                    continue
                if t not in hits:
                    hits.append(t)
    return hits


def is_allowed_metric(metric_id: str) -> bool:
    return metric_id in ALLOWED_CAUSE_METRICS


def is_allowed_dimension(dim: str) -> bool:
    return dim in ALLOWED_BREAKDOWN_DIMENSIONS
