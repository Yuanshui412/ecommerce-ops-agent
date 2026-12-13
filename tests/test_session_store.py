"""P1 session store + scope isolation. No real model calls."""

from __future__ import annotations

import pytest

from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.intent.session import SessionStore, reset_session_store_for_tests, scopes_equal
from ecommerce_ops_agent.pipeline.ask import ask


@pytest.fixture(autouse=True)
def _clean_store():
    reset_session_store_for_tests()
    yield
    reset_session_store_for_tests()


def _intent(metrics, start="2018-01-01", end="2018-01-31", expression="2018年1月", role="ops", seller_id=None):
    return Intent(
        route=Route.query,
        metrics=list(metrics),
        time_range=TimeRange(start=start, end=end, expression=expression, as_of_date="2018-08-31"),
        time_expression=expression,
        scope=Scope(role=role, seller_id=seller_id),
    )


def test_session_put_get_same_scope():
    store = SessionStore()
    scope = Scope(role="ops", seller_id=None)
    intent = _intent(["gmv"])
    store.put("s1", bound_scope=scope, last_intent=intent)
    got = store.get_reusable_intent("s1", scope)
    assert got is not None
    assert got.metrics == ["gmv"]
    assert got.scope is not None
    assert got.scope.role == "ops"
    assert got.scope.seller_id is None


def test_cross_seller_does_not_merge():
    store = SessionStore()
    scope_a = Scope(role="merchant", seller_id="seller_A")
    store.put("s1", bound_scope=scope_a, last_intent=_intent(["gmv"], role="merchant", seller_id="seller_A"))
    scope_b = Scope(role="merchant", seller_id="seller_B")
    assert store.get_reusable_intent("s1", scope_b) is None
    # stale entry cleared
    assert store.get("s1") is None


def test_merchant_ops_scope_mismatch():
    store = SessionStore()
    store.put("s1", bound_scope=Scope(role="ops", seller_id=None), last_intent=_intent(["gmv"]))
    assert store.get_reusable_intent("s1", Scope(role="merchant", seller_id="s1")) is None


def test_scopes_equal():
    assert scopes_equal(Scope(role="ops", seller_id=None), Scope(role="ops", seller_id=None))
    assert not scopes_equal(Scope(role="ops", seller_id=None), Scope(role="merchant", seller_id="x"))


def test_failed_unsupported_do_not_overwrite_success(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    store = reset_session_store_for_tests()
    scope = Scope(role="ops", seller_id=None)
    good = _intent(["gmv"])
    store.put("sess", bound_scope=scope, last_intent=good)

    # unsupported path (heuristic) must not overwrite
    out = ask("店铺流量是多少？", role="ops", session_id="sess", session_store=store)
    assert out["status"] == "unsupported"
    reused = store.get_reusable_intent("sess", scope)
    assert reused is not None
    assert reused.metrics == ["gmv"]

    # clarify without model must not overwrite
    out2 = ask("2018年商品销售额是多少？", role="ops", session_id="sess", session_store=store)
    assert out2["status"] == "clarify"
    reused2 = store.get_reusable_intent("sess", scope)
    assert reused2 is not None
    assert reused2.metrics == ["gmv"]


def test_ask_scope_always_current_request_even_with_injected_prior(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    prior = _intent(["gmv"], role="merchant", seller_id="other_seller")
    # Inject prior that claims another seller; current request is ops.
    out = ask(
        "店铺流量是多少？",
        role="ops",
        session_id="x",
        previous_intent=prior,
    )
    assert out["scope"]["role"] == "ops"
    assert out["scope"]["seller_id"] is None
