from ecommerce_ops_agent.agent_loop.result_shape import infer_result_shape


def test_scalar():
    assert infer_result_shape(["gmv"], [{"gmv": 1.2}]) == "scalar"


def test_time_trend():
    assert (
        infer_result_shape(
            ["month", "gmv"],
            [{"month": "2018-01", "gmv": 1}, {"month": "2018-02", "gmv": 2}],
        )
        == "time_trend"
    )


def test_ranking():
    assert (
        infer_result_shape(
            ["category", "gmv"],
            [{"category": "a", "gmv": 3}, {"category": "b", "gmv": 1}],
        )
        == "ranking_or_category"
    )


def test_period_compare():
    assert (
        infer_result_shape(
            ["period", "gmv"],
            [{"period": "本期", "gmv": 1}, {"period": "上期", "gmv": 2}],
            compare_with="previous_month",
        )
        == "period_compare"
    )
