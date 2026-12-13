"""SQL generation prompt + LLM call for query path."""

from __future__ import annotations

from ecommerce_ops_agent.intent.models import Intent
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import MetricCatalog

VIEW_DOCS = """
可用问数视图（必须 schema 前缀 olist. 或仅用视图名）：
- olist.v_order_items: 一件商品一行；含 price, freight_value, price_with_freight, seller_id, order_status,
  order_purchase_timestamp, is_canceled_or_unavailable, is_late, delivery_days, category,
  customer_unique_id, customer_state, seller_state
- olist.v_orders: 订单×卖家粒度（同一 order_id 可多行）；含 seller_gmv, item_count, is_late, delivery_days, customer_unique_id
- olist.v_order_reviews: 订单一条评价（已去重）；含 review_score、order_purchase_timestamp、order_status、customer_state。运营侧评价统计直接查此视图，不要为取时间/状态/客户州去 JOIN/LEFT JOIN/IN/EXISTS 关联 v_orders 或 v_order_items（无明细订单不在那些视图里，会丢评价行）。
- olist.v_payments: 支付一行；含 order_purchase_timestamp；仅全平台支付分析，不要按卖家拆 payment_value
规则：
- 只生成单条 SELECT；不要 INSERT/UPDATE/DELETE；不要访问原始表。
- 严格遵守各指标口径块里的 default_filters：若为空（如运费 freight、客户数 customer_count、复购、评价类），禁止再加 is_canceled_or_unavailable = FALSE 或 order_status 销售类过滤。
- 商品销售额 = SUM(price) 且排除 canceled/unavailable（可用 is_canceled_or_unavailable = FALSE）。
- 客单价默认 = 含运费成交额 / 订单数。
- 客户数用 COUNT(DISTINCT customer_unique_id)；不要对客户数加销售状态过滤。
- 复购客户：按 customer_unique_id 分组，必须 HAVING COUNT(DISTINCT order_id) >= 2（v_orders 是订单×卖家，禁止 COUNT(*) >= 2）。
- 平均送达天数 grain=order：必须先按 order_id 去重（DISTINCT ON (order_id)）再 AVG(delivery_days)；禁止在 v_order_items 行级或未去重的 v_orders（订单×卖家）上直接 AVG。
- 比较各订单状态：必须保留 canceled/unavailable，禁止加 is_canceled_or_unavailable = FALSE。
- 比较延迟与未延迟：按 is_late GROUP BY 返回两行（未延迟/延迟），WHERE 须 is_late IS NOT NULL，不要聚成单行双列计数。
- filters 含 is_late_not_null 时必须加 is_late IS NOT NULL。
- 「最高的卖家」：按 seller_id 分组取最高一行，禁止无维度全平台合计。
- 类目平均评价：JOIN 明细时按 (order_id, category) 去重后再 AVG(review_score)，避免一件多行放大。
- 有支付记录的订单数：COUNT(DISTINCT order_id) FROM v_payments，不加 is_canceled_or_unavailable。
- 比较N月和M月：必须用带年份的月区间 OR（filters.month_windows 或 time_range 年份），禁止 EXTRACT(MONTH) IN (...) 跨年把其他年份带进来。
- 评价统计（运营侧）：直接查 v_order_reviews（已含 order_status、customer_state）；不要为取时间/状态/客户州去 JOIN/LEFT JOIN/IN/EXISTS 关联 v_orders 或 v_order_items。
- 「比较取消订单和正常订单的评价分」：按 order_status 分组 AVG(review_score) 返回多行；不要只统计取消订单评价条数。
- 按类目分组：空/NULL category 必须保留为一组，禁止 category IS NOT NULL；从明细 INNER JOIN 评价，按 (order_id, category) 去重后再 AVG。
- 「支付金额和明细含运费金额的对照」：返回单行两列合计（payment_value 与 item_with_freight），不要按 payment_type 拆开。
- 各支付方式对应订单的平均评价：一单多种支付时，该订单评价计入每一种 payment_type；禁止 DISTINCT ON (order_id) 只保留金额最大的一种支付。
- 按月/按周/按日/按季度趋势：必须按问题要求的时间粒度 GROUP BY（month/week/day/quarter），并使用 time_range 给出的完整窗口，不要聚成单行总数，也不要错用其它粒度。
- 问「最高/最多」且未给前N/top N 时，ORDER BY 指标 DESC 且 LIMIT 1，只返回最高的那一组。
- 商家角色必须在 WHERE 中限制 seller_id = '<给定值>'。
- 商家角色的结果必须带上 seller_id 列，聚合查询也要选出 seller_id 并按 seller_id 分组，便于核对范围。不要用常量冒充 seller_id。
- 商家侧评价可以关联订单/明细以限定 seller_id；运营侧全平台评价不要这样关联。
- 金额单位 BRL；时间字段默认 order_purchase_timestamp。
"""

SQL_SYSTEM = """你是 PostgreSQL 问数 SQL 生成器。只输出 JSON：{"sql": "...", "notes": []}。
只读 SELECT，只引用问数视图。不要编造不存在的字段。
GROUP BY 只能包含时间粒度列以及 dimensions 列出的维度；禁止自行追加 payment_type/category/seller_id 等未列出的拆分。
若 filters 含 month_windows（形如 [["2018-02-01","2018-03-01"],...]），WHERE 必须用这些半开区间的 OR，并按月分组；禁止只用 EXTRACT(MONTH)。
若 metrics 同时含支付金额与含运费成交额且 dimensions 为空，输出单行两列合计对照，不要按支付方式拆行。
"""


def build_sql_user_prompt(intent: Intent, catalog: MetricCatalog) -> str:
    metric_blocks = []
    for mid in intent.metrics:
        if mid in catalog.metrics:
            metric_blocks.append(catalog.metrics[mid].to_prompt_block())
    scope = intent.scope
    tr = intent.time_range
    return (
        f"{VIEW_DOCS}\n"
        f"口径:\n" + "\n".join(metric_blocks) + "\n\n"
        f"route={intent.route.value}\n"
        f"metrics={intent.metrics}\n"
        f"dimensions={intent.dimensions}\n"
        f"filters={intent.filters}\n"
        f"order_by={intent.order_by} limit={intent.limit}\n"
        f"time_range={tr.model_dump() if tr else None}\n"
        f"assumptions={intent.assumptions}\n"
        f"role={scope.role if scope else None} seller_id={scope.seller_id if scope else None}\n"
        "重要：若 dimensions 非空，SELECT/GROUP BY 维度须与 dimensions 一致（可含时间桶）；不要增加 dimensions 之外的拆分。\n"
        "请生成 SQL。"
    )


def generate_sql(intent: Intent, catalog: MetricCatalog, llm: LLMClient) -> tuple[str, list[str]]:
    data = llm.chat_json(
        system=SQL_SYSTEM,
        user=build_sql_user_prompt(intent, catalog),
        temperature=0,
    )
    sql = str(data.get("sql") or "").strip()
    notes = list(data.get("notes") or [])
    return sql, notes


def repair_sql(
    intent: Intent,
    catalog: MetricCatalog,
    llm: LLMClient,
    *,
    previous_sql: str,
    error: str,
) -> tuple[str, list[str]]:
    user = (
        build_sql_user_prompt(intent, catalog)
        + f"\n上一版 SQL:\n{previous_sql}\n错误:\n{error}\n请修正并只输出 JSON。"
    )
    data = llm.chat_json(system=SQL_SYSTEM, user=user, temperature=0)
    return str(data.get("sql") or "").strip(), list(data.get("notes") or [])
