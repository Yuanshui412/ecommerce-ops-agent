"""Field-level multi-turn intent merge (FR-15). Pure functions; no LLM calls."""

from __future__ import annotations

import re
from typing import Any

from ecommerce_ops_agent.intent.models import (
    ClarifyPayload,
    Intent,
    Route,
    Scope,
    TimeRange,
)


    # Do not treat complete single-turn trend questions such as 按月看... as bare follow-ups.
_FOLLOWUP_BARE = re.compile(
    r"^(那|然后|再|改成|换成|只看|按.+拆).{0,40}$|"
    r".{0,20}(呢\？?|呢\?)$",
    re.I,
)


_EXECUTION_MARKERS = ("执行", "批准", "草稿", "执行单")


def looks_like_execution_instruction(question: str) -> bool:
    """True when the current utterance is an execution instruction, not a query follow-up."""
    q = question or ""
    return any(marker in q for marker in _EXECUTION_MARKERS)


def looks_like_bare_followup(question: str) -> bool:
    q = (question or "").strip()
    if not q or len(q) > 40:
        return False
    if _FOLLOWUP_BARE.search(q):
        return True
    markers = ("那2月", "那二月", "那订单", "改成含运费", "只看圣保罗", "按卖家拆")
    return any(m in q for m in markers)


def _nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def _nonempty_dict(value: Any) -> bool:
    return isinstance(value, dict) and len(value) > 0


def _has_time(intent: Intent) -> bool:
    if intent.time_expression and str(intent.time_expression).strip():
        return True
    tr = intent.time_range
    if tr is None:
        return False
    if tr.expression and str(tr.expression).strip():
        return True
    if tr.start or tr.end:
        return True
    return False


def summarize_intent_for_prompt(previous: Intent) -> str:
    """Compact prior-turn summary injected into the intent LLM prompt."""
    tr = previous.time_range
    time_bits: list[str] = []
    if previous.time_expression:
        time_bits.append(f"expression={previous.time_expression}")
    if tr:
        if tr.start:
            time_bits.append(f"start={tr.start}")
        if tr.end:
            time_bits.append(f"end={tr.end}")
        if tr.is_default:
            time_bits.append("is_default=true")
    lines = [
        "上一轮可复用意图（追问时只覆盖用户改动的字段；未改字段保留）：",
        f"- route={previous.route.value}",
        f"- metrics={list(previous.metrics)}",
        f"- time: {', '.join(time_bits) if time_bits else '(none)'}",
        f"- dimensions={list(previous.dimensions)}",
        f"- filters={dict(previous.filters or {})}",
        f"- compare_with={previous.compare_with!r}",
        f"- order_by={list(previous.order_by)}",
        f"- limit={previous.limit}",
        "禁止输出 scope/role/seller_id；商家范围由系统按当前请求填入。",
    ]
    return "\n".join(lines)


def merge_intent_fields(previous: Intent, current: Intent, *, scope: Scope, question: str | None = None) -> Intent:
    """Merge current onto previous: non-empty current fields win; else keep previous.

    scope is always taken from the current request (argument), never from either intent.
    """
    metrics = list(current.metrics) if _nonempty_list(current.metrics) else list(previous.metrics)

    # A system default month (is_default) is not a time the user changed.
    # assemble_intent clears time when the follow-up has no time hint, then
    # _apply_time fills the default month before this merge runs.
    current_default_only = bool(current.time_range is not None and current.time_range.is_default)
    if current_default_only and _has_time(previous):
        time_expression = previous.time_expression
        time_range = previous.time_range.model_copy(deep=True) if previous.time_range else None
    elif _has_time(current):
        time_expression = current.time_expression or (
            current.time_range.expression if current.time_range else None
        )
        time_range = current.time_range.model_copy(deep=True) if current.time_range else None
    else:
        time_expression = previous.time_expression
        time_range = previous.time_range.model_copy(deep=True) if previous.time_range else None

    if _nonempty_list(current.dimensions):
        dimensions = list(current.dimensions)
    else:
        dimensions = list(previous.dimensions)

    if _nonempty_dict(current.filters):
        filters = dict(current.filters)
    else:
        filters = dict(previous.filters or {})

    if current.compare_with not in (None, "", [], {}):
        compare_with = current.compare_with
    else:
        compare_with = previous.compare_with

    order_by = list(current.order_by) if _nonempty_list(current.order_by) else list(previous.order_by)

    if current.limit is not None:
        limit = current.limit
    else:
        limit = previous.limit

    analysis_focus = (
        list(current.analysis_focus)
        if _nonempty_list(current.analysis_focus)
        else list(previous.analysis_focus)
    )

    route = current.route
    probe = Intent(
        route=Route.query,
        metrics=metrics,
        time_range=time_range,
        time_expression=time_expression,
    )
    if route in (Route.clarify, Route.unsupported) and metrics and _has_time(probe):
        if previous.route == Route.query:
            route = Route.query
        elif previous.route == Route.analyze and current.route == Route.analyze:
            route = Route.analyze

    # dev-q-089: a short follow-up such as 「只看圣保罗州」 can be labeled
    # execute_followup by the intent model. When a reusable previous query
    # exists, the follow-up is short, merged metrics are present, and the
    # utterance is not an execution instruction, keep the previous query route.
    if (
        route == Route.execute_followup
        and current.route == Route.execute_followup
        and previous.route == Route.query
        and metrics
        and question
        and looks_like_bare_followup(question)
        and not looks_like_execution_instruction(question)
    ):
        route = Route.query

    assumptions = list(previous.assumptions or [])
    drop_default_time_notes = current_default_only and _has_time(previous)
    discarded_range = None
    if drop_default_time_notes and current.time_range and current.time_range.start and current.time_range.end:
        discarded_range = f"实际时间范围 {current.time_range.start} ~ {current.time_range.end}"
    for a in current.assumptions or []:
        if drop_default_time_notes and (
            a == discarded_range
            or a.startswith("未指定时间，已采用默认时间")
            or a.startswith("有效数据期结束日不超过基准日")
            or a.startswith("按月/按周/按日趋势未指定时间")
            or a.startswith("趋势默认结束日不超过基准日")
        ):
            continue
        if a not in assumptions:
            assumptions.append(a)
    msg = "已与上一轮意图合并（仅覆盖本轮明确改动的字段）"
    if msg not in assumptions:
        assumptions.append(msg)

    clarify = current.clarify
    unsupported_reason = current.unsupported_reason

    if route == Route.query and metrics:
        clarify = None
        unsupported_reason = None

    return Intent(
        route=route,
        metrics=metrics,
        time_range=time_range,
        time_expression=time_expression,
        compare_with=compare_with,
        dimensions=dimensions,
        filters=filters,
        order_by=order_by,
        limit=limit,
        analysis_focus=analysis_focus,
        assumptions=assumptions,
        clarify=clarify,
        unsupported_reason=unsupported_reason,
        scope=scope.model_copy(deep=True),
        raw_model=current.raw_model,
    )


def missing_context_clarify(*, scope: Scope) -> Intent:
    return Intent(
        route=Route.clarify,
        clarify=ClarifyPayload(
            question="缺少上一轮问题上下文。请完整说明要查的指标与时间，或在同一会话中先问一轮完整问题再追问。",
            options=["商品销售额", "订单数", "差评率", "延迟送达率"],
        ),
        assumptions=["无 session 或会话中无上一轮意图，短追问不编造上文"],
        scope=scope,
    )

_BARE_MONTH = re.compile(r"(?<!\d)(\d{1,2})\s*月")
_YEAR = re.compile(r"(20\d{2})")


def _bare_month_number(text: str | None) -> int | None:
    """Month number when text names a month but no year, e.g. 那2月呢？ or 2月."""
    s = (text or "").strip()
    if not s or _YEAR.search(s):
        return None
    if re.search(r"月\s*和\s*\d{1,2}\s*月", s):
        return None
    found = _BARE_MONTH.findall(s)
    if len(found) != 1:
        return None
    month = int(found[0])
    if 1 <= month <= 12:
        return month
    return None


def _previous_year(previous: Intent) -> int | None:
    tr = previous.time_range
    candidates = []
    if tr is not None:
        candidates.extend([tr.start, tr.end, tr.expression])
    candidates.append(previous.time_expression)
    for item in candidates:
        if not item:
            continue
        m = _YEAR.search(str(item))
        if m:
            return int(m.group(1))
    return None


def resolve_bare_month_followup(merged: Intent, previous: Intent, *, question: str | None = None) -> Intent:
    """On the multi-turn path only: bare month follow-up uses the previous intent year.

    Sets start/end so the later _apply_time pass, which keeps explicit bounds, does not clear them.
    """
    month = _bare_month_number(question)
    if month is None:
        month = _bare_month_number(merged.time_expression)
    if month is None and merged.time_range is not None:
        month = _bare_month_number(merged.time_range.expression)
    if month is None:
        return merged
    year = _previous_year(previous)
    if year is None:
        return merged
    from ecommerce_ops_agent.intent.time_resolve import month_bounds

    start, end = month_bounds(year, month)
    expression = merged.time_expression or (merged.time_range.expression if merged.time_range else None) or question
    as_of = merged.time_range.as_of_date if merged.time_range else None
    merged.time_range = TimeRange(
        start=start.isoformat(),
        end=end.isoformat(),
        expression=expression,
        as_of_date=as_of,
        is_default=False,
    )
    if not merged.time_expression:
        merged.time_expression = expression
    return merged
