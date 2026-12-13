from ecommerce_ops_agent.intent.models import IntentModelOutput, Route
from ecommerce_ops_agent.intent.normalize import looks_like_period_trend
from ecommerce_ops_agent.intent.router import assemble_intent, build_scope
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.explain import explain_result


def test_period_trend_detector():
    assert looks_like_period_trend("按月看商品销售额趋势") is True
    assert looks_like_period_trend("按周看订单数趋势") is True
    assert looks_like_period_trend("比较各卖家的商品销售额") is False
    assert looks_like_period_trend("我的商品销售额是多少？") is False


def test_unspecified_monthly_trend_uses_valid_period():
    catalog = load_metric_catalog()
    model = IntentModelOutput(route=Route.query, metrics=["gmv"], dimensions=["month"])
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="按月看商品销售额趋势",
        catalog=catalog,
        valid_start="2016-09-04",
        valid_end="2018-09-03",
    )
    assert intent.route == Route.query
    assert intent.time_range is not None
    assert intent.time_range.is_default is True
    assert intent.time_range.start == "2016-09-04"
    assert intent.time_range.end == "2018-08-31"
    assert any("有效数据期" in a for a in intent.assumptions)
    assert any("基准日" in a for a in intent.assumptions)


def test_non_trend_default_still_prefers_complete_month_when_overlapping():
    catalog = load_metric_catalog()
    model = IntentModelOutput(route=Route.query, metrics=["gmv"])
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="商品销售额是多少？",
        catalog=catalog,
        valid_start="2016-09-04",
        valid_end="2018-09-03",
    )
    assert intent.time_range is not None
    assert intent.time_range.start == "2018-07-01"
    assert intent.time_range.end == "2018-07-31"


def test_explain_declares_limit_truncation():
    catalog = load_metric_catalog()
    from ecommerce_ops_agent.intent.models import Intent, Scope, TimeRange

    intent = Intent(
        route=Route.query,
        metrics=["gmv"],
        time_range=TimeRange(start="2018-07-01", end="2018-07-31", as_of_date="2018-08-31"),
        scope=Scope(role="ops", seller_id=None),
        assumptions=[],
    )
    rows = [{"seller_id": f"s{i}", "gmv": i} for i in range(200)]
    text = explain_result(
        intent,
        catalog,
        columns=["seller_id", "gmv"],
        rows=rows,
        sql="SELECT ... LIMIT 200",
        result_limit=200,
    )
    assert "LIMIT 200" in text
    assert "截断" in text
