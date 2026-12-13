from decimal import Decimal
from datetime import date
import json

from ecommerce_ops_agent.intent.normalize import (
    coerce_route_for_question,
    looks_like_descriptive_query,
    map_metric_ids,
    normalize_intent_payload,
    question_has_time_hint,
)
from ecommerce_ops_agent.intent.models import IntentModelOutput, Route
from ecommerce_ops_agent.intent.router import assemble_intent, build_scope
from ecommerce_ops_agent.intent.time_resolve import resolve_relative_time
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.json_util import json_ready


def test_normalize_filters_list_and_null_fields():
    raw = {
        "route": "query",
        "metrics": ["gmv"],
        "filters": [],
        "order_by": None,
        "analysis_focus": "gmv",
        "assumptions": None,
        "dimensions": None,
    }
    norm = normalize_intent_payload(raw)
    out = IntentModelOutput.model_validate(norm)
    assert out.filters == {}
    assert out.order_by == []
    assert out.analysis_focus == ["gmv"]
    assert out.assumptions == []
    assert out.dimensions == []


def test_normalize_analysis_focus_null():
    norm = normalize_intent_payload({"route": "query", "analysis_focus": None, "filters": {}})
    out = IntentModelOutput.model_validate(norm)
    assert out.analysis_focus == []


def test_question_time_hint():
    assert question_has_time_hint("2018年商品销售额是多少？") is True
    assert question_has_time_hint("最近30天销售额") is True
    assert question_has_time_hint("上个季度的运费") is True
    assert question_has_time_hint("上季度运费") is True
    assert question_has_time_hint("上一季度运费") is True
    assert question_has_time_hint("本季度运费") is True
    assert question_has_time_hint("我的商品销售额是多少？") is False


def test_ignore_model_invented_last_30_days():
    catalog = load_metric_catalog()
    model = IntentModelOutput(
        route=Route.query,
        metrics=["gmv"],
        time_expression="最近30天",
        time_start="2018-08-02",
        time_end="2018-08-31",
    )
    intent = assemble_intent(
        model,
        scope=build_scope("merchant", "sample_s1"),
        as_of="2018-08-31",
        question="我的商品销售额是多少？",
        catalog=catalog,
        valid_start="2018-01-05",
        valid_end="2018-05-08",
    )
    assert intent.time_range is not None
    assert intent.time_range.is_default is True
    assert intent.time_range.start == "2018-01-05"
    assert intent.time_range.end == "2018-05-08"
    assert any("默认时间" in a for a in intent.assumptions)


def test_last_quarter_from_question_not_cleared():
    catalog = load_metric_catalog()
    model = IntentModelOutput(
        route=Route.query,
        metrics=["freight"],
        time_expression=None,
        time_start=None,
        time_end=None,
    )
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="上个季度的运费",
        catalog=catalog,
    )
    assert intent.time_range is not None
    assert intent.time_range.is_default is False
    assert intent.time_range.start == "2018-04-01"
    assert intent.time_range.end == "2018-06-30"


def test_map_metric_aliases():
    catalog = load_metric_catalog()
    assert map_metric_ids(["sales_amount", "商品销售额", "goods_sales_amount"], catalog) == ["gmv"]
    assert map_metric_ids(["not_a_real_metric"], catalog) == []


def test_year_only_time_resolve():
    tr = resolve_relative_time("2018年", as_of="2018-08-31")
    assert tr.start == "2018-01-01"
    assert tr.end == "2018-12-31"


def test_last_quarter_time_resolve():
    tr = resolve_relative_time("上个季度的运费", as_of="2018-08-31")
    assert tr.start == "2018-04-01"
    assert tr.end == "2018-06-30"
    assert tr.is_default is False


def test_current_quarter_time_resolve():
    tr = resolve_relative_time("本季度", as_of="2018-08-31")
    assert tr.start == "2018-07-01"
    assert tr.end == "2018-09-30"


def test_json_ready_decimal_and_date():
    payload = {"gmv": Decimal("300.00"), "d": date(2018, 1, 5), "nested": [Decimal("1.5")]}
    ready = json_ready(payload)
    json.dumps(ready)  # must not raise
    assert ready["gmv"] == 300
    assert ready["d"] == "2018-01-05"
    assert ready["nested"][0] == 1.5


def test_descriptive_queries_coerce_analyze_to_query():
    for q in [
        "按月看商品销售额趋势",
        "按月看订单数趋势",
        "按月看销量趋势",
        "比较各卖家的商品销售额",
        "卖家州的商品销售额排名",
        "各品类的商品销售额是多少？",
    ]:
        assert looks_like_descriptive_query(q) is True
        assert coerce_route_for_question(q, Route.analyze) == Route.query


def test_cause_analysis_stays_analyze():
    q = "为什么最近差评变多了"
    assert looks_like_descriptive_query(q) is False
    assert coerce_route_for_question(q, Route.analyze) == Route.analyze


def test_assemble_coerces_trend_route():
    catalog = load_metric_catalog()
    model = IntentModelOutput(route=Route.analyze, metrics=["gmv"], dimensions=["month"])
    intent = assemble_intent(
        model,
        scope=build_scope("ops", None),
        as_of="2018-08-31",
        question="按月看商品销售额趋势",
        catalog=catalog,
        valid_start="2018-01-05",
        valid_end="2018-05-08",
    )
    assert intent.route == Route.query
