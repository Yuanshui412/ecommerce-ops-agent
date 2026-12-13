"""Structured metric direct-query: build Intent from metric_id, skip NL routing."""

from __future__ import annotations

from typing import Any, Literal

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.intent.router import build_scope
from ecommerce_ops_agent.intent.time_resolve import (
    fetch_valid_order_period,
    resolve_relative_time,
    time_assumption_texts,
)
from ecommerce_ops_agent.metrics.loader import MetricCatalog, load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine, QueryResult


class DirectQueryError(Exception):
    """Client-facing structured direct-query failure (unknown metric, bad params)."""

    def __init__(self, message: str, *, http_status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status


def _unsupported_topic_ids(catalog: MetricCatalog) -> set[str]:
    ids: set[str] = set()
    for item in catalog.unsupported_topics or []:
        if isinstance(item, dict) and item.get("id"):
            ids.add(str(item["id"]))
        elif isinstance(item, str):
            ids.add(item)
    return ids


def build_direct_intent(
    metric_id: str,
    *,
    role: Literal["merchant", "ops"],
    seller_id: str | None = None,
    time_start: str | None = None,
    time_end: str | None = None,
    time_expression: str | None = None,
    dimensions: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    order_by: list[str] | None = None,
    limit: int | None = None,
    as_of_date: str | None = None,
    catalog: MetricCatalog | None = None,
    settings: Settings | None = None,
) -> Intent:
    """Map structured params to a query Intent. Does not call the intent LLM."""
    settings = settings or get_settings()
    catalog = catalog or load_metric_catalog()
    mid = (metric_id or "").strip()
    if not mid:
        raise DirectQueryError("metric_id is required")

    unsupported = _unsupported_topic_ids(catalog)
    if mid in unsupported:
        raise DirectQueryError(f"metric_id={mid} 属于不支持主题，无法直查")
    if mid not in catalog.metrics:
        raise DirectQueryError(f"未知 metric_id: {mid}")

    try:
        scope = build_scope(role, seller_id)
    except ValueError as exc:
        raise DirectQueryError(str(exc)) from exc

    as_of = as_of_date or settings.as_of_date
    valid_start, valid_end = fetch_valid_order_period(settings)
    tr = resolve_relative_time(
        time_expression,
        as_of=as_of,
        explicit_start=time_start,
        explicit_end=time_end,
        use_default_if_missing=True,
        valid_start=valid_start,
        valid_end=valid_end,
        prefer_valid_period=False,
    )
    assumptions = list(time_assumption_texts(tr))
    assumptions.append(f"结构化直查 metric_id={mid}，已跳过自然语言意图理解")
    if mid == "gmv":
        msg = "默认商品销售额不含运费，已排除 canceled/unavailable"
        if msg not in assumptions:
            assumptions.append(msg)
    if mid == "aov":
        msg = "客单价默认口径：含运费成交额 / 订单数"
        if msg not in assumptions:
            assumptions.append(msg)

    return Intent(
        route=Route.query,
        metrics=[mid],
        time_range=tr,
        time_expression=time_expression or tr.expression,
        compare_with=None,
        dimensions=list(dimensions or []),
        filters=dict(filters or {}),
        order_by=list(order_by or []),
        limit=limit,
        analysis_focus=[],
        assumptions=assumptions,
        scope=scope,
    )


def run_direct_query(
    metric_id: str,
    *,
    role: Literal["merchant", "ops"],
    seller_id: str | None = None,
    time_start: str | None = None,
    time_end: str | None = None,
    time_expression: str | None = None,
    dimensions: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    order_by: list[str] | None = None,
    limit: int | None = None,
    as_of_date: str | None = None,
    catalog: MetricCatalog | None = None,
    settings: Settings | None = None,
    engine: QueryEngine | None = None,
) -> tuple[Intent, QueryResult]:
    """Build Intent and run shared QueryEngine (same validation / scope as NL query)."""
    settings = settings or get_settings()
    catalog = catalog or load_metric_catalog()
    intent = build_direct_intent(
        metric_id,
        role=role,
        seller_id=seller_id,
        time_start=time_start,
        time_end=time_end,
        time_expression=time_expression,
        dimensions=dimensions,
        filters=filters,
        order_by=order_by,
        limit=limit,
        as_of_date=as_of_date,
        catalog=catalog,
        settings=settings,
    )
    qe = engine or QueryEngine(catalog=catalog, settings=settings)
    question = f"[direct_query] metric_id={metric_id}"
    result = qe.run(intent, question=question)
    return intent, result
