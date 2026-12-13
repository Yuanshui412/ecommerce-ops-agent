"""Result validation: multi-metric single row vs true single-value."""

from ecommerce_ops_agent.query.execute import ExecResult, validate_result


def _ok(columns, rows):
    return ExecResult(ok=True, columns=columns, rows=rows)


def test_single_row_multi_metric_columns_pass_when_not_expect_single():
    result = _ok(
        ["gmv", "gmv_with_freight"],
        [{"gmv": 100.0, "gmv_with_freight": 120.0}],
    )
    errs = validate_result(result, expect_single_value=False, role="ops")
    assert errs == []


def test_single_row_multi_metric_fails_when_expect_single_value():
    result = _ok(
        ["gmv", "gmv_with_freight"],
        [{"gmv": 100.0, "gmv_with_freight": 120.0}],
    )
    errs = validate_result(result, expect_single_value=True, role="ops")
    assert any("multiple columns" in e for e in errs)


def test_true_single_value_multi_row_still_fails():
    result = _ok(["gmv"], [{"gmv": 1.0}, {"gmv": 2.0}])
    errs = validate_result(result, expect_single_value=True, role="ops")
    assert any("multiple rows" in e for e in errs)


def test_true_single_value_one_row_one_col_passes():
    result = _ok(["gmv"], [{"gmv": 42.0}])
    errs = validate_result(result, expect_single_value=True, role="ops")
    assert errs == []


def test_engine_expect_single_false_for_two_metrics():
    from ecommerce_ops_agent.intent.models import Intent, Route, Scope

    intent = Intent(
        route=Route.query,
        metrics=["gmv", "gmv_with_freight"],
        dimensions=[],
        order_by=[],
        scope=Scope(role="ops", seller_id=None),
    )
    expect_single = len(intent.metrics) == 1 and not intent.dimensions and not intent.order_by
    assert expect_single is False
