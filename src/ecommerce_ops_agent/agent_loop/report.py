# -*- coding: utf-8 -*-
"""Dialogue-scoped business report. Role/seller from server binding only."""

from __future__ import annotations

import re

from datetime import date, timedelta
from typing import Any

from ecommerce_ops_agent.agent_loop.result_shape import (
    attach_result_shape,
    chart_kind_for_shape,
    infer_result_shape,
)
from ecommerce_ops_agent.agent_loop.turn import TurnRejected, reject_model_scope, require_active_turn
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError
from ecommerce_ops_agent.analysis.engine import AnalysisEngine
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange
from ecommerce_ops_agent.intent.time_resolve import resolve_relative_time
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine

# Forbidden content dimensions (must not invent).
FORBIDDEN_REPORT_TOPICS = ("流量", "库存", "利润", "成本", "退款", "商品标题")

_CHARTABLE = frozenset({"time_trend", "ranking_or_category", "period_compare"})


def _shift_month_back(start: date, end: date) -> tuple[date, date]:
    if start.day == 1:
        prev_end = start - timedelta(days=1)
        prev_start = date(prev_end.year, prev_end.month, 1)
        return prev_start, prev_end
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    return prev_start, prev_end


def _parse_ymd(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _table_from_query(
    *,
    metric_id: str,
    title: str,
    result: Any,
    intent_dimensions: list[str] | None = None,
    compare_with: Any = None,
) -> dict[str, Any]:
    shape = infer_result_shape(
        result.columns,
        result.rows,
        intent_dimensions=intent_dimensions,
        compare_with=compare_with,
    )
    return {
        "metric_id": metric_id,
        "title": title,
        "status": result.status,
        "columns": result.columns,
        "rows": result.rows,
        "sql": result.sql,
        "trace_id": result.trace_id,
        "result_shape": shape,
        "chart_kind": chart_kind_for_shape(shape, result.columns, result.rows),
        "intent_dimensions": list(intent_dimensions or []),
        "compare_with": compare_with,
    }


def _build_period_compare_table(
    *,
    metric_id: str,
    current_result: Any,
    baseline_result: Any,
    current_label: str,
    baseline_label: str,
) -> dict[str, Any] | None:
    """Build a two-row period_compare table from two already-validated scalar queries.

    Values come only from the query rows — never invented.
    """
    if current_result.status != "ok" or baseline_result.status != "ok":
        return None

    def _metric_value(result: Any) -> Any | None:
        rows = result.rows or []
        if not rows:
            return None
        row = rows[0]
        if metric_id in row:
            return row.get(metric_id)
        # fall back to first numeric-looking non-id column
        for k, v in row.items():
            if k in {"seller_id", "category", "customer_state", "period"}:
                continue
            return v
        return None

    cur_v = _metric_value(current_result)
    base_v = _metric_value(baseline_result)
    if cur_v is None or base_v is None:
        return None

    columns = ["period", metric_id]
    rows = [
        {"period": current_label, metric_id: cur_v},
        {"period": baseline_label, metric_id: base_v},
    ]
    shape = infer_result_shape(
        columns,
        rows,
        intent_dimensions=[],
        compare_with="previous_period",
    )
    return {
        "metric_id": metric_id,
        "title": f"{metric_id}_period_compare",
        "status": "ok",
        "columns": columns,
        "rows": rows,
        "sql": {
            "current": current_result.sql,
            "baseline": baseline_result.sql,
        },
        "trace_id": current_result.trace_id,
        "baseline_trace_id": baseline_result.trace_id,
        "result_shape": shape,
        "chart_kind": chart_kind_for_shape(shape, columns, rows),
        "intent_dimensions": [],
        "compare_with": "previous_period",
        "source": "validated_period_queries",
    }


# Narrow: only advice that asks to add charts to the report, e.g.
# "建议在2018年7月经营报告中加入以下图表：①…". Business advice that merely
# mentions 图/图表, or asks to add something else to the report, is kept.
_ADD_CHART_TO_REPORT_RE = re.compile(
    r"(加入|添加|增加|补充|加上|附上|插入)(以下|如下|下列)?(的)?图表"
)


def _asks_to_add_charts(text: str) -> bool:
    return bool(_ADD_CHART_TO_REPORT_RE.search(str(text or "")))


def _filter_redundant_chart_suggestions(
    suggestions: list[dict[str, Any]],
    *,
    has_chartable_tables: bool,
) -> list[dict[str, Any]]:
    """When the report already includes chartable tables, drop 'please add charts' advice."""
    if not has_chartable_tables:
        return list(suggestions or [])
    return [
        s
        for s in suggestions or []
        if not _asks_to_add_charts(str((s or {}).get("text") or ""))
    ]


def _strip_redundant_chart_advice_lines(answer: str, *, has_chartable_tables: bool) -> str:
    """Drop lines of the report body that ask to add charts when charts are already included."""
    if not has_chartable_tables or not answer:
        return answer
    lines = str(answer).split(chr(10))
    return chr(10).join(ln for ln in lines if not _asks_to_add_charts(ln))



def generate_ops_report(
    turn_id: str,
    params: dict[str, Any] | None = None,
    *,
    intent: Intent | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    binding = require_active_turn(turn_id)
    if intent is None:
        intent = binding.meta.get("intent")
    clean = dict(params or {})
    try:
        reject_model_scope(clean)
    except TurnRejected as exc:
        raise ToolExecutionError(str(exc), error_kind="privilege_violation", http_status=403) from exc

    # Model may only fill question and period.
    allowed = {"question", "period", "time_expression", "user_question"}
    unknown = set(clean) - allowed
    if unknown:
        raise ToolExecutionError(
            f"generate_ops_report rejects parameters: {sorted(unknown)}",
            error_kind="bad_parameters",
        )

    settings = settings or get_settings()
    as_of = binding.as_of_date or settings.as_of_date
    period = clean.get("period") or clean.get("time_expression")
    user_q = clean.get("question") or clean.get("user_question") or binding.question

    catalog = load_metric_catalog()
    llm = LLMClient(settings)
    engine = QueryEngine(catalog=catalog, llm=llm, settings=settings)
    scope = Scope(role=binding.role, seller_id=binding.seller_id)

    tr = resolve_relative_time(
        period or (intent.time_expression if intent else None),
        as_of=as_of,
        explicit_start=intent.time_range.start if intent and intent.time_range else None,
        explicit_end=intent.time_range.end if intent and intent.time_range else None,
        use_default_if_missing=True,
    )

    metric_ids = ["gmv", "order_count", "aov"]
    metric_ids = [m for m in metric_ids if m in catalog.metrics]
    if not metric_ids:
        metric_ids = list(catalog.metrics.keys())[:3]

    tables: list[dict[str, Any]] = []
    query_trace_ids: list[str] = []
    assumptions: list[str] = [
        f"数据基准日 {as_of}",
        f"角色 {scope.role}" + (f"，卖家 {scope.seller_id}" if scope.seller_id else "（运营全站）"),
    ]
    if tr.start or tr.end:
        assumptions.append(f"报告周期 {tr.start or '?'} ~ {tr.end or '?'}")

    def _run_query(
        mid: str,
        *,
        time_range: TimeRange,
        time_expression: str | None,
        dimensions: list[str] | None = None,
        compare_with: Any = None,
        question_suffix: str = "",
    ) -> Any:
        q_intent = Intent(
            route=Route.query,
            metrics=[mid],
            time_range=time_range,
            time_expression=time_expression,
            dimensions=list(dimensions or []),
            compare_with=compare_with,
            scope=scope,
            assumptions=list(assumptions),
        )
        result = engine.run(q_intent, question=f"{user_q}{question_suffix}")
        if result.trace_id:
            query_trace_ids.append(result.trace_id)
        return result

    current_tr = TimeRange(
        start=tr.start,
        end=tr.end,
        expression=period or tr.expression,
        as_of_date=as_of,
        is_default=tr.is_default,
    )

    # 1) KPI scalars for the report period (summary, may be non-chartable).
    kpi_results: dict[str, Any] = {}
    for mid in metric_ids:
        result = _run_query(
            mid,
            time_range=current_tr,
            time_expression=period or tr.expression,
            question_suffix=f"（报告指标 {mid}）",
        )
        kpi_results[mid] = result
        tables.append(
            _table_from_query(
                metric_id=mid,
                title=mid,
                result=result,
                intent_dimensions=[],
                compare_with=None,
            )
        )

    # 2) Chartable: category ranking for primary metric (bar).
    primary_metric = metric_ids[0]
    cat_result = _run_query(
        primary_metric,
        time_range=current_tr,
        time_expression=period or tr.expression,
        dimensions=["category"],
        question_suffix=f"（报告类目分布 {primary_metric}）",
    )
    cat_table = _table_from_query(
        metric_id=primary_metric,
        title=f"{primary_metric}_by_category",
        result=cat_result,
        intent_dimensions=["category"],
        compare_with=None,
    )
    tables.append(cat_table)

    # 3) Chartable: period compare from validated current + baseline KPI queries (grouped_bar).
    cur_start = _parse_ymd(tr.start)
    cur_end = _parse_ymd(tr.end)
    if cur_start and cur_end and primary_metric in kpi_results:
        b0, b1 = _shift_month_back(cur_start, cur_end)
        baseline_tr = TimeRange(
            start=b0.isoformat(),
            end=b1.isoformat(),
            expression="上期",
            as_of_date=as_of,
            is_default=False,
        )
        assumptions.append(
            f"环比基期 {b0.isoformat()} ~ {b1.isoformat()}（由报告周期前移一个月）"
        )
        base_result = _run_query(
            primary_metric,
            time_range=baseline_tr,
            time_expression="上期",
            question_suffix=f"（报告基期 {primary_metric}）",
        )
        compare_table = _build_period_compare_table(
            metric_id=primary_metric,
            current_result=kpi_results[primary_metric],
            baseline_result=base_result,
            current_label="本期",
            baseline_label="上期",
        )
        if compare_table is not None:
            tables.append(compare_table)

    # Light analysis for conclusions + suggestions (may create tickets; no write).
    analysis_payload: dict[str, Any] = {}
    a_intent = Intent(
        route=Route.analyze,
        metrics=metric_ids[:1] or ["gmv"],
        time_range=current_tr,
        time_expression=period or tr.expression,
        analysis_focus=["经营概况"],
        scope=scope,
        assumptions=list(assumptions),
    )
    try:
        a_result = AnalysisEngine(catalog=catalog, llm=llm, settings=settings).run(
            a_intent, question=user_q
        )
        analysis_payload = {
            "analysis_id": a_result.analysis_id,
            "findings": a_result.findings,
            "suggestions": a_result.suggestions,
            "tickets": a_result.tickets,
            "answer": a_result.answer,
            "status": a_result.status,
            "blocked_ungrounded": a_result.blocked_ungrounded,
            "query_trace_ids": a_result.query_trace_ids,
        }
        for tid in a_result.query_trace_ids or []:
            if tid not in query_trace_ids:
                query_trace_ids.append(tid)
    except Exception as exc:  # noqa: BLE001 — report still returns tables
        analysis_payload = {
            "status": "partial",
            "answer": f"分析结论暂不可用：{exc}",
            "findings": [],
            "suggestions": [],
            "tickets": [],
        }

    suggestions_raw = list(analysis_payload.get("suggestions") or [])
    chartable = [
        t
        for t in tables
        if t.get("status") == "ok"
        and t.get("result_shape") in _CHARTABLE
        and t.get("chart_kind") in {"line", "bar", "grouped_bar"}
        and isinstance(t.get("rows"), list)
        and len(t.get("rows") or []) >= 2
    ]
    # Primary table prefers a chartable validated table; else first ok KPI.
    primary = chartable[0] if chartable else next(
        (t for t in tables if t.get("status") == "ok" and t.get("columns")),
        tables[0] if tables else {},
    )

    answer_lines = [
        "经营报告",
        f"- 周期：{tr.start or '（默认）'} ~ {tr.end or '（默认）'}",
        f"- 数据基准日：{as_of}",
        f"- 角色与卖家范围：{scope.role}"
        + (f" / {scope.seller_id}" if scope.seller_id else " / 全站"),
        "",
    ]
    if chartable:
        kinds = sorted({str(t.get("chart_kind")) for t in chartable})
        answer_lines.append(
            "结构化结果含可画图表的数据表（形态："
            + "、".join(kinds)
            + "）；图表数值取自同次已校验查询的 rows。"
        )
        for t in chartable:
            answer_lines.append(
                f"- 表 {t.get('title')}: result_shape={t.get('result_shape')}, "
                f"chart_kind={t.get('chart_kind')}, rows={len(t.get('rows') or [])}"
            )
    else:
        answer_lines.append(
            "本次报告未产出可画折线/柱状/分组柱状的数据表；仅返回已校验的指标表，不以图表文案代替。"
        )
    answer_lines.append("结论必须引用查询结果。")
    if analysis_payload.get("answer"):
        answer_lines.extend(
            [
                "",
                _strip_redundant_chart_advice_lines(
                    str(analysis_payload["answer"]),
                    has_chartable_tables=bool(chartable),
                ),
            ]
        )

    answer = chr(10).join(answer_lines)

    payload: dict[str, Any] = {
        "status": "ok" if any(t.get("status") == "ok" for t in tables) else "failed",
        "route": "report",
        "answer": answer,
        "period": {"start": tr.start, "end": tr.end, "expression": period or tr.expression},
        "as_of_date": as_of,
        "scope": scope.model_dump(),
        "tables": tables,
        "columns": primary.get("columns"),
        "rows": primary.get("rows"),
        "result_shape": primary.get("result_shape"),
        "chart_kind": primary.get("chart_kind"),
        "chartable_tables": [
            {
                "title": t.get("title"),
                "result_shape": t.get("result_shape"),
                "chart_kind": t.get("chart_kind"),
                "rows_n": len(t.get("rows") or []),
                "trace_id": t.get("trace_id"),
            }
            for t in chartable
        ],
        "findings": analysis_payload.get("findings") or [],
        "suggestions": _filter_redundant_chart_suggestions(
            suggestions_raw, has_chartable_tables=bool(chartable)
        ),
        "tickets": analysis_payload.get("tickets") or [],
        "analysis_id": analysis_payload.get("analysis_id"),
        "query_trace_ids": query_trace_ids,
        "trace_id": query_trace_ids[0] if query_trace_ids else None,
        "assumptions": assumptions,
        "export_supported": False,
        "schedule_supported": False,
        "save_supported": False,
        "share_supported": False,
    }
    # Do not let attach_result_shape overwrite a chartable primary with scalar inference
    # from mismatched intent dims; re-assert primary shape after attach.
    out = attach_result_shape(payload, intent=intent.model_dump(mode="json") if intent else None)
    if primary.get("result_shape"):
        out["result_shape"] = primary.get("result_shape")
        out["chart_kind"] = primary.get("chart_kind")
        out["columns"] = primary.get("columns")
        out["rows"] = primary.get("rows")
    return out
