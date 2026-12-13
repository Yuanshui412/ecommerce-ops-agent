"""P1 multi-turn merge pure functions. No real model calls."""

from __future__ import annotations

from ecommerce_ops_agent.intent.merge import (
    looks_like_bare_followup,
    merge_intent_fields,
    missing_context_clarify,
)
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.intent.router import route_question


def _prev(**kwargs):
    base = dict(
        route=Route.query,
        metrics=["gmv"],
        time_range=TimeRange(start="2018-01-01", end="2018-01-31", expression="2018年1月", as_of_date="2018-08-31"),
        time_expression="2018年1月",
        dimensions=[],
        filters={},
        scope=Scope(role="ops", seller_id=None),
    )
    base.update(kwargs)
    return Intent(**base)


def test_time_replace_keeps_metrics():
    previous = _prev()
    current = Intent(
        route=Route.query,
        metrics=[],
        time_range=TimeRange(start="2018-02-01", end="2018-02-28", expression="那2月呢", as_of_date="2018-08-31"),
        time_expression="那2月呢",
        scope=Scope(role="ops", seller_id=None),
    )
    merged = merge_intent_fields(previous, current, scope=Scope(role="ops", seller_id=None))
    assert merged.metrics == ["gmv"]
    assert merged.time_range is not None
    assert merged.time_range.start == "2018-02-01"
    assert merged.scope is not None
    assert merged.scope.role == "ops"


def test_metric_replace_keeps_time():
    previous = _prev(metrics=["units_sold"], time_expression="默认月", time_range=TimeRange(start="2018-07-01", end="2018-07-31", is_default=True))
    current = Intent(
        route=Route.query,
        metrics=["order_count"],
        time_range=None,
        time_expression=None,
        scope=Scope(role="ops", seller_id=None),
    )
    merged = merge_intent_fields(previous, current, scope=Scope(role="ops", seller_id=None))
    assert merged.metrics == ["order_count"]
    assert merged.time_range is not None
    assert merged.time_range.start == "2018-07-01"
    assert merged.time_range.end == "2018-07-31"


def test_dimensions_and_freight_override():
    previous = _prev()
    current = Intent(
        route=Route.query,
        metrics=["gmv_with_freight"],
        dimensions=["seller_id"],
        filters={"customer_state": "SP"},
        time_range=None,
        time_expression=None,
        scope=Scope(role="ops", seller_id=None),
    )
    merged = merge_intent_fields(previous, current, scope=Scope(role="ops", seller_id=None))
    assert merged.metrics == ["gmv_with_freight"]
    assert merged.dimensions == ["seller_id"]
    assert merged.filters.get("customer_state") == "SP"
    assert merged.time_range is not None
    assert merged.time_range.start == "2018-01-01"


def test_merge_scope_from_request_not_previous():
    previous = _prev(scope=Scope(role="merchant", seller_id="A"))
    current = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="merchant", seller_id="B"))
    merged = merge_intent_fields(previous, current, scope=Scope(role="merchant", seller_id="B"))
    assert merged.scope is not None
    assert merged.scope.seller_id == "B"


def test_bare_followup_without_session_clarifies(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    assert looks_like_bare_followup("那2月呢？")
    intent = route_question("那2月呢？", role="ops", previous_intent=None)
    assert intent.route == Route.clarify
    assert intent.assumptions and any("无 session" in a or "上一轮" in a for a in intent.assumptions)


def test_missing_context_clarify_helper():
    intent = missing_context_clarify(scope=Scope(role="ops", seller_id=None))
    assert intent.route == Route.clarify


class _StubLLM:
    """Deterministic intent model stub. Never calls a real model."""

    available = True

    def __init__(self, payload):
        self.payload = payload

    def chat_json(self, **kwargs):
        return dict(self.payload)


def test_default_month_after_assemble_keeps_previous_time(monkeypatch):
    """Follow-up changes metric only. Current time after default fill must not replace previous month."""
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    previous = _prev()
    stub = _StubLLM(
        {
            "route": "query",
            "metrics": ["order_count"],
            "time_expression": None,
            "time_start": None,
            "time_end": None,
            "dimensions": [],
            "filters": {},
            "order_by": [],
            "analysis_focus": [],
            "assumptions": [],
        }
    )
    merged = route_question(
        "那订单数呢？",
        role="ops",
        as_of_date="2018-08-31",
        llm=stub,
        previous_intent=previous,
    )
    assert merged.metrics == ["order_count"]
    assert merged.time_range is not None
    assert merged.time_range.start == "2018-01-01"
    assert merged.time_range.end == "2018-01-31"
    assert "实际时间范围 2018-07-01 ~ 2018-07-31" not in (merged.assumptions or [])
    assert not any(a.startswith("未指定时间，已采用默认时间") for a in (merged.assumptions or []))
    assert merged.scope is not None
    assert merged.scope.role == "ops"


def test_user_specified_time_still_replaces_previous(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    previous = _prev()
    stub = _StubLLM(
        {
            "route": "query",
            "metrics": [],
            "time_expression": "那2月呢？",
            "time_start": None,
            "time_end": None,
            "dimensions": [],
            "filters": {},
            "order_by": [],
            "analysis_focus": [],
            "assumptions": [],
        }
    )
    merged = route_question(
        "那2月呢？",
        role="ops",
        as_of_date="2018-08-31",
        llm=stub,
        previous_intent=previous,
    )
    assert merged.metrics == ["gmv"]
    assert merged.time_range is not None
    assert merged.time_range.start == "2018-02-01"
    assert merged.time_range.end == "2018-02-28"
    assert merged.time_range.is_default is False


def test_single_turn_bare_month_unchanged():
    """Single-turn parsing must not gain previous-year bare-month resolution."""
    from ecommerce_ops_agent.intent.time_resolve import resolve_relative_time

    tr = resolve_relative_time("那2月呢？", as_of="2018-08-31")
    assert tr.start is None
    assert tr.end is None


TREND_QUESTIONS_021_035 = [
    "按月看商品销售额趋势",
    "按月看订单数趋势",
    "按月看销量趋势",
    "按月看运费趋势",
    "按月看平均评价分",
    "按月看延迟送达订单数",
    "按周看订单数",
    "按月看含运费成交额",
    "按月看客户数",
    "按月看取消订单数",
    "按月看平均送达天数",
    "按季度看商品销售额",
    "按月看支付金额",
    "按月看好评率",
    "按日看订单数",
]

NO_CONTEXT_FOLLOWUPS = [
    "那2月呢？",
    "按卖家拆开看看",
    "改成含运费的",
    "只看圣保罗州",
    "那订单数呢？",
]


def test_single_turn_trend_questions_not_missing_context(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    for question in TREND_QUESTIONS_021_035:
        assert not looks_like_bare_followup(question), question
        intent = route_question(
            question,
            role="ops",
            previous_intent=None,
            allow_heuristic_only=True,
        )
        clar = intent.clarify.question if intent.clarify else ""
        assert "缺少上一轮问题上下文" not in clar, (question, intent.route, clar)


def test_no_context_short_followups_still_clarify(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    for question in NO_CONTEXT_FOLLOWUPS:
        assert looks_like_bare_followup(question), question
        intent = route_question(
            question,
            role="ops",
            previous_intent=None,
            allow_heuristic_only=True,
        )
        assert intent.route == Route.clarify, (question, intent.route)
        clar = intent.clarify.question if intent.clarify else ""
        assert "缺少上一轮问题上下文" in clar, (question, clar)

def test_short_followup_execute_route_returns_to_previous_query():
    """dev-q-089 shape: previous query + short filter follow-up labeled execute_followup."""
    previous = _prev(
        metrics=["order_count"],
        time_range=TimeRange(start="2018-07-01", end="2018-07-31", expression="默认月", is_default=True),
        time_expression="默认月",
    )
    current = Intent(
        route=Route.execute_followup,
        metrics=[],
        filters={"customer_state": "SP"},
        time_range=None,
        time_expression=None,
        scope=Scope(role="ops", seller_id=None),
    )
    merged = merge_intent_fields(
        previous,
        current,
        scope=Scope(role="ops", seller_id=None),
        question="只看圣保罗州",
    )
    assert merged.route == Route.query
    assert merged.metrics == ["order_count"]
    assert merged.filters.get("customer_state") == "SP"


def test_execution_followup_sentence_not_rewritten_to_query():
    previous = _prev(metrics=["order_count"])
    current = Intent(
        route=Route.execute_followup,
        metrics=[],
        filters={"customer_state": "SP"},
        scope=Scope(role="ops", seller_id=None),
    )
    for question in ("只看执行单", "改成批准草稿", "然后执行"):
        assert looks_like_bare_followup(question), question
        merged = merge_intent_fields(
            previous,
            current,
            scope=Scope(role="ops", seller_id=None),
            question=question,
        )
        assert merged.route == Route.execute_followup, (question, merged.route)


def test_route_question_restores_query_for_sao_paulo_followup(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    previous = _prev(
        metrics=["order_count"],
        time_range=TimeRange(start="2018-07-01", end="2018-07-31", expression="默认月", is_default=True),
        time_expression="默认月",
    )
    stub = _StubLLM(
        {
            "route": "execute_followup",
            "metrics": [],
            "time_expression": None,
            "time_start": None,
            "time_end": None,
            "dimensions": [],
            "filters": {"customer_state": "SP"},
            "order_by": [],
            "analysis_focus": [],
            "assumptions": [],
        }
    )
    merged = route_question(
        "只看圣保罗州",
        role="ops",
        as_of_date="2018-08-31",
        llm=stub,
        previous_intent=previous,
    )
    assert merged.route == Route.query
    assert merged.metrics == ["order_count"]
    assert merged.filters.get("customer_state") == "SP"


def test_route_question_keeps_execution_instruction(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    previous = _prev(metrics=["order_count"])
    stub = _StubLLM(
        {
            "route": "execute_followup",
            "metrics": [],
            "time_expression": None,
            "time_start": None,
            "time_end": None,
            "dimensions": [],
            "filters": {},
            "order_by": [],
            "analysis_focus": [],
            "assumptions": [],
        }
    )
    merged = route_question(
        "只看执行单",
        role="ops",
        as_of_date="2018-08-31",
        llm=stub,
        previous_intent=previous,
    )
    assert merged.route == Route.execute_followup
