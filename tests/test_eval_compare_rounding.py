"""Comparator: rounding, month labels, highest-only, limit truncation."""

from ecommerce_ops_agent.query.result_compare import compare_result_rows


def test_round_to_2_decimals_matches():
    std = [{"unit_price": 124.74}]
    ag = [{"unit_price": 124.7399}]
    cmp = compare_result_rows(std, ag)
    assert cmp["match"] is True


def test_month_label_2018_02_vs_date():
    std = [{"month": "2018-02-01", "units_sold": 7597}]
    ag = [{"month": "2018-02", "units_sold": 7597}]
    cmp = compare_result_rows(std, ag)
    assert cmp["match"] is True


def test_single_highest_vs_top5_standard():
    std = [
        {"category": "a", "units_sold": 100},
        {"category": "b", "units_sold": 90},
    ]
    ag = [{"category": "a", "units_sold": 100}]
    cmp = compare_result_rows(std, ag, ordered=True, single_highest=True)
    assert cmp["match"] is True


def test_limit_200_truncation_not_model_error():
    # Completely different dimension keys under LIMIT must NOT count as a match.
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"t{i}", "gmv": float(i + 1)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "limit_truncation"
    assert cmp.get("truncation_overlap", 0) == 0


def test_limit_200_truncation_overlap_keys_match():
    # Partial overlap under dual LIMIT truncation must NOT count as a match.
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(50)] + [
        {"seller_id": f"x{i}", "gmv": float(i)} for i in range(150)
    ]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "limit_truncation"
    assert cmp.get("truncation_overlap", 0) == 50


def test_extra_zero_month_not_error():
    std = [{"month": "2016-09", "canceled_orders": 1}, {"month": "2017-01", "canceled_orders": 2}]
    ag = [
        {"month": "2016-09", "canceled_orders": 1},
        {"month": "2016-12", "canceled_orders": 0},
        {"month": "2017-01", "canceled_orders": 2},
    ]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is True


def test_missing_zero_month_not_error():
    std = [
        {"month": "2016-09", "canceled_orders": 1},
        {"month": "2016-11", "canceled_orders": 0},
        {"month": "2017-01", "canceled_orders": 2},
    ]
    ag = [
        {"month": "2016-09", "canceled_orders": 1},
        {"month": "2017-01", "canceled_orders": 2},
    ]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is True




def test_limit_200_truncation_full_window_still_not_match():
    """Identical truncated 200-row windows still need no-LIMIT full compare to match."""
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "limit_truncation"
    assert cmp.get("truncation_overlap", 0) == 200

def test_limit_200_truncated_window_not_match_by_default():
    # Default compare: dual 200-row windows are truncated, must not match.
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "limit_truncation"


def test_full_result_exactly_200_identical_can_match():
    # After no-LIMIT full compare, exactly 200 identical rows may match.
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False, full_result=True)
    assert cmp["match"] is True


def test_full_result_exactly_200_content_mismatch():
    # Full compare with exactly 200 rows but different values must not match.
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i + 1)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False, full_result=True)
    assert cmp["match"] is False


def test_ba_ba_not_compatible_with_pr_ba():
    """Repeated same-state labels must not match a different seller/customer pair."""
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"seller_state": "BA", "customer_state": "BA", "order_count": 8}
    agent = {"seller_state": "PR", "customer_state": "BA", "order_count": 8}
    assert _row_compatible(std, agent, tol=1e-6) is False


def test_swapped_state_columns_not_compatible():
    """seller=BA/customer=PR must not match seller=PR/customer=BA when names align."""
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"seller_state": "BA", "customer_state": "PR", "order_count": 8}
    agent = {"seller_state": "PR", "customer_state": "BA", "order_count": 8}
    assert _row_compatible(std, agent, tol=1e-6) is False


def test_same_multiset_different_order_matches():
    """Unordered compare: identical rows in different order must match (dev-q-068 shape)."""
    std = [
        {"seller_state": "BA", "customer_state": "BA", "order_count": 8},
        {"seller_state": "PR", "customer_state": "BA", "order_count": 8},
        {"seller_state": "SP", "customer_state": "RJ", "order_count": 12},
    ]
    agent = [
        {"seller_state": "SP", "customer_state": "RJ", "order_count": 12},
        {"seller_state": "BA", "customer_state": "BA", "order_count": 8},
        {"seller_state": "PR", "customer_state": "BA", "order_count": 8},
    ]
    cmp = compare_result_rows(std, agent, ordered=False, full_result=True)
    assert cmp["match"] is True


def test_same_shape_different_content_not_match():
    """Same columns and row count but different pairs must not match."""
    std = [
        {"seller_state": "BA", "customer_state": "BA", "order_count": 8},
        {"seller_state": "PR", "customer_state": "BA", "order_count": 8},
    ]
    agent = [
        {"seller_state": "BA", "customer_state": "BA", "order_count": 8},
        {"seller_state": "SP", "customer_state": "BA", "order_count": 8},
    ]
    cmp = compare_result_rows(std, agent, ordered=False, full_result=True)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "label_or_value"


def test_alias_dimension_name_still_matches():
    """Different column aliases with the same label values must still match."""
    std = [{"category": "beleza_saude", "units_sold": 100}]
    agent = [{"product_category_name": "beleza_saude", "units_sold": 100}]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is True


def test_different_names_swapped_two_dimensions_not_compatible():
    """No shared label names: BA/PR vs PR/BA under different names must not be compatible."""
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"seller_state": "BA", "customer_state": "PR", "order_count": 8}
    agent = {"s_state": "PR", "c_state": "BA", "order_count": 8}
    assert _row_compatible(std, agent, tol=1e-6) is False


def test_different_names_same_order_two_dimensions_compatible():
    """No shared label names: same values in the same column order stay compatible."""
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"seller_state": "BA", "customer_state": "PR", "order_count": 8}
    agent = {"s_state": "BA", "c_state": "PR", "order_count": 8}
    assert _row_compatible(std, agent, tol=1e-6) is True


def test_different_names_swapped_rows_do_not_match():
    """Whole result with two dimensions swapped under different names must not match."""
    std = [
        {"seller_state": "BA", "customer_state": "PR", "order_count": 8},
        {"seller_state": "SP", "customer_state": "RJ", "order_count": 12},
    ]
    agent = [
        {"s_state": "PR", "c_state": "BA", "orders": 8},
        {"s_state": "RJ", "c_state": "SP", "orders": 12},
    ]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "label_or_value"


def test_single_dimension_alias_same_content_compatible():
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"category": "beleza_saude", "units_sold": 100}
    agent = {"product_category_name": "beleza_saude", "units_sold": 100}
    assert _row_compatible(std, agent, tol=1e-6) is True


def test_single_dimension_alias_different_content_not_compatible():
    from ecommerce_ops_agent.query.result_compare import _row_compatible

    std = {"category": "beleza_saude", "units_sold": 100}
    agent = {"product_category_name": "cama_mesa_banho", "units_sold": 100}
    assert _row_compatible(std, agent, tol=1e-6) is False
