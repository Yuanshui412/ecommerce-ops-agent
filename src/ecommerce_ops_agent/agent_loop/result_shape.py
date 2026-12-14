"""Code-computed result_shape for ChatBI. Never model-generated."""

from __future__ import annotations

import re
from typing import Any, Literal

ResultShape = Literal[
    "scalar",
    "time_trend",
    "ranking_or_category",
    "period_compare",
    "table_only",
]

_TIME_COL = re.compile(
    r"(?i)^(month|week|day|date|year|quarter|ym|year_month|order_month|period|dt)$"
)
_COMPARE_HINT = re.compile(r"(?i)(period|compare|vs|上期|本期|同比|环比)")


def infer_result_shape(
    columns: list[str] | None,
    rows: list[dict[str, Any]] | None,
    *,
    intent_dimensions: list[str] | None = None,
    compare_with: Any = None,
) -> ResultShape:
    cols = list(columns or [])
    data = list(rows or [])
    if not cols:
        return "table_only"
    if len(data) <= 1 and len(cols) <= 2:
        # single value or one-row metric
        numericish = 0
        for c in cols:
            if data and _is_number(data[0].get(c)):
                numericish += 1
        if len(data) <= 1 and numericish >= 1:
            return "scalar"

    dims = [d.lower() for d in (intent_dimensions or [])]
    time_cols = [c for c in cols if _TIME_COL.match(c) or c.lower() in dims and c.lower() in {"month", "week", "day", "date", "quarter"}]
    if not time_cols:
        time_cols = [c for c in cols if _TIME_COL.match(c)]

    if compare_with or any(_COMPARE_HINT.search(c) for c in cols):
        # two-period style columns
        periodish = [c for c in cols if _COMPARE_HINT.search(c) or c.lower() in {"period", "period_label"}]
        if periodish or compare_with:
            if len(data) >= 1:
                return "period_compare"

    if time_cols and len(data) >= 2:
        return "time_trend"

    # category / ranking: non-time dimension + metric
    if len(data) >= 2 and len(cols) >= 2:
        return "ranking_or_category"

    if len(data) <= 1:
        return "scalar"
    return "table_only"


def _is_number(v: Any) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    if isinstance(v, str):
        try:
            float(v.replace(",", ""))
            return True
        except ValueError:
            return False
    return False




def chart_kind_for_shape(
    shape: str | None,
    columns: list[str] | None = None,
    rows: list[dict[str, Any]] | None = None,
) -> str:
    """Map result_shape to chart kind (aligned with web chartValuesCore).

    period_compare is always grouped_bar (PRD 2.0: 两个时期的对比用分组柱状图),
    including a single metric laid out as period + one measure. In that layout the
    frontend draws one series split by period; it never duplicates the metric.
    """
    if shape in {"scalar", "table_only"}:
        return "none"
    if shape == "time_trend":
        return "line"
    if shape == "ranking_or_category":
        return "bar"
    if shape == "period_compare":
        return "grouped_bar"
    return "none"

def attach_result_shape(payload: dict[str, Any], *, intent: dict[str, Any] | None = None) -> dict[str, Any]:
    """Optionally attach code-computed result_shape when columns/rows present."""
    cols = payload.get("columns")
    rows = payload.get("rows")
    if not cols:
        return payload
    intent = intent or payload.get("intent") or {}
    shape = infer_result_shape(
        cols,
        rows,
        intent_dimensions=intent.get("dimensions") if isinstance(intent, dict) else None,
        compare_with=intent.get("compare_with") if isinstance(intent, dict) else None,
    )
    out = dict(payload)
    out["result_shape"] = shape
    return out
