from ecommerce_ops_agent.query.result_compare import compare_result_rows


def test_ignore_column_names_and_extra_numeric_cols():
    std = [{"seller_id": "sample_s1", "gmv": 300}]
    agent = [{"seller": "sample_s1", "gmv": 300.0, "extra_cnt": 2}]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is True
    assert cmp["comparator_artifact"] is True  # old flat-number comparator sees extra 2


def test_unordered_dimension_rows():
    std = [
        {"category": "a", "gmv": 30},
        {"category": "b", "gmv": 300},
    ]
    agent = [
        {"cat": "b", "amount": 300},
        {"cat": "a", "amount": 30},
    ]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is True


def test_ranking_keeps_order():
    std = [
        {"state": "SP", "gmv": 300},
        {"state": "RJ", "gmv": 50},
    ]
    wrong_order = [
        {"state": "RJ", "gmv": 50},
        {"state": "SP", "gmv": 300},
    ]
    cmp = compare_result_rows(std, wrong_order, ordered=True)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] in {"order", "label_or_value"}


def test_real_value_mismatch():
    std = [{"gmv": 380}]
    agent = [{"gmv": 42}]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "label_or_value"

def test_date_and_datetime_labels_match():
    std = [{"month": "2018-01-01T00:00:00", "gmv": 100}]
    agent = [{"month": "2018-01-01", "gmv": 100}]
    cmp = compare_result_rows(std, agent, ordered=False)
    assert cmp["match"] is True

