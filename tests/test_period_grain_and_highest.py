"""Period grain detection and single-highest limit."""

from ecommerce_ops_agent.intent.normalize import (
    looks_like_period_trend,
    looks_like_single_highest,
    requested_period_grain,
)
from ecommerce_ops_agent.intent.models import IntentModelOutput, Route
from ecommerce_ops_agent.intent.router import assemble_intent, build_scope
from ecommerce_ops_agent.metrics.loader import load_metric_catalog


def test_quarter_trend_detected():
    assert looks_like_period_trend("按季度看商品销售额") is True
    assert requested_period_grain("按季度看商品销售额") == "quarter"
    assert requested_period_grain("按日看订单数") == "day"
    assert requested_period_grain("按月看支付金额") == "month"


def test_assemble_quarter_gets_valid_period_and_dimension():
    catalog = load_metric_catalog()
    model = IntentModelOutput(route=Route.query, metrics=["gmv"])
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="按季度看商品销售额",
        catalog=catalog,
        valid_start="2016-09-04",
        valid_end="2018-09-03",
    )
    assert intent.time_range is not None
    assert intent.time_range.start == "2016-09-04"
    assert intent.time_range.end == "2018-08-31"
    assert "quarter" in [d.lower() for d in intent.dimensions]


def test_single_highest_sets_limit_1():
    assert looks_like_single_highest("销量最高的类目") is True
    assert looks_like_single_highest("商品销售额最高的3个卖家") is False
    catalog = load_metric_catalog()
    model = IntentModelOutput(route=Route.query, metrics=["units_sold"], dimensions=["category"])
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="销量最高的类目",
        catalog=catalog,
        valid_start="2016-09-04",
        valid_end="2018-09-03",
    )
    assert intent.limit == 1
