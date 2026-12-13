"""AC-7: 今年 / 今年以来 / 本年 / 去年 are resolved against the as-of date and declared."""

import pytest

from ecommerce_ops_agent.intent.models import IntentModelOutput
from ecommerce_ops_agent.intent.router import assemble_intent, build_scope
from ecommerce_ops_agent.intent.time_resolve import resolve_relative_time, time_assumption_texts
from ecommerce_ops_agent.query.explain import explain_result
from ecommerce_ops_agent.metrics.loader import load_metric_catalog


@pytest.mark.parametrize("expr", ["今年", "今年以来", "本年", "今年以来的订单数"])
def test_this_year_is_jan1_to_as_of(expr):
    tr = resolve_relative_time(expr, as_of="2018-08-31")
    assert tr.start == "2018-01-01"
    assert tr.end == "2018-08-31"
    assert tr.is_default is False
    assert "实际时间范围 2018-01-01 ~ 2018-08-31" in time_assumption_texts(tr)


@pytest.mark.parametrize("expr", ["去年", "去年的客户数"])
def test_last_year_is_whole_previous_year(expr):
    tr = resolve_relative_time(expr, as_of="2018-08-31")
    assert tr.start == "2017-01-01"
    assert tr.end == "2017-12-31"
    assert tr.is_default is False
    assert "实际时间范围 2017-01-01 ~ 2017-12-31" in time_assumption_texts(tr)


def test_relative_year_follows_other_as_of():
    tr = resolve_relative_time("今年以来", as_of="2017-05-15")
    assert (tr.start, tr.end) == ("2017-01-01", "2017-05-15")
    tr = resolve_relative_time("去年", as_of="2017-05-15")
    assert (tr.start, tr.end) == ("2016-01-01", "2016-12-31")


@pytest.mark.parametrize(
    "expr,start,end",
    [
        ("上个月", "2018-07-01", "2018-07-31"),
        ("最近一个完整月", "2018-08-01", "2018-08-31"),
        ("上个季度", "2018-04-01", "2018-06-30"),
        ("2018年", "2018-01-01", "2018-12-31"),
    ],
)
def test_existing_relative_interpretations_unchanged(expr, start, end):
    tr = resolve_relative_time(expr, as_of="2018-08-31")
    assert (tr.start, tr.end) == (start, end)


@pytest.mark.parametrize(
    "question,expr,start,end",
    [
        ("今年以来的订单数", "今年以来", "2018-01-01", "2018-08-31"),
        ("去年的客户数", "去年", "2017-01-01", "2017-12-31"),
        # Model rewrote the relative year into a bare year: user wording wins.
        ("今年以来的订单数", "2018年", "2018-01-01", "2018-08-31"),
    ],
)
def test_assemble_intent_relative_year_declares_range(question, expr, start, end):
    metric = "order_count" if "订单" in question else "customer_count"
    out = IntentModelOutput(route="query", metrics=[metric], time_expression=expr)
    intent = assemble_intent(
        out, scope=build_scope("ops", None), as_of="2018-08-31", question=question
    )
    assert intent.time_range.start == start
    assert intent.time_range.end == end
    assert f"实际时间范围 {start} ~ {end}" in intent.assumptions
    assert any("2018-08-31" in a for a in intent.assumptions)
    answer = explain_result(
        intent,
        load_metric_catalog(),
        columns=[metric],
        rows=[{metric: 1}],
        sql="SELECT 1",
    )
    assert f"时间范围：{start} ~ {end}" in answer

