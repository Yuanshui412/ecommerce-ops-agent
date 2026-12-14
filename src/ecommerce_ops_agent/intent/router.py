"""Intent understanding + routing. scope is always system-filled."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import ValidationError

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import (
    ClarifyPayload,
    Intent,
    IntentModelOutput,
    Route,
    Scope,
    TimeRange,
)
from ecommerce_ops_agent.intent.normalize import (
    coerce_route_for_question,
    looks_like_canceled_review_count,
    looks_like_full_dimension_breakdown,
    looks_like_payment_order_count,
    looks_like_highest_seller,
    looks_like_cancel_vs_normal_review,
    looks_like_late_vs_ontime,
    looks_like_payment_freight_contrast,
    looks_like_payment_type_review,
    looks_like_period_trend,
    looks_like_review_by_category,
    looks_like_review_by_customer_state,
    looks_like_single_highest,
    looks_like_status_comparison,
    map_metric_ids,
    normalize_intent_payload,
    parse_compare_months,
    question_has_time_hint,
    requested_period_grain,
)
from ecommerce_ops_agent.intent.time_resolve import (
    fetch_valid_order_period,
    resolve_relative_time,
    time_assumption_texts,
)
from ecommerce_ops_agent.intent.merge import (
    looks_like_bare_followup,
    merge_intent_fields,
    resolve_bare_month_followup,
    missing_context_clarify,
    summarize_intent_for_prompt,
)
from ecommerce_ops_agent.intent.unsupported import (
    detect_irrelevant,
    detect_merchant_cross_seller,
    detect_unsupported,
)
from ecommerce_ops_agent.llm.client import LLMClient, LLMError
from ecommerce_ops_agent.metrics.loader import MetricCatalog, load_metric_catalog

INTENT_SYSTEM = """你是电商经营问数/分析系统的意图解析器。
只输出 JSON 对象。字段类型必须严格如下：
- route: string，取值 query|analyze|clarify|unsupported|irrelevant|execute_followup|report
- metrics: string 数组（口径目录中的 id，例如 ["gmv"]；不要用 sales_amount 等自造英文名）
- time_expression: string 或 null（仅当用户原话提到时间时填写；用户未提及时必须为 null）
- time_start / time_end: string 或 null（YYYY-MM-DD；仅用户明确给出时填写，禁止自行编造）
- compare_with: string 或 object 或 null
- dimensions: string 数组（无则 []）
- filters: object 映射（无则 {}，不要用 []）
- order_by: string 数组（无则 []，不要用 null）
- limit: integer 或 null
- analysis_focus: string 数组（无则 []；不要用单个字符串或 null）
- assumptions: string 数组（无则 []）
- clarify_question: string 或 null
- clarify_options: string 数组（无则 []）
- unsupported_reason: string 或 null
禁止输出 scope / seller_id / role（由系统填入）。
数据截止约 2018-08；相对时间由系统按基准日换算。

路由规则（必须遵守）：
- query：单指标取数、趋势（如按月看销售额趋势）、排名、对比、按维度拆分/分布。这些都要返回数字表，route 必须是 query。
- analyze：仅当用户在问「为什么 / 原因 / 怎么处理」等因果分析时使用。不要把趋势、排名、对比、维度拆分写成 analyze。
- 流量/转化/库存/利润/退款金额/按商品名 → unsupported。
- 缺关键指标且无法推断 → clarify，一次只问一件事并给 options。
- 仅缺时间或仅缺是否含运费时不要 clarify，也不要自行填写“最近30天”；把 time_expression/time_start/time_end 留空，由系统默认。
- 用户说了「上个季度/本季度」等相对时间时，time_expression 原样保留，不要改写成绝对日期（系统换算）。
- 「比较2月和5月」这类无年份的月份对比：time_expression 填用户原话，不要改成 EXTRACT 月号；年份由系统按基准日补。
- 「支付金额和明细含运费对照」：metrics 用支付金额+含运费成交额，dimensions 必须 []。
- 「比较延迟和未延迟」：dimensions 用 is_late。
- 「比较各订单状态」：dimensions 用 order_status，不要加排除取消的 filters。
"""


def build_scope(role: Literal["merchant", "ops"], seller_id: str | None) -> Scope:
    if role == "merchant" and not seller_id:
        raise ValueError("merchant role requires seller_id")
    return Scope(role=role, seller_id=seller_id)


def _heuristic_intent(question: str, scope: Scope, as_of: str) -> Intent | None:
    if detect_irrelevant(question):
        return Intent(
            route=Route.irrelevant,
            unsupported_reason="问题与经营问数无关",
            scope=scope,
        )
    reason = detect_unsupported(question)
    if reason:
        return Intent(route=Route.unsupported, unsupported_reason=reason, scope=scope)
    if scope.role == "merchant":
        cross = detect_merchant_cross_seller(question, scope.seller_id)
        if cross:
            return Intent(route=Route.unsupported, unsupported_reason=cross, scope=scope)
    return None


def _apply_time(
    intent: Intent,
    as_of: str,
    *,
    valid_start: str | None = None,
    valid_end: str | None = None,
    prefer_valid_period: bool = False,
) -> Intent:
    # Prefer the user question text for relative expressions when present on time_expression.
    tr = resolve_relative_time(
        intent.time_expression,
        as_of=as_of,
        explicit_start=intent.time_range.start if intent.time_range else None,
        explicit_end=intent.time_range.end if intent.time_range else None,
        use_default_if_missing=(intent.route == Route.query and bool(intent.metrics)),
        valid_start=valid_start,
        valid_end=valid_end,
        prefer_valid_period=prefer_valid_period,
    )
    intent.time_range = tr
    assumptions = list(intent.assumptions)
    for a in time_assumption_texts(tr):
        if a not in assumptions:
            assumptions.append(a)
    if prefer_valid_period and tr.is_default:
        msg = "按月/按周/按日趋势未指定时间，已采用有效数据期以便观察多期趋势"
        if msg not in assumptions:
            assumptions.append(msg)
        if tr.end and tr.as_of_date:
            cap = f"趋势默认结束日不超过基准日 {tr.as_of_date}（实际结束 {tr.end}）"
            if cap not in assumptions:
                assumptions.append(cap)
    if intent.metrics and "gmv" in intent.metrics:
        msg = "默认商品销售额不含运费，已排除 canceled/unavailable"
        if msg not in assumptions:
            assumptions.append(msg)
    if intent.metrics and "aov" in intent.metrics:
        msg = "客单价默认口径：含运费成交额 / 订单数"
        if msg not in assumptions:
            assumptions.append(msg)
    intent.assumptions = assumptions
    return intent


def assemble_intent(
    model_out: IntentModelOutput,
    *,
    scope: Scope,
    as_of: str,
    raw: dict[str, Any] | None = None,
    question: str | None = None,
    catalog: MetricCatalog | None = None,
    valid_start: str | None = None,
    valid_end: str | None = None,
) -> Intent:
    clarify = None
    if model_out.clarify_question:
        clarify = ClarifyPayload(
            question=model_out.clarify_question,
            options=list(model_out.clarify_options or []),
        )

    metrics = list(model_out.metrics or [])
    if catalog is not None:
        metrics = map_metric_ids(metrics, catalog)

    # Do not treat model-invented time as user-specified.
    time_expression = model_out.time_expression
    time_start = model_out.time_start
    time_end = model_out.time_end
    if question is not None and not question_has_time_hint(question):
        time_expression = None
        time_start = None
        time_end = None
    elif question is not None and question_has_time_hint(question):
        # Prefer the user's own wording for relative expressions (e.g. 上个季度),
        # so system conversion does not depend on model rewriting.
        if (
            re_has_relative_quarter(question)
            or re_has_relative_month(question)
            or re_has_relative_year(question)
            or parse_compare_months(question, as_of_year=int(str(as_of)[:4])) is not None
        ):
            time_expression = question
            time_start = None
            time_end = None

    tr = TimeRange(
        start=time_start,
        end=time_end,
        expression=time_expression,
        as_of_date=as_of,
    )

    route = model_out.route
    if question is not None:
        route = coerce_route_for_question(question, route)

    # If model said query but metrics could not be mapped, ask for clarification.
    if route == Route.query and not metrics:
        route = Route.clarify
        clarify = ClarifyPayload(
            question="未能识别指标。你想查询哪类指标？",
            options=["商品销售额", "订单数", "差评率", "延迟送达率"],
        )

    intent = Intent(
        route=route,
        metrics=metrics,
        time_range=tr,
        time_expression=time_expression,
        compare_with=model_out.compare_with,
        dimensions=list(model_out.dimensions or []),
        filters=dict(model_out.filters or {}),
        order_by=list(model_out.order_by or []),
        limit=model_out.limit,
        analysis_focus=list(model_out.analysis_focus or []),
        assumptions=list(model_out.assumptions or []),
        clarify=clarify,
        unsupported_reason=model_out.unsupported_reason,
        scope=scope,
        raw_model=raw,
    )
    # Strip any leaked scope from raw
    if intent.raw_model:
        intent.raw_model.pop("scope", None)
        intent.raw_model.pop("seller_id", None)
        intent.raw_model.pop("role", None)
    prefer_valid = bool(question and looks_like_period_trend(question))
    if question:
        grain = requested_period_grain(question)
        if grain and prefer_valid:
            # Period trend: force the requested time grain. Keep extra dims only
            # when the question clearly asks for another breakdown.
            import re as _re
            extra_dim_asked = bool(
                _re.search(
                    r"按(支付|类目|品类|卖家|客户州|卖家州|状态|评价)|各(支付|类目|品类|卖家|州)",
                    question or "",
                )
            )
            if extra_dim_asked:
                dim_aliases = {
                    "month": {"month", "ym", "year_month", "月"},
                    "week": {"week", "周"},
                    "day": {"day", "date", "日"},
                    "quarter": {"quarter", "季", "季度"},
                }
                have = {d.lower() for d in intent.dimensions}
                if not (have & dim_aliases.get(grain, set())):
                    intent.dimensions = [grain] + list(intent.dimensions)
            else:
                intent.dimensions = [grain]
        if looks_like_single_highest(question):
            # 最高/最多 without top-N → one row
            if intent.limit is None or intent.limit > 1:
                intent.limit = 1
        if looks_like_full_dimension_breakdown(question):
            # 比较各… must not collapse to LIMIT 1
            intent.limit = None
        # --- Reviewer round-3 deterministic coercions ---
        year = int(str(as_of)[:4])
        month_windows = parse_compare_months(question, as_of_year=year)
        if month_windows:
            intent.filters = dict(intent.filters or {})
            intent.filters["month_windows"] = [list(w) for w in month_windows]
            dims_lower = [d.lower() for d in intent.dimensions]
            if "month" not in dims_lower:
                intent.dimensions = ["month"] + list(intent.dimensions)
            intent.time_range = TimeRange(
                start=month_windows[0][0],
                end=_iso_day_before(month_windows[-1][1]),
                expression=question,
                as_of_date=str(as_of)[:10],
                is_default=False,
            )
            intent.time_expression = question
            for bad in ("is_canceled_or_unavailable",):
                intent.filters.pop(bad, None)
        if looks_like_status_comparison(question):
            if "order_status" not in [d.lower() for d in intent.dimensions]:
                intent.dimensions = ["order_status"]
            intent.filters = {
                k: v
                for k, v in (intent.filters or {}).items()
                if k not in ("is_canceled_or_unavailable", "exclude_canceled")
            }
            msg = "比较各订单状态时保留 canceled/unavailable，不加销售默认过滤"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_late_vs_ontime(question):
            intent.dimensions = ["is_late"]
            if not intent.metrics:
                intent.metrics = ["delivered_orders"]
            intent.filters = dict(intent.filters or {})
            intent.filters["order_status"] = "delivered"
            intent.filters["is_late_not_null"] = True
            msg = "比较延迟与未延迟：按 is_late 分组，并排除 is_late IS NULL"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_cancel_vs_normal_review(question):
            intent.metrics = ["avg_review_score"]
            intent.dimensions = ["order_status"]
            intent.filters = {
                k: v
                for k, v in (intent.filters or {}).items()
                if k not in ("is_canceled_or_unavailable", "exclude_canceled", "order_status")
            }
            intent.order_by = []
            intent.limit = None
            msg = "取消 vs 正常订单评价分：按 order_status 分组 AVG(review_score)，直接查 v_order_reviews；不要只返回取消单评价条数"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_highest_seller(question):
            if "seller_id" not in [d.lower() for d in intent.dimensions]:
                intent.dimensions = ["seller_id"] + list(intent.dimensions)
            if intent.limit is None or intent.limit > 1:
                intent.limit = 1
            msg = "最高卖家：按 seller_id 分组取最高一行，不要聚成全平台合计"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_payment_order_count(question):
            intent.metrics = ["payment_type_orders"]
            intent.dimensions = []
            intent.filters = {}
            intent.assumptions.append("有支付记录的订单数：COUNT(DISTINCT order_id) FROM v_payments，不加销售状态过滤")
        if looks_like_review_by_category(question):
            # reinforce: join may weight by items; prefer distinct order-category if joining
            msg2 = "类目平均评价：若 JOIN 明细，按 (order_id, category) 去重后再 AVG，避免一件多行放大"
            if msg2 not in intent.assumptions:
                intent.assumptions.append(msg2)
        if looks_like_payment_freight_contrast(question):
            intent.metrics = ["payment_type_value", "gmv_with_freight"]
            intent.dimensions = []
            intent.order_by = []
            intent.limit = None
            msg = "支付金额与含运费明细对照：单行两列合计"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_review_by_category(question):
            if "category" not in [d.lower() for d in intent.dimensions]:
                intent.dimensions = ["category"]
            msg = "类目评价：保留空类目一组；不要过滤 category IS NOT NULL"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_review_by_customer_state(question):
            intent.dimensions = ["customer_state"]
            msg = "客户州评价：直接查 v_order_reviews.customer_state，不要关联明细"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_canceled_review_count(question):
            intent.metrics = ["review_count"]
            intent.filters = dict(intent.filters or {})
            intent.filters["order_status"] = "canceled"
            msg = "取消订单评价数：直接用 v_order_reviews.order_status='canceled'"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if looks_like_payment_type_review(question):
            intent.dimensions = ["payment_type"]
            msg = "支付方式评价：一单多支付时评价计入每一种 payment_type"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
        if "avg_delivery_days" in intent.metrics:
            msg = "平均送达天数按 order_id 去重后再平均"
            if msg not in intent.assumptions:
                intent.assumptions.append(msg)
    return _apply_time(
        intent,
        as_of,
        valid_start=valid_start,
        valid_end=valid_end,
        prefer_valid_period=prefer_valid,
    )


def re_has_relative_quarter(question: str) -> bool:
    import re

    return bool(
        re.search(
            r"上个季度|上一季度|上季度|本季度|这个季度|这季度|下个季度|下一季度|下季度|last\s+quarter|this\s+quarter",
            question or "",
            re.I,
        )
    )


def re_has_relative_month(question: str) -> bool:
    import re

    return bool(re.search(r"上个月|上月|last\s+month", question or "", re.I))


def re_has_relative_year(question: str) -> bool:
    import re

    return bool(re.search(r"今年以来|今年|本年|去年(?!同期|同月|同季)", question or ""))


def route_question(
    question: str,
    *,
    role: Literal["merchant", "ops"],
    seller_id: str | None = None,
    as_of_date: str | None = None,
    catalog: MetricCatalog | None = None,
    llm: LLMClient | None = None,
    settings: Settings | None = None,
    allow_heuristic_only: bool = False,
    previous_intent: Intent | None = None,
) -> Intent:
    settings = settings or get_settings()
    as_of = as_of_date or settings.as_of_date
    scope = build_scope(role, seller_id)
    catalog = catalog or load_metric_catalog()
    valid_start, valid_end = fetch_valid_order_period(settings)

    early = _heuristic_intent(question, scope, as_of)
    if early:
        return early

    # Bare follow-up without reusable prior intent: do not invent context.
    if previous_intent is None and looks_like_bare_followup(question):
        return missing_context_clarify(scope=scope)

    if allow_heuristic_only or not (llm or LLMClient(settings)).available:
        # Without LLM: only safe deterministic routes
        return Intent(
            route=Route.clarify,
            clarify=ClarifyPayload(
                question="需要调用模型才能完成意图理解。当前未配置 LLM_API_KEY。你想先查哪类指标？",
                options=["商品销售额", "订单数", "差评率", "延迟送达率"],
            ),
            assumptions=["未配置 LLM_API_KEY，无法完成完整意图解析"],
            scope=scope,
        )

    client = llm or LLMClient(settings)
    prior_block = ""
    if previous_intent is not None:
        prior_block = (chr(10) * 2) + summarize_intent_for_prompt(previous_intent) + chr(10)
    user = (
        "口径目录:" + chr(10)
        + catalog.prompt_catalog()
        + chr(10) + chr(10)
        + prior_block
        + "用户问题: " + str(question) + chr(10)
        + "基准日: " + str(as_of) + chr(10)
        + '只输出 JSON。'
    )

    try:
        raw = client.chat_json(system=INTENT_SYSTEM, user=user, temperature=0)
    except LLMError:
        raise

    # Never trust model scope
    raw.pop("scope", None)
    raw.pop("seller_id", None)
    raw.pop("role", None)

    try:
        normalized = normalize_intent_payload(raw)
        model_out = IntentModelOutput.model_validate(normalized)
    except ValidationError as exc:
        return Intent(
            route=Route.clarify,
            clarify=ClarifyPayload(
                question="意图解析结果格式不稳定，请换一种更具体的问法，或指定指标与时间。",
                options=["商品销售额", "订单数", "差评率", "延迟送达率"],
            ),
            assumptions=[f"意图 JSON 校验失败，已转为受控追问：{exc.error_count()} 个字段问题"],
            scope=scope,
            raw_model=raw if isinstance(raw, dict) else None,
        )

    intent = assemble_intent(
        model_out,
        scope=scope,
        as_of=as_of,
        raw=normalized,
        question=question,
        catalog=catalog,
        valid_start=valid_start,
        valid_end=valid_end,
    )

    if previous_intent is not None:
        intent = merge_intent_fields(previous_intent, intent, scope=scope, question=question)
        intent = resolve_bare_month_followup(intent, previous_intent, question=question)
        # Re-apply time resolution after merge so retained expressions convert.
        # Explicit start/end set above are kept by resolve_relative_time.
        prefer_valid = bool(question and looks_like_period_trend(question))
        intent = _apply_time(
            intent,
            as_of,
            valid_start=valid_start,
            valid_end=valid_end,
            prefer_valid_period=prefer_valid,
        )
        # Ensure scope remains the current request scope after merge/time.
        intent.scope = scope

    return intent



def _iso_day_before(iso_day: str) -> str:
    from datetime import date, timedelta

    d = date.fromisoformat(iso_day[:10])
    return (d - timedelta(days=1)).isoformat()
