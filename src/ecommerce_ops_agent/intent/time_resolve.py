"""Relative time resolution against fixed as-of date (default 2018-08-31)."""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta
from typing import Any

from ecommerce_ops_agent.intent.models import TimeRange

DEFAULT_AS_OF = date(2018, 8, 31)
INCOMPLETE_MONTHS = {(2018, 9), (2018, 10)}


def parse_as_of(as_of: str | date | None) -> date:
    if as_of is None:
        return DEFAULT_AS_OF
    if isinstance(as_of, date) and not isinstance(as_of, datetime):
        return as_of
    return datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date()


def month_bounds(year: int, month: int) -> tuple[date, date]:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def quarter_of(d: date) -> int:
    return (d.month - 1) // 3 + 1


def quarter_bounds(year: int, quarter: int) -> tuple[date, date]:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    start = date(year, start_month, 1)
    end = date(year, end_month, calendar.monthrange(year, end_month)[1])
    return start, end


def previous_quarter(as_of: date) -> tuple[date, date]:
    q = quarter_of(as_of)
    y = as_of.year
    if q == 1:
        return quarter_bounds(y - 1, 4)
    return quarter_bounds(y, q - 1)


def current_quarter(as_of: date) -> tuple[date, date]:
    return quarter_bounds(as_of.year, quarter_of(as_of))


def previous_complete_month(as_of: date) -> tuple[date, date]:
    y, m = as_of.year, as_of.month
    if m == 1:
        y, m = y - 1, 12
    else:
        m -= 1
    # Skip known incomplete months when choosing default complete month
    while (y, m) in INCOMPLETE_MONTHS:
        if m == 1:
            y, m = y - 1, 12
        else:
            m -= 1
    return month_bounds(y, m)


def most_recent_complete_month(as_of: date) -> tuple[date, date]:
    """Latest complete calendar month relative to as-of.

    If as-of is the last day of its month and that month is not marked incomplete,
    that month itself counts as the most recent complete month. This differs from
    「上个月」 / previous_complete_month, which always steps back one month.
    """
    y, m = as_of.year, as_of.month
    last_day = calendar.monthrange(y, m)[1]
    if as_of.day == last_day and (y, m) not in INCOMPLETE_MONTHS:
        return month_bounds(y, m)
    return previous_complete_month(as_of)


def _overlaps(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return a_start <= b_end and b_start <= a_end


def choose_default_time_range(
    as_of: date,
    *,
    valid_start: date | None = None,
    valid_end: date | None = None,
    prefer_valid_period: bool = False,
) -> TimeRange:
    """Default: previous complete month, or valid data period when that month is outside data.

    For unspecified-time period trends (monthly/weekly/daily), prefer the full valid
    data period so more than one bucket can appear.
    """
    if prefer_valid_period and valid_start is not None and valid_end is not None:
        # Cap valid data period end at as-of so incomplete months after the
        # baseline (e.g. 2018-09/10) are not included in the default trend window.
        capped_end = min(valid_end, as_of)
        capped_start = valid_start
        if capped_start > capped_end:
            capped_start = capped_end
        return TimeRange(
            start=capped_start.isoformat(),
            end=capped_end.isoformat(),
            expression=None,
            as_of_date=as_of.isoformat(),
            is_default=True,
        )
    start, end = previous_complete_month(as_of)
    if valid_start is not None and valid_end is not None:
        if not _overlaps(start, end, valid_start, valid_end):
            start, end = valid_start, valid_end
    return TimeRange(
        start=start.isoformat(),
        end=end.isoformat(),
        expression=None,
        as_of_date=as_of.isoformat(),
        is_default=True,
    )


def resolve_relative_time(
    expression: str | None,
    *,
    as_of: str | date | None = None,
    explicit_start: str | None = None,
    explicit_end: str | None = None,
    use_default_if_missing: bool = False,
    valid_start: str | date | None = None,
    valid_end: str | date | None = None,
    prefer_valid_period: bool = False,
) -> TimeRange:
    as_of_d = parse_as_of(as_of)
    vs = parse_as_of(valid_start) if valid_start else None
    ve = parse_as_of(valid_end) if valid_end else None

    if explicit_start or explicit_end:
        return TimeRange(
            start=explicit_start,
            end=explicit_end,
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    text = (expression or "").strip()
    if not text:
        if use_default_if_missing:
            return choose_default_time_range(
                as_of_d,
                valid_start=vs,
                valid_end=ve,
                prefer_valid_period=prefer_valid_period,
            )
        return TimeRange(expression=expression, as_of_date=as_of_d.isoformat())

    lower = text.lower()

    # 「比较2月和5月」: use as_of year; caller may also set filters.month_windows.
    m_cmp = re.search(r"(?:比较)?\s*(\d{1,2})\s*月\s*和\s*(\d{1,2})\s*月", text)
    if m_cmp:
        months = sorted({int(m_cmp.group(1)), int(m_cmp.group(2))})
        if all(1 <= mo <= 12 for mo in months):
            y = as_of_d.year
            start, _ = month_bounds(y, months[0])
            _, end = month_bounds(y, months[-1])
            return TimeRange(
                start=start.isoformat(),
                end=end.isoformat(),
                expression=expression,
                as_of_date=as_of_d.isoformat(),
                is_default=False,
            )

    # Absolute year-month: 2018-07 / 2018年7月
    m = re.search(r"(20\d{2})[-/年](\d{1,2})\s*月?", text)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            start, end = month_bounds(y, mo)
            return TimeRange(
                start=start.isoformat(),
                end=end.isoformat(),
                expression=expression,
                as_of_date=as_of_d.isoformat(),
                is_default=False,
            )

    # Bare year: 2018年 / 2018
    m_year = re.search(r"(20\d{2})\s*年(?!\s*\d)|\b(20\d{2})\b", text)
    if m_year and "月" not in text and "季" not in text:
        y = int(m_year.group(1) or m_year.group(2))
        return TimeRange(
            start=f"{y}-01-01",
            end=f"{y}-12-31",
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    # Relative / named quarters
    if re.search(r"上个季度|上一季度|上季度|last\s+quarter", text, re.I):
        start, end = previous_quarter(as_of_d)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )
    if re.search(r"本季度|这个季度|这季度|this\s+quarter", text, re.I):
        start, end = current_quarter(as_of_d)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )
    m_q = re.search(r"(20\d{2})\s*年?\s*第?([1-4一二三四])\s*季度|Q([1-4])", text, re.I)
    if m_q:
        if m_q.group(1):
            y = int(m_q.group(1))
            qraw = m_q.group(2)
            qmap = {"一": 1, "二": 2, "三": 3, "四": 4}
            q = qmap.get(qraw, int(qraw) if qraw.isdigit() else 0)
        else:
            y = as_of_d.year
            q = int(m_q.group(3))
        if 1 <= q <= 4:
            start, end = quarter_bounds(y, q)
            return TimeRange(
                start=start.isoformat(),
                end=end.isoformat(),
                expression=expression,
                as_of_date=as_of_d.isoformat(),
                is_default=False,
            )

    if re.search(r"最近一个完整月|最近完整月|most\s+recent\s+complete\s+month", text, re.I):
        start, end = most_recent_complete_month(as_of_d)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    if "上个月" in text or "上月" in text or "last month" in lower:
        start, end = previous_complete_month(as_of_d)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    m30 = re.search(r"最近\s*(\d+)\s*天|last\s*(\d+)\s*days", text, re.I)
    if m30:
        n = int(m30.group(1) or m30.group(2))
        end = as_of_d
        start = as_of_d - timedelta(days=n - 1)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    if "最近30天" in text or "过去30天" in text:
        end = as_of_d
        start = as_of_d - timedelta(days=29)
        return TimeRange(
            start=start.isoformat(),
            end=end.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    # Relative years against as-of (AC-7): 「今年 / 今年以来 / 本年」 = Jan 1 of the
    # as-of year through the as-of date; 「去年」 = the whole previous calendar year.
    if re.search(r"去年(?!同期|同月|同季)", text):
        y = as_of_d.year - 1
        return TimeRange(
            start=f"{y}-01-01",
            end=f"{y}-12-31",
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )
    if re.search(r"今年以来|今年|本年", text):
        return TimeRange(
            start=date(as_of_d.year, 1, 1).isoformat(),
            end=as_of_d.isoformat(),
            expression=expression,
            as_of_date=as_of_d.isoformat(),
            is_default=False,
        )

    # Fallback: keep expression, caller may clarify
    return TimeRange(expression=expression, as_of_date=as_of_d.isoformat(), is_default=False)


def time_assumption_texts(tr: TimeRange) -> list[str]:
    out: list[str] = []
    if tr.as_of_date:
        out.append(f"相对时间按数据基准日 {tr.as_of_date} 解释")
    if tr.start and tr.end:
        out.append(f"实际时间范围 {tr.start} ~ {tr.end}")
    if tr.is_default:
        out.append("未指定时间，已采用默认时间（最近完整月或有效数据期）并声明")
        if tr.end and tr.as_of_date and tr.end <= tr.as_of_date:
            out.append(f"有效数据期结束日不超过基准日 {tr.as_of_date}")
        # Caller may add a more specific trend/valid-period note.
    if tr.start:
        y, m = int(tr.start[:4]), int(tr.start[5:7])
        if (y, m) in INCOMPLETE_MONTHS:
            out.append(f"{y}-{m:02d} 为不完整月，不宜作为默认完整经营期")
    return out


def fetch_valid_order_period(settings: Any = None) -> tuple[str | None, str | None]:
    """Read min/max order_purchase_timestamp from the query view when DB is available."""
    try:
        from ecommerce_ops_agent.config import get_settings
        from ecommerce_ops_agent.db import connect_readonly

        cfg = settings or get_settings()
        if not (cfg.database_url_readonly or cfg.database_url):
            return None, None
        with connect_readonly(cfg) as conn:
            row = conn.execute(
                """
                SELECT MIN(order_purchase_timestamp)::date AS min_d,
                       MAX(order_purchase_timestamp)::date AS max_d
                FROM olist.v_order_items
                """
            ).fetchone()
        if not row:
            return None, None
        # connect_readonly uses dict_row
        min_d = row.get("min_d") if hasattr(row, "get") else row[0]
        max_d = row.get("max_d") if hasattr(row, "get") else row[1]
        if min_d is None or max_d is None:
            return None, None
        return str(min_d)[:10], str(max_d)[:10]
    except Exception:
        return None, None
