from ecommerce_ops_agent.query.sql_validate import validate_sql


def test_select_ok_with_limit_injection():
    sql = "SELECT SUM(price) AS gmv FROM olist.v_order_items WHERE is_canceled_or_unavailable = FALSE"
    r = validate_sql(sql, role="ops")
    assert r.ok, r.errors
    assert r.normalized_sql and "LIMIT" in r.normalized_sql.upper()


def test_reject_insert():
    r = validate_sql("INSERT INTO olist.v_orders(order_id) VALUES ('x')", role="ops")
    assert not r.ok


def test_reject_raw_table():
    r = validate_sql("SELECT * FROM olist.orders", role="ops")
    assert not r.ok
    assert any("whitelist" in e for e in r.errors)


def test_merchant_requires_seller_filter():
    sql = "SELECT SUM(price) FROM olist.v_order_items"
    r = validate_sql(sql, role="merchant", seller_id="abc")
    assert not r.ok
    sql2 = "SELECT SUM(price) FROM olist.v_order_items WHERE seller_id = 'abc'"
    r2 = validate_sql(sql2, role="merchant", seller_id="abc")
    assert r2.ok, r2.errors


def test_reject_multi_statement():
    r = validate_sql("SELECT 1; SELECT 2", role="ops")
    assert not r.ok
