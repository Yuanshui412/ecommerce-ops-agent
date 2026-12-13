"""最近一个完整月 vs 上个月."""

from datetime import date

from ecommerce_ops_agent.intent.time_resolve import (
    most_recent_complete_month,
    previous_complete_month,
    resolve_relative_time,
)


def test_most_recent_complete_month_on_month_end():
    as_of = date(2018, 8, 31)
    start, end = most_recent_complete_month(as_of)
    assert start == date(2018, 8, 1)
    assert end == date(2018, 8, 31)


def test_previous_month_differs_from_most_recent_complete():
    as_of = date(2018, 8, 31)
    assert previous_complete_month(as_of) == (date(2018, 7, 1), date(2018, 7, 31))
    assert most_recent_complete_month(as_of) == (date(2018, 8, 1), date(2018, 8, 31))


def test_resolve_recent_complete_month_expression():
    tr = resolve_relative_time("最近一个完整月", as_of="2018-08-31")
    assert tr.start == "2018-08-01"
    assert tr.end == "2018-08-31"


def test_resolve_last_month_still_july():
    tr = resolve_relative_time("上个月", as_of="2018-08-31")
    assert tr.start == "2018-07-01"
    assert tr.end == "2018-07-31"
