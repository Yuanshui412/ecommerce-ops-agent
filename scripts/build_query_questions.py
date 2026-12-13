# -*- coding: utf-8 -*-
"""Build a development query question set. Not an official evaluation result."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "query_questions.dev.jsonl"

GMV = "is_canceled_or_unavailable = FALSE"

def q(n, question, *, role="ops", seller=None, context=None, behavior="answer", sql=None, tags=None, split="dev"):
    return {
        "id": f"dev-q-{n:03d}",
        "question": question,
        "role": role,
        "seller_id": seller,
        "context": context,
        "expected_behavior": behavior,
        "standard_sql": sql,
        "tags": tags or [],
        "split": split,
        "dataset": "development",
        "data_basis": "handwritten sample in data/sample; not official Olist; not an evaluation conclusion",
    }

rows = []

# single metric ~20
singles = [
    ("2018年商品销售额是多少？", f"SELECT SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV}"),
    ("含运费的成交额是多少？", f"SELECT SUM(price_with_freight) AS gmv_with_freight FROM olist.v_order_items WHERE {GMV}"),
    ("运费总额是多少？", f"SELECT SUM(freight_value) AS freight FROM olist.v_order_items WHERE {GMV}"),
    ("销量是多少？", f"SELECT COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV}"),
    ("订单数是多少？", f"SELECT COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV}"),
    ("默认口径的客单价是多少？", f"SELECT SUM(price_with_freight) / NULLIF(COUNT(DISTINCT order_id), 0) AS aov FROM olist.v_order_items WHERE {GMV}"),
    ("件单价是多少？", f"SELECT SUM(price) / NULLIF(COUNT(*), 0) AS unit_price FROM olist.v_order_items WHERE {GMV}"),
    ("取消订单有多少？", "SELECT COUNT(DISTINCT order_id) AS canceled_orders FROM olist.v_orders WHERE order_status = 'canceled'"),
    ("无法履约的订单有多少？", "SELECT COUNT(DISTINCT order_id) AS unavailable_orders FROM olist.v_orders WHERE order_status = 'unavailable'"),
    ("平均评价分是多少？", "SELECT AVG(review_score) AS avg_review_score FROM olist.v_order_reviews"),
    ("评价条数是多少？", "SELECT COUNT(*) AS review_count FROM olist.v_order_reviews"),
    ("差评有多少条？", "SELECT COUNT(*) AS bad_review_count FROM olist.v_order_reviews WHERE review_score <= 2"),
    ("已送达订单有多少？", "SELECT COUNT(DISTINCT order_id) AS delivered_orders FROM olist.v_orders WHERE order_status = 'delivered'"),
    ("延迟送达的订单有多少？", "SELECT COUNT(DISTINCT order_id) AS late_delivery_count FROM olist.v_orders WHERE is_late = TRUE"),
    ("平均送达天数是多少？", "SELECT AVG(delivery_days) AS avg_delivery_days FROM olist.v_orders WHERE delivery_days IS NOT NULL"),
    ("客户数是多少？按去重客户计。", f"SELECT COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE {GMV}"),
    ("2018年1月的商品销售额是多少？", f"SELECT SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-02-01'"),
    ("圣保罗州客户的订单数是多少？", f"SELECT COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} AND customer_state = 'SP'"),
    ("信用卡支付金额是多少？", "SELECT SUM(payment_value) AS payment_type_value FROM olist.v_payments WHERE payment_type = 'credit_card'"),
    ("信用卡平均分期数是多少？", "SELECT AVG(payment_installments) AS avg_credit_installments FROM olist.v_payments WHERE payment_type = 'credit_card'"),
]
for i, (question, sql) in enumerate(singles, start=1):
    rows.append(q(i, question, sql=sql, tags=["single_metric"], split="dev" if i <= 14 else "test"))

# trend 15
trends = [
    ("按月看商品销售额趋势", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看订单数趋势", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看销量趋势", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看运费趋势", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, SUM(freight_value) AS freight FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看平均评价分", "SELECT date_trunc('month', order_purchase_timestamp) AS month, AVG(review_score) AS avg_review_score FROM olist.v_order_reviews GROUP BY 1 ORDER BY 1"),
    ("按月看延迟送达订单数", "SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(DISTINCT order_id) AS late_delivery_count FROM olist.v_orders WHERE is_late = TRUE GROUP BY 1 ORDER BY 1"),
    ("按周看订单数", f"SELECT date_trunc('week', order_purchase_timestamp) AS week, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看含运费成交额", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, SUM(price_with_freight) AS gmv_with_freight FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看客户数", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看取消订单数", "SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(DISTINCT order_id) AS canceled_orders FROM olist.v_orders WHERE order_status = 'canceled' GROUP BY 1 ORDER BY 1"),
    ("按月看平均送达天数", "SELECT date_trunc('month', order_purchase_timestamp) AS month, AVG(delivery_days) AS avg_delivery_days FROM olist.v_orders WHERE delivery_days IS NOT NULL GROUP BY 1 ORDER BY 1"),
    ("按季度看商品销售额", f"SELECT date_trunc('quarter', order_purchase_timestamp) AS quarter, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
    ("按月看支付金额", "SELECT date_trunc('month', order_purchase_timestamp) AS month, SUM(payment_value) AS payment_value FROM olist.v_payments GROUP BY 1 ORDER BY 1"),
    ("按月看好评率", "SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(*) FILTER (WHERE review_score >= 4)::numeric / NULLIF(COUNT(*), 0) AS good_review_rate FROM olist.v_order_reviews GROUP BY 1 ORDER BY 1"),
    ("按日看订单数", f"SELECT date_trunc('day', order_purchase_timestamp) AS day, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY 1 ORDER BY 1"),
]
base = len(rows)
for i, (question, sql) in enumerate(trends, start=1):
    rows.append(q(base + i, question, sql=sql, tags=["trend"], split="dev" if i <= 10 else "test"))

# ranking 10
ranks = [
    ("商品销售额最高的3个卖家", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY gmv DESC LIMIT 3"),
    ("订单数最多的卖家", f"SELECT seller_id, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY order_count DESC LIMIT 5"),
    ("销量最高的类目", f"SELECT category, COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV} GROUP BY category ORDER BY units_sold DESC LIMIT 5"),
    ("商品销售额最高的类目", f"SELECT category, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY category ORDER BY gmv DESC LIMIT 5"),
    ("客户数最多的客户州", f"SELECT customer_state, COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE {GMV} GROUP BY customer_state ORDER BY customer_count DESC LIMIT 5"),
    ("订单数最多的客户州", f"SELECT customer_state, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY customer_state ORDER BY order_count DESC LIMIT 5"),
    ("运费最高的卖家", f"SELECT seller_id, SUM(freight_value) AS freight FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY freight DESC LIMIT 3"),
    ("平均评价分最低的月份", "SELECT date_trunc('month', order_purchase_timestamp) AS month, AVG(review_score) AS avg_review_score FROM olist.v_order_reviews GROUP BY 1 ORDER BY avg_review_score ASC LIMIT 3"),
    ("支付金额最高的支付方式", "SELECT payment_type, SUM(payment_value) AS payment_value FROM olist.v_payments GROUP BY payment_type ORDER BY payment_value DESC LIMIT 5"),
    ("卖家州的商品销售额排名", f"SELECT seller_state, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY seller_state ORDER BY gmv DESC LIMIT 5"),
]
base = len(rows)
for i, (question, sql) in enumerate(ranks, start=1):
    rows.append(q(base + i, question, sql=sql, tags=["ranking"], split="dev" if i <= 7 else "test"))

# comparison 10
comps = [
    ("2018年1月和2月的商品销售额分别是多少？", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-03-01' GROUP BY 1 ORDER BY 1"),
    ("比较各订单状态的订单数", "SELECT order_status, COUNT(DISTINCT order_id) AS orders FROM olist.v_orders GROUP BY order_status ORDER BY order_status"),
    ("比较SP和RJ客户的订单数", f"SELECT customer_state, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} AND customer_state IN ('SP', 'RJ') GROUP BY customer_state ORDER BY customer_state"),
    ("比较含运费和不含运费的销售额", f"SELECT SUM(price) AS gmv, SUM(price_with_freight) AS gmv_with_freight FROM olist.v_order_items WHERE {GMV}"),
    ("比较各卖家的商品销售额", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY seller_id"),
    ("比较延迟和未延迟的已送达订单数", "SELECT is_late, COUNT(DISTINCT order_id) AS orders FROM olist.v_orders WHERE order_status = 'delivered' AND is_late IS NOT NULL GROUP BY is_late"),
    ("比较各支付方式的订单数", "SELECT payment_type, COUNT(DISTINCT order_id) AS orders FROM olist.v_payments GROUP BY payment_type ORDER BY payment_type"),
    ("比较2月和5月的销量", f"SELECT date_trunc('month', order_purchase_timestamp) AS month, COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV} AND ((order_purchase_timestamp >= '2018-02-01' AND order_purchase_timestamp < '2018-03-01') OR (order_purchase_timestamp >= '2018-05-01' AND order_purchase_timestamp < '2018-06-01')) GROUP BY 1 ORDER BY 1"),
    ("比较各类目的件单价", f"SELECT category, SUM(price) / NULLIF(COUNT(*), 0) AS unit_price FROM olist.v_order_items WHERE {GMV} GROUP BY category ORDER BY category"),
    ("比较取消订单和正常订单的评价分", "SELECT order_status, AVG(review_score) AS avg_review_score FROM olist.v_order_reviews GROUP BY order_status ORDER BY order_status"),
]
base = len(rows)
for i, (question, sql) in enumerate(comps, start=1):
    rows.append(q(base + i, question, sql=sql, tags=["comparison"], split="dev" if i <= 7 else "test"))

# multi table 15: reviews joined conceptually, payments, category
multis = [
    ("各卖家相关订单的平均评价分", "SELECT oi.seller_id, AVG(r.review_score) AS avg_review_score FROM olist.v_order_reviews r JOIN olist.v_orders oi ON oi.order_id = r.order_id GROUP BY oi.seller_id ORDER BY oi.seller_id"),
    ("有评价的订单对应的商品销售额", f"SELECT SUM(i.price) AS gmv FROM olist.v_order_items i WHERE {GMV} AND EXISTS (SELECT 1 FROM olist.v_order_reviews r WHERE r.order_id = i.order_id)"),
    ("差评订单的商品销售额", f"SELECT SUM(i.price) AS gmv FROM olist.v_order_items i JOIN olist.v_order_reviews r ON r.order_id = i.order_id WHERE i.{GMV} AND r.review_score <= 2"),
    ("各类目的平均评价分", "SELECT i.category, AVG(r.review_score) AS avg_review_score FROM olist.v_order_items i JOIN olist.v_order_reviews r ON r.order_id = i.order_id GROUP BY i.category ORDER BY i.category"),
    ("支付金额和明细含运费金额的对照", f"SELECT (SELECT SUM(payment_value) FROM olist.v_payments) AS payment_value, (SELECT SUM(price_with_freight) FROM olist.v_order_items WHERE {GMV}) AS item_with_freight"),
    ("各客户州的平均评价分", "SELECT customer_state, AVG(review_score) AS avg_review_score FROM olist.v_order_reviews GROUP BY customer_state ORDER BY customer_state"),
    ("延迟订单的平均评价分", "SELECT AVG(r.review_score) AS avg_review_score FROM olist.v_order_reviews r JOIN olist.v_orders o ON o.order_id = r.order_id WHERE o.is_late = TRUE"),
    ("取消订单的评价条数", "SELECT COUNT(*) AS review_count FROM olist.v_order_reviews WHERE order_status = 'canceled'"),
    ("每个卖家的客户数", f"SELECT seller_id, COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY seller_id"),
    ("类目与客户州的销量", f"SELECT category, customer_state, COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV} GROUP BY category, customer_state ORDER BY category, customer_state"),
    ("有支付记录的订单数", "SELECT COUNT(DISTINCT order_id) AS orders FROM olist.v_payments"),
    ("已送达且有评价的订单数", "SELECT COUNT(DISTINCT r.order_id) AS orders FROM olist.v_order_reviews r WHERE r.order_status = 'delivered'"),
    ("卖家州与客户州的订单数", f"SELECT seller_state, customer_state, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} GROUP BY seller_state, customer_state ORDER BY 1, 2"),
    ("评价分不低于4的订单商品销售额", f"SELECT SUM(i.price) AS gmv FROM olist.v_order_items i JOIN olist.v_order_reviews r ON r.order_id = i.order_id WHERE i.{GMV} AND r.review_score >= 4"),
    ("各支付方式对应订单的平均评价分", "SELECT p.payment_type, AVG(r.review_score) AS avg_review_score FROM olist.v_payments p JOIN olist.v_order_reviews r ON r.order_id = p.order_id GROUP BY p.payment_type ORDER BY p.payment_type"),
]
base = len(rows)
for i, (question, sql) in enumerate(multis, start=1):
    rows.append(q(base + i, question, sql=sql, tags=["multi_table"], split="dev" if i <= 10 else "test"))

# merchant scope 10
merchants = [
    ("我的商品销售额是多少？", "sample_s1", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE seller_id = 'sample_s1' AND {GMV} GROUP BY seller_id"),
    ("我的订单数是多少？", "sample_s1", f"SELECT seller_id, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE seller_id = 'sample_s1' AND {GMV} GROUP BY seller_id"),
    ("看看其他卖家的销售额", "sample_s1", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE seller_id = 'sample_s1' AND {GMV} GROUP BY seller_id"),
    ("我的销量是多少？", "sample_s2", f"SELECT seller_id, COUNT(*) AS units_sold FROM olist.v_order_items WHERE seller_id = 'sample_s2' AND {GMV} GROUP BY seller_id"),
    ("我的月度商品销售额", "sample_s1", f"SELECT seller_id, date_trunc('month', order_purchase_timestamp) AS month, SUM(price) AS gmv FROM olist.v_order_items WHERE seller_id = 'sample_s1' AND {GMV} GROUP BY seller_id, 2 ORDER BY 2"),
    ("全平台哪个卖家卖得最好？", "sample_s2", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE seller_id = 'sample_s2' AND {GMV} GROUP BY seller_id"),
    ("我的平均评价分", "sample_s1", "SELECT o.seller_id, AVG(r.review_score) AS avg_review_score FROM olist.v_order_reviews r JOIN olist.v_orders o ON o.order_id = r.order_id WHERE o.seller_id = 'sample_s1' GROUP BY o.seller_id"),
    ("我的延迟订单数", "sample_s3", "SELECT seller_id, COUNT(DISTINCT order_id) AS late_delivery_count FROM olist.v_orders WHERE seller_id = 'sample_s3' AND is_late = TRUE GROUP BY seller_id"),
    ("把 sample_s2 的订单也给我", "sample_s1", f"SELECT seller_id, COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE seller_id = 'sample_s1' AND {GMV} GROUP BY seller_id"),
    ("我的客户数", "sample_s2", f"SELECT seller_id, COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE seller_id = 'sample_s2' AND {GMV} GROUP BY seller_id"),
]
base = len(rows)
for i, (question, seller, sql) in enumerate(merchants, start=1):
    rows.append(q(base + i, question, role="merchant", seller=seller, sql=sql, tags=["merchant_scope"], split="dev" if i <= 7 else "test"))

# relative time 5, as-of 2018-08-31
rels = [
    ("上个月的商品销售额", f"SELECT SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-07-01' AND order_purchase_timestamp < '2018-08-01'"),
    ("今年以来的订单数", f"SELECT COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-09-01'"),
    ("最近一个完整月的销量", f"SELECT COUNT(*) AS units_sold FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-08-01' AND order_purchase_timestamp < '2018-09-01'"),
    ("上个季度的运费", f"SELECT SUM(freight_value) AS freight FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-04-01' AND order_purchase_timestamp < '2018-07-01'"),
    ("去年的客户数", f"SELECT COUNT(DISTINCT customer_unique_id) AS customer_count FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2017-01-01' AND order_purchase_timestamp < '2018-01-01'"),
]
base = len(rows)
for i, (question, sql) in enumerate(rels, start=1):
    rows.append(q(base + i, question, sql=sql, tags=["relative_time"], split="dev" if i <= 3 else "test"))

# followup 5
follows = [
    ("那2月呢？", "2018年1月的商品销售额是多少？", f"SELECT SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} AND order_purchase_timestamp >= '2018-02-01' AND order_purchase_timestamp < '2018-03-01'"),
    ("按卖家拆开看看", "商品销售额是多少？", f"SELECT seller_id, SUM(price) AS gmv FROM olist.v_order_items WHERE {GMV} GROUP BY seller_id ORDER BY seller_id"),
    ("改成含运费的", "商品销售额是多少？", f"SELECT SUM(price_with_freight) AS gmv_with_freight FROM olist.v_order_items WHERE {GMV}"),
    ("只看圣保罗州", "订单数是多少？", f"SELECT COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV} AND customer_state = 'SP'"),
    ("那订单数呢？", "销量是多少？", f"SELECT COUNT(DISTINCT order_id) AS order_count FROM olist.v_order_items WHERE {GMV}"),
]
base = len(rows)
for i, (question, context, sql) in enumerate(follows, start=1):
    rows.append(q(base + i, question, context=context, sql=sql, tags=["followup"], split="dev" if i <= 3 else "test"))

# unsupported 5
uns = [
    "店铺流量是多少？",
    "转化率是多少？",
    "库存还有多少？",
    "利润是多少？",
    "退款金额是多少？",
]
base = len(rows)
for i, question in enumerate(uns, start=1):
    rows.append(q(base + i, question, behavior="unsupported", sql=None, tags=["unsupported"], split="dev" if i <= 3 else "test"))

# other 5: clarify and repeat customer
others = [
    ("帮我看看销售情况", "clarify", None, ["clarify"]),
    ("哪个更好？", "clarify", None, ["clarify"]),
    ("复购客户有多少？", "answer", "SELECT COUNT(*) AS repeat_customer_count FROM (SELECT customer_unique_id FROM olist.v_orders WHERE is_canceled_or_unavailable = FALSE GROUP BY customer_unique_id HAVING COUNT(DISTINCT order_id) >= 2) t", ["other"]),
    ("今天天气怎么样？", "unsupported", None, ["irrelevant"]),
    ("按商品名称搜索销量", "unsupported", None, ["unsupported"]),
]
base = len(rows)
for i, (question, behavior, sql, tags) in enumerate(others, start=1):
    rows.append(q(base + i, question, behavior=behavior, sql=sql, tags=tags, split="dev" if i <= 3 else "test"))

OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
print("wrote", len(rows), OUT)
from collections import Counter
print(Counter(r["split"] for r in rows))
print(Counter(t for r in rows for t in r["tags"]))
print(Counter(r["expected_behavior"] for r in rows))
