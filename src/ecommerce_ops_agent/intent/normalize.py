"""Normalize unstable model intent JSON before Pydantic validation."""

from __future__ import annotations

import re
from typing import Any

from ecommerce_ops_agent.intent.models import Route
from ecommerce_ops_agent.metrics.loader import MetricCatalog

# Common model aliases that are not catalog ids / synonyms.
METRIC_ALIASES: dict[str, str] = {
    "sales_amount": "gmv",
    "goods_sales_amount": "gmv",
    "sales": "gmv",
    "gmv_amount": "gmv",
    "revenue": "gmv",
    "turnover": "gmv",
    "商品销售金额": "gmv",
    "销售额": "gmv",
}


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if item is None:
                continue
            if isinstance(item, str):
                s = item.strip()
                if s:
                    out.append(s)
            else:
                out.append(str(item))
        return out
    if isinstance(value, str):
        s = value.strip()
        return [s] if s else []
    return [str(value)]


def _as_str_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        # Model sometimes returns [] instead of {}
        return {}
    return {}


def normalize_intent_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerce empty/null/list/string shape differences before IntentModelOutput validation."""
    data = dict(raw)
    data["metrics"] = _as_str_list(data.get("metrics"))
    data["dimensions"] = _as_str_list(data.get("dimensions"))
    data["order_by"] = _as_str_list(data.get("order_by"))
    data["analysis_focus"] = _as_str_list(data.get("analysis_focus"))
    data["assumptions"] = _as_str_list(data.get("assumptions"))
    data["clarify_options"] = _as_str_list(data.get("clarify_options"))
    data["filters"] = _as_str_dict(data.get("filters"))

    # limit: null ok; string digits -> int
    lim = data.get("limit")
    if isinstance(lim, str) and lim.strip().isdigit():
        data["limit"] = int(lim.strip())
    elif lim is not None and not isinstance(lim, int):
        data["limit"] = None

    for key in ("time_expression", "time_start", "time_end", "clarify_question", "unsupported_reason"):
        val = data.get(key)
        if val is not None and not isinstance(val, str):
            data[key] = str(val)

    return data


_TIME_HINT = re.compile(
    r"(?:"
    r"20\d{2}"
    r"|去年|今年|本年|本月|上月|上个月|下个月|这月|当月"
    r"|最近|过去|此前|上周|本周|昨天|今日|今天|昨晚"
    r"|\d+\s*天|\d+\s*个?月|\d+\s*周"
    r"|上个季度|上一季度|上季度|本季度|这个季度|这季度|下个季度|下一季度|下季度|季度"
    r"|Q[1-4]|第[一二三四1-4]季度|上半年|下半年|年初|年底|全年"
    r"|january|february|march|april|may|june|july|august|september|october|november|december"
    r"|last\s+month|last\s+quarter|this\s+quarter|last\s+\d+\s+days|past\s+\d+"
    r")",
    re.IGNORECASE,
)


def question_has_time_hint(question: str) -> bool:
    """True only when the user question itself mentions time."""
    return bool(_TIME_HINT.search(question or ""))


_CAUSE_ANALYSIS = re.compile(
    r"(为什么|为啥|原因|怎么回事|如何影响|如何提升|怎么处理|怎么改进|怎么优化|根因|归因)",
)

_DESCRIPTIVE_QUERY = re.compile(
    r"(趋势|按月|按周|按日|按年|排名|排行|top\s*\d+|最高|最低|比较|对比|各卖家|各品类|各类目|各州|分布|拆分|按.+看)",
    re.IGNORECASE,
)


def looks_like_cause_analysis(question: str) -> bool:
    return bool(_CAUSE_ANALYSIS.search(question or ""))


def looks_like_descriptive_query(question: str) -> bool:
    """Trend / ranking / comparison / dimension breakdown — should be query, not analyze."""
    q = question or ""
    if looks_like_cause_analysis(q):
        return False
    return bool(_DESCRIPTIVE_QUERY.search(q))


_PERIOD_TREND = re.compile(
    r"(按月|按周|按日|按季度|按季|逐月|逐周|逐日|逐季).{0,12}(趋势|走势)|"
    r"(趋势|走势).{0,12}(按月|按周|按日|按季度|按季)|"
    r"(按月|按周|按日|按季度|按季|逐月|逐周|逐日|逐季)看|"
    r"月度.{0,8}(销售|订单|趋势|成交|支付)|"
    r"季度.{0,8}(销售|订单|趋势|成交)|"
    r"monthly|weekly|daily|quarterly.{0,12}trend|trend.{0,12}(month|week|day|quarter)",
    re.IGNORECASE,
)


def looks_like_period_trend(question: str) -> bool:
    """Period trend (month/week/day/quarter) needs a multi-period window, not one default month."""
    return bool(_PERIOD_TREND.search(question or ""))


def requested_period_grain(question: str) -> str | None:
    """Return month|week|day|quarter when the question asks for that grain."""
    q = question or ""
    if re.search(r"按季度|按季|逐季|quarterly|by\s+quarter", q, re.I):
        return "quarter"
    if re.search(r"按日|逐日|daily|by\s+day", q, re.I):
        return "day"
    if re.search(r"按周|逐周|weekly|by\s+week", q, re.I):
        return "week"
    if re.search(r"按月|逐月|月度|monthly|by\s+month", q, re.I):
        return "month"
    return None


def looks_like_single_highest(question: str) -> bool:
    """最高/最多 without an explicit top-N → return only the top group."""
    q = question or ""
    if not re.search(r"最高|最多|最大|top\s*1\b", q, re.I):
        return False
    if re.search(r"前\s*\d+|top\s*\d+|最高的\s*\d+|最多的\s*\d+|排名|排行", q, re.I):
        # Explicit multi-row ranking
        if re.search(r"前\s*[2-9]\d*|前\s*[1-9]\d+|top\s*[2-9]|最高的\s*[2-9]|最多的\s*[2-9]", q, re.I):
            return False
        if re.search(r"排名|排行", q) and not re.search(r"最高|最多", q):
            return False
        # "最高的3个" etc.
        if re.search(r"(最高|最多|最大).{0,4}\d+", q):
            return False
    return True



def looks_like_ops_report(question: str) -> bool:
    q = question or ""
    return bool(
        re.search(r"(经营报告|业务报告|生成报告|出一份报告|做一份报告)", q)
        or re.search(r"报告.*(销售额|经营|本月|上月|季度|年)", q)
    )


def coerce_route_for_question(question: str, route: Route) -> Route:
    """Force descriptive metric retrieval to query; keep why-questions as analyze."""
    if looks_like_ops_report(question):
        return Route.report
    if route == Route.analyze and looks_like_descriptive_query(question):
        return Route.query
    return route


def map_metric_ids(names: list[str], catalog: MetricCatalog) -> list[str]:
    """Map model metric names to catalog ids. Unmapped names are dropped."""
    out: list[str] = []
    seen: set[str] = set()
    for name in names:
        raw = (name or "").strip()
        if not raw:
            continue
        mid: str | None = None
        if raw in catalog.metrics:
            mid = raw
        else:
            alias = METRIC_ALIASES.get(raw) or METRIC_ALIASES.get(raw.lower())
            if alias and alias in catalog.metrics:
                mid = alias
            else:
                found = catalog.find_by_name_or_synonym(raw)
                if found:
                    mid = found.id
        if mid and mid not in seen:
            seen.add(mid)
            out.append(mid)
    return out


_COMPARE_MONTHS = re.compile(
    r"(?:比较)?\s*(\d{1,2})\s*月\s*和\s*(\d{1,2})\s*月",
)


def parse_compare_months(question: str, *, as_of_year: int) -> list[tuple[str, str]] | None:
    """Parse 「比较2月和5月」 into half-open month windows in as_of_year."""
    from datetime import date

    m = _COMPARE_MONTHS.search(question or "")
    if not m:
        return None
    months = sorted({int(m.group(1)), int(m.group(2))})
    if any(mo < 1 or mo > 12 for mo in months):
        return None
    windows: list[tuple[str, str]] = []
    for mo in months:
        start = date(as_of_year, mo, 1)
        if mo == 12:
            end = date(as_of_year + 1, 1, 1)
        else:
            end = date(as_of_year, mo + 1, 1)
        windows.append((start.isoformat(), end.isoformat()))
    return windows


def looks_like_status_comparison(question: str) -> bool:
    q = question or ""
    return bool(re.search(r"各订单状态|比较.*订单状态|订单状态.*比较", q))


def looks_like_late_vs_ontime(question: str) -> bool:
    q = question or ""
    return bool(re.search(r"延迟和未延迟|未延迟和延迟|延迟与未延迟", q))


def looks_like_payment_freight_contrast(question: str) -> bool:
    q = question or ""
    return bool(
        re.search(r"支付金额.*含运费|含运费.*支付金额|支付.*对照.*运费|运费.*对照.*支付", q)
    )


def looks_like_review_by_category(question: str) -> bool:
    return bool(re.search(r"各类目.*评价|类目.*平均评价|评价.*类目", question or ""))


def looks_like_review_by_customer_state(question: str) -> bool:
    return bool(re.search(r"客户州.*评价|各客户州.*评价|评价.*客户州", question or ""))


def looks_like_canceled_review_count(question: str) -> bool:
    q = question or ""
    # Do not treat 「取消订单和正常订单的评价分」 as a canceled-only count question.
    if re.search(r"取消订单和正常|正常订单和取消|取消.*正常.*评价分", q):
        return False
    return bool(re.search(r"取消订单的评价条数|取消订单评价数|取消单.*评价条数", q))


def looks_like_payment_type_review(question: str) -> bool:
    return bool(re.search(r"支付方式.*评价|各支付方式.*评价", question or ""))


def looks_like_cancel_vs_normal_review(question: str) -> bool:
    q = question or ""
    return bool(re.search(r"取消订单和正常订单.*评价|正常订单和取消订单.*评价|取消.*正常.*评价分", q))


def looks_like_highest_seller(question: str) -> bool:
    q = question or ""
    return bool(re.search(r"(运费|销售|GMV|订单|销量).{0,6}最高的卖家|最高的卖家", q))


def looks_like_payment_order_count(question: str) -> bool:
    return bool(re.search(r"有支付记录的订单数|支付记录.*订单数", question or ""))


def looks_like_full_dimension_breakdown(question: str) -> bool:
    """比较各… / 各卖家… without 最高 → return the full breakdown, not top-1."""
    q = question or ""
    if re.search(r"最高|最多|最大|top\s*\d+", q, re.I):
        return False
    return bool(re.search(r"比较各|各卖家|各州|各类目|各支付|各客户|各品类", q))

