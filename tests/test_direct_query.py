"""P1 structured direct query validation. No real model calls (mock LLM / validate only)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.direct import DirectQueryError, build_direct_intent
from ecommerce_ops_agent.query.sql_validate import validate_sql


client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_build_direct_intent_gmv():
    intent = build_direct_intent(
        "gmv",
        role="ops",
        time_start="2018-07-01",
        time_end="2018-07-31",
    )
    assert intent.route == Route.query
    assert intent.metrics == ["gmv"]
    assert intent.scope is not None
    assert intent.scope.role == "ops"
    assert intent.time_range is not None
    assert intent.time_range.start == "2018-07-01"


def test_unknown_metric_id():
    with pytest.raises(DirectQueryError) as ei:
        build_direct_intent("not_a_real_metric", role="ops", time_expression="上个月")
    assert "未知" in str(ei.value) or "not_a_real_metric" in str(ei.value)


def test_unsupported_topic_metric_id():
    with pytest.raises(DirectQueryError):
        build_direct_intent("traffic", role="ops", time_expression="上个月")


def test_merchant_requires_seller_id():
    with pytest.raises(DirectQueryError):
        build_direct_intent("gmv", role="merchant", seller_id=None, time_expression="上个月")


def test_merchant_direct_intent_has_scope():
    intent = build_direct_intent(
        "gmv",
        role="merchant",
        seller_id="sample_s1",
        time_start="2018-07-01",
        time_end="2018-07-31",
    )
    assert intent.scope is not None
    assert intent.scope.seller_id == "sample_s1"


def test_validator_rejects_merchant_sql_without_seller_filter():
    sql = (
        "SELECT SUM(price) AS gmv FROM olist.v_order_items "
        "WHERE order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01' "
        "AND is_canceled_or_unavailable = FALSE"
    )
    v = validate_sql(sql, role="merchant", seller_id="sample_s1")
    assert not v.ok
    assert any("seller_id" in e for e in v.errors)


def test_api_unknown_metric_no_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    res = client.post(
        "/metrics/query",
        json={"metric_id": "does_not_exist", "role": "ops", "time_expression": "上个月"},
    )
    assert res.status_code == 400
    assert "未知" in res.json()["detail"] or "does_not_exist" in res.json()["detail"]


def test_api_merchant_requires_seller(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    res = client.post(
        "/metrics/query",
        json={"metric_id": "gmv", "role": "merchant", "time_start": "2018-07-01", "time_end": "2018-07-31"},
    )
    assert res.status_code == 400


def test_catalog_shared_with_nl_path():
    catalog = load_metric_catalog()
    intent = build_direct_intent("gmv", role="ops", time_start="2018-07-01", time_end="2018-07-31", catalog=catalog)
    assert "gmv" in catalog.metrics
    assert intent.metrics[0] in catalog.metrics
