"""7.1 Analysis planning: fetch-task list within allowed dimensions."""

from __future__ import annotations

import re

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from ecommerce_ops_agent.analysis.allowed import (
    ALLOWED_BREAKDOWN_DIMENSIONS,
    ALLOWED_CAUSE_METRICS,
    is_allowed_dimension,
    is_allowed_metric,
)
from ecommerce_ops_agent.intent.models import Intent, TimeRange
from ecommerce_ops_agent.intent.time_resolve import (
    month_bounds,
    most_recent_complete_month,
    parse_as_of,
    previous_complete_month,
)


@dataclass
class FetchTask:
    task_id: str
    metric_id: str
    time_range: TimeRange
    period_label: Literal["current", "baseline", "single"]
    dimensions: list[str] = field(default_factory=list)
    filters: dict[str, Any] = field(default_factory=dict)
    note: str = ""


def _as_of_from_intent(intent: Intent, fallback: str = "2018-08-31") -> date:
    if intent.time_range and intent.time_range.as_of_date:
        return parse_as_of(intent.time_range.as_of_date)
    return parse_as_of(fallback)


def _parse_ymd(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _shift_month_back(start: date, end: date) -> tuple[date, date]:
    """Previous calendar month with same length pattern when start is month start."""
    if start.day == 1:
        prev_end = start - timedelta(days=1)
        prev_start = date(prev_end.year, prev_end.month, 1)
        return prev_start, prev_end
    # Fallback: same-length window immediately before
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    return prev_start, prev_end


def resolve_analysis_periods(
    intent: Intent,
    *,
    as_of: date | None = None,
) -> tuple[TimeRange, TimeRange, list[str]]:
    """Return (current, baseline) half-open-friendly inclusive YYYY-MM-DD ranges + assumptions."""
    assumptions: list[str] = []
    as_of = as_of or _as_of_from_intent(intent)
    tr = intent.time_range
    cur_start = _parse_ymd(tr.start if tr else None)
    cur_end = _parse_ymd(tr.end if tr else None)

    if cur_start is None or cur_end is None:
        c0, c1 = most_recent_complete_month(as_of)
        b0, b1 = previous_complete_month(as_of)
        assumptions.append(
            f"分析默认对比最近完整月 {c0.isoformat()}~{c1.isoformat()} 相对上一完整月 "
            f"{b0.isoformat()}~{b1.isoformat()}（基准日 {as_of.isoformat()}）"
        )
        current = TimeRange(
            start=c0.isoformat(),
            end=c1.isoformat(),
            as_of_date=as_of.isoformat(),
            is_default=True,
            expression=tr.expression if tr else None,
        )
        baseline = TimeRange(
            start=b0.isoformat(),
            end=b1.isoformat(),
            as_of_date=as_of.isoformat(),
            is_default=True,
        )
        return current, baseline, assumptions

    current = TimeRange(
        start=cur_start.isoformat(),
        end=cur_end.isoformat(),
        as_of_date=as_of.isoformat(),
        expression=tr.expression if tr else None,
        is_default=bool(tr.is_default) if tr else False,
    )

    baseline: TimeRange | None = None
    cw = intent.compare_with
    if isinstance(cw, dict):
        bs = _parse_ymd(str(cw.get("start") or cw.get("time_start") or ""))
        be = _parse_ymd(str(cw.get("end") or cw.get("time_end") or ""))
        if bs and be:
            baseline = TimeRange(
                start=bs.isoformat(),
                end=be.isoformat(),
                as_of_date=as_of.isoformat(),
                expression=str(cw.get("expression") or "") or None,
            )
    elif isinstance(cw, str) and cw.strip():
        text = cw.strip()
        if "上上月" in text:
            # two months back from current
            b0, b1 = _shift_month_back(cur_start, cur_end)
            b0, b1 = _shift_month_back(b0, b1)
            baseline = TimeRange(start=b0.isoformat(), end=b1.isoformat(), as_of_date=as_of.isoformat(), expression=text)
        elif "上月" in text or "上个月" in text or "环比" in text:
            b0, b1 = _shift_month_back(cur_start, cur_end)
            baseline = TimeRange(start=b0.isoformat(), end=b1.isoformat(), as_of_date=as_of.isoformat(), expression=text)
        elif re_month := re.search(r"(20\d{2})[-/年]?(\d{1,2})", text):
            y, m = int(re_month.group(1)), int(re_month.group(2))
            b0, b1 = month_bounds(y, m)
            baseline = TimeRange(start=b0.isoformat(), end=b1.isoformat(), as_of_date=as_of.isoformat(), expression=text)

    if baseline is None:
        b0, b1 = _shift_month_back(cur_start, cur_end)
        baseline = TimeRange(
            start=b0.isoformat(),
            end=b1.isoformat(),
            as_of_date=as_of.isoformat(),
            is_default=True,
        )
        assumptions.append(
            f"对比基期未明确时，默认取当前期前一窗口 "
            f"{b0.isoformat()}~{b1.isoformat()}"
        )

    assumptions.append(
        f"分析对比期：当前 {current.start}~{current.end} vs 基期 {baseline.start}~{baseline.end}"
        f"（基准日 {as_of.isoformat()}）"
    )
    return current, baseline, assumptions


def _primary_metrics(intent: Intent) -> list[str]:
    metrics = [m for m in (intent.metrics or []) if is_allowed_metric(m)]
    if not metrics:
        # Default to merchandise GMV for sales-drop style questions
        metrics = ["gmv"]
    # Cap to keep fetch budget small
    return metrics[:3]


def _related_metrics(intent: Intent, primary: list[str]) -> list[str]:
    focus = [str(x) for x in (intent.analysis_focus or [])]
    related: list[str] = []

    def add(mid: str) -> None:
        if mid in primary or mid in related:
            return
        if is_allowed_metric(mid):
            related.append(mid)

    focus_blob = " ".join(focus) + " " + " ".join(intent.metrics or [])
    # Always include volume / price structure for sales analyses
    if any(m in ("gmv", "gmv_with_freight", "units_sold") for m in primary) or not focus:
        add("order_count")
        add("aov")
        add("unit_price")
        add("units_sold")
    if any(k in focus_blob for k in ("取消", "履约", "cancel", "unavailable")) or not focus:
        add("canceled_orders")
        add("cancel_rate")
        add("unavailable_orders")
    if any(k in focus_blob for k in ("评价", "差评", "评分", "review")) or not focus:
        add("avg_review_score")
        add("bad_review_rate")
    if any(k in focus_blob for k in ("延迟", "送达", "物流", "delivery")) or not focus:
        add("late_delivery_rate")
        add("avg_delivery_days")
    if any(k in focus_blob for k in ("客户", "地区", "州")):
        add("customer_count")
    if any(k in focus_blob for k in ("支付", "payment")):
        add("payment_type_orders")

    # Keep related set bounded
    return related[:8]


def _breakdown_dims(intent: Intent, role: str) -> list[str]:
    dims: list[str] = []
    for d in intent.dimensions or []:
        if is_allowed_dimension(d) and d not in dims:
            dims.append(d)
    focus = " ".join(str(x) for x in (intent.analysis_focus or []))
    if "类目" in focus or "品类" in focus:
        if "category" not in dims:
            dims.append("category")
    if "地区" in focus or "州" in focus:
        if "customer_state" not in dims:
            dims.append("customer_state")
    if ("支付" in focus) and role == "ops" and "payment_type" not in dims:
        dims.append("payment_type")
    # Default structural cuts for open-ended why-worse questions
    if not dims:
        dims.extend(["category", "customer_state"])
        if role == "ops":
            dims.append("payment_type")
    return [d for d in dims if d in ALLOWED_BREAKDOWN_DIMENSIONS][:3]


def plan_fetch_tasks(intent: Intent, *, as_of: date | None = None) -> tuple[list[FetchTask], list[str]]:
    """Build allowed-dimension fetch tasks for current vs baseline periods."""
    current, baseline, assumptions = resolve_analysis_periods(intent, as_of=as_of)
    role = intent.scope.role if intent.scope else "ops"
    primary = _primary_metrics(intent)
    related = _related_metrics(intent, primary)
    breakdowns = _breakdown_dims(intent, role)
    filters = dict(intent.filters or {})

    tasks: list[FetchTask] = []
    n = 0

    def add_task(
        metric_id: str,
        tr: TimeRange,
        period: Literal["current", "baseline", "single"],
        dimensions: list[str] | None = None,
        note: str = "",
    ) -> None:
        nonlocal n
        if metric_id not in ALLOWED_CAUSE_METRICS and metric_id not in primary:
            return
        if not is_allowed_metric(metric_id):
            return
        n += 1
        tasks.append(
            FetchTask(
                task_id=f"t{n:02d}",
                metric_id=metric_id,
                time_range=tr,
                period_label=period,
                dimensions=list(dimensions or []),
                filters=dict(filters),
                note=note,
            )
        )

    for mid in primary:
        add_task(mid, current, "current", note="primary")
        add_task(mid, baseline, "baseline", note="primary")

    for mid in related:
        add_task(mid, current, "current", note="related")
        add_task(mid, baseline, "baseline", note="related")

    # Structural breakdowns only on current period for planner budget;
    # baseline breakdown for first primary metric to enable structure-shift comments.
    for dim in breakdowns:
        add_task(primary[0], current, "current", dimensions=[dim], note=f"breakdown:{dim}")
        add_task(primary[0], baseline, "baseline", dimensions=[dim], note=f"breakdown:{dim}")

    assumptions.append(f"分析规划取数任务 {len(tasks)} 个（允许维度内）")
    return tasks, assumptions
