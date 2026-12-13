-- Query views in schema olist. Encapsulate multi-seller, review dedupe, late delivery, etc.

CREATE OR REPLACE VIEW olist.v_order_items AS
SELECT
  oi.order_id,
  oi.order_item_id,
  oi.product_id,
  oi.seller_id,
  oi.shipping_limit_date,
  oi.price,
  oi.freight_value,
  (oi.price + oi.freight_value) AS price_with_freight,
  o.customer_id,
  o.order_status,
  o.order_purchase_timestamp,
  o.order_approved_at,
  o.order_delivered_carrier_date,
  o.order_delivered_customer_date,
  o.order_estimated_delivery_date,
  (o.order_status IN ('canceled', 'unavailable')) AS is_canceled_or_unavailable,
  CASE
    WHEN o.order_delivered_customer_date IS NULL THEN NULL
    WHEN o.order_estimated_delivery_date IS NULL THEN NULL
    WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN TRUE
    ELSE FALSE
  END AS is_late,
  CASE
    WHEN o.order_delivered_customer_date IS NULL OR o.order_purchase_timestamp IS NULL THEN NULL
    ELSE EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0
  END AS delivery_days,
  p.product_category_name,
  COALESCE(t.product_category_name_english, p.product_category_name) AS category,
  s.seller_city,
  s.seller_state,
  c.customer_unique_id,
  c.customer_city,
  c.customer_state
FROM olist.order_items oi
JOIN olist.orders o ON o.order_id = oi.order_id
LEFT JOIN olist.products p ON p.product_id = oi.product_id
LEFT JOIN olist.product_category_name_translation t
  ON t.product_category_name = p.product_category_name
LEFT JOIN olist.sellers s ON s.seller_id = oi.seller_id
LEFT JOIN olist.customers c ON c.customer_id = o.customer_id;

CREATE OR REPLACE VIEW olist.v_orders AS
SELECT
  oi.order_id,
  oi.seller_id,
  MIN(o.customer_id) AS customer_id,
  MIN(c.customer_unique_id) AS customer_unique_id,
  MIN(o.order_status) AS order_status,
  MIN(o.order_purchase_timestamp) AS order_purchase_timestamp,
  MIN(o.order_approved_at) AS order_approved_at,
  MIN(o.order_delivered_carrier_date) AS order_delivered_carrier_date,
  MIN(o.order_delivered_customer_date) AS order_delivered_customer_date,
  MIN(o.order_estimated_delivery_date) AS order_estimated_delivery_date,
  BOOL_OR(o.order_status IN ('canceled', 'unavailable')) AS is_canceled_or_unavailable,
  CASE
    WHEN MIN(o.order_delivered_customer_date) IS NULL THEN NULL
    WHEN MIN(o.order_estimated_delivery_date) IS NULL THEN NULL
    WHEN MIN(o.order_delivered_customer_date) > MIN(o.order_estimated_delivery_date) THEN TRUE
    ELSE FALSE
  END AS is_late,
  CASE
    WHEN MIN(o.order_delivered_customer_date) IS NULL OR MIN(o.order_purchase_timestamp) IS NULL THEN NULL
    ELSE EXTRACT(EPOCH FROM (MIN(o.order_delivered_customer_date) - MIN(o.order_purchase_timestamp))) / 86400.0
  END AS delivery_days,
  SUM(oi.price) AS seller_gmv,
  SUM(oi.freight_value) AS seller_freight,
  SUM(oi.price + oi.freight_value) AS seller_gmv_with_freight,
  COUNT(*) AS item_count,
  MIN(s.seller_state) AS seller_state,
  MIN(c.customer_state) AS customer_state
FROM olist.order_items oi
JOIN olist.orders o ON o.order_id = oi.order_id
LEFT JOIN olist.sellers s ON s.seller_id = oi.seller_id
LEFT JOIN olist.customers c ON c.customer_id = o.customer_id
GROUP BY oi.order_id, oi.seller_id;

-- One review per order: latest by review_answer_timestamp
CREATE OR REPLACE VIEW olist.v_order_reviews AS
SELECT DISTINCT ON (r.order_id)
  r.review_id,
  r.order_id,
  r.review_score,
  r.review_creation_date,
  r.review_answer_timestamp,
  o.order_status,
  o.order_purchase_timestamp,
  o.customer_id,
  c.customer_unique_id,
  c.customer_state
FROM olist.order_reviews r
LEFT JOIN olist.orders o ON o.order_id = r.order_id
LEFT JOIN olist.customers c ON c.customer_id = o.customer_id
ORDER BY r.order_id, r.review_answer_timestamp DESC NULLS LAST, r.review_id;

CREATE OR REPLACE VIEW olist.v_payments AS
SELECT
  p.order_id,
  p.payment_sequential,
  p.payment_type,
  p.payment_installments,
  p.payment_value,
  o.order_status,
  o.order_purchase_timestamp,
  o.customer_id,
  c.customer_unique_id,
  c.customer_state
FROM olist.order_payments p
LEFT JOIN olist.orders o ON o.order_id = p.order_id
LEFT JOIN olist.customers c ON c.customer_id = o.customer_id;
