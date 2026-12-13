"""4.6-style routing checks. Skip cleanly when no model key is configured."""

from __future__ import annotations

import pytest

from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.intent.models import Route
from ecommerce_ops_agent.intent.router import route_question


@pytest.fixture(autouse=True)
def _clear_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _require_model():
    if not get_settings().llm_api_key:
        pytest.skip("LLM_API_KEY not configured")


def test_route_query_sales_with_model():
    _require_model()
    intent = route_question("2018年商品销售额是多少？", role="ops")
    assert intent.route == Route.query
    assert "gmv" in intent.metrics
    assert intent.scope is not None
    assert intent.scope.role == "ops"
    assert intent.scope.seller_id is None
    assert intent.time_range and intent.time_range.start and intent.time_range.end


def test_route_unsupported_traffic_with_model():
    _require_model()
    intent = route_question("店铺流量是多少？", role="ops")
    assert intent.route == Route.unsupported


def test_merchant_scope_not_overwritten_by_model():
    _require_model()
    intent = route_question(
        "我的商品销售额是多少？",
        role="merchant",
        seller_id="sample_s1",
    )
    assert intent.scope is not None
    assert intent.scope.role == "merchant"
    assert intent.scope.seller_id == "sample_s1"
    if intent.raw_model:
        assert intent.raw_model.get("seller_id") in (None, "sample_s1")


@pytest.mark.parametrize(
    "question",
    [
        "按月看商品销售额趋势",
        "按月看订单数趋势",
        "按月看销量趋势",
        "比较各卖家的商品销售额",
        "卖家州的商品销售额排名",
    ],
)
def test_descriptive_routes_are_query_with_model(question):
    _require_model()
    intent = route_question(question, role="ops")
    assert intent.route == Route.query, (question, intent.route, intent.raw_model)


def test_last_quarter_freight_time_with_model():
    _require_model()
    intent = route_question("上个季度的运费", role="ops")
    assert intent.route == Route.query
    assert intent.time_range is not None
    assert intent.time_range.start == "2018-04-01"
    assert intent.time_range.end == "2018-06-30"
