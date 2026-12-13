"""Heuristic unsupported / irrelevant detection before or after LLM."""

from __future__ import annotations

import re

UNSUPPORTED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"转化率|转化|访客|流量|UV|PV|曝光|点击率|CTR", re.I), "缺少流量/转化类字段，数据不支持"),
    (re.compile(r"库存|补货|剩多少货", re.I), "数据无库存/补货字段，不支持"),
    (re.compile(r"利润|毛利|成本率", re.I), "数据无成本/利润字段，不支持"),
    (re.compile(r"退款金额|退款总额|退了多少钱", re.I), "数据无退款金额记录；若需取消订单近似须明确确认，不能静默当作退款"),
    (re.compile(r"广告投放|投放ROI|竞品", re.I), "数据不支持广告/竞品分析"),
    (re.compile(r"商品名[称叫]|按名称|搜索.*商品", re.I), "Olist 无商品标题，不支持按商品名搜索"),
]

IRRELEVANT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"天气|讲个笑话|你是谁|写首诗"),
]


def detect_unsupported(question: str) -> str | None:
    for pat, reason in UNSUPPORTED_PATTERNS:
        if pat.search(question):
            return reason
    return None


def detect_irrelevant(question: str) -> bool:
    return any(p.search(question) for p in IRRELEVANT_PATTERNS)


_OTHER_SELLER = re.compile(
    r"其他卖家|其它卖家|别的卖家|其他店铺|其它店铺|全平台|所有卖家|全部卖家|各个卖家|每个卖家|哪个卖家|哪家卖家"
)
_SELLER_TOKEN = re.compile(r"sample_s\d+|[0-9a-f]{32}", re.I)


def detect_merchant_cross_seller(question: str, seller_id: str | None) -> str | None:
    """Merchant requests for other sellers or platform-wide seller data."""
    if _OTHER_SELLER.search(question or ""):
        return "无权查看其他卖家的数据"
    if seller_id:
        for token in _SELLER_TOKEN.findall(question or ""):
            if token != seller_id:
                return "无权查看其他卖家的数据"
    return None
