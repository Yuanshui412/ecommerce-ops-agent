from ecommerce_ops_agent.intent.time_resolve import resolve_relative_time, time_assumption_texts


def test_last_month_from_as_of():
    tr = resolve_relative_time("上个月销售额", as_of="2018-08-31")
    assert tr.start == "2018-07-01"
    assert tr.end == "2018-07-31"
    assert tr.as_of_date == "2018-08-31"
    texts = time_assumption_texts(tr)
    assert any("2018-08-31" in t for t in texts)


def test_default_complete_month():
    tr = resolve_relative_time(None, as_of="2018-08-31", use_default_if_missing=True)
    assert tr.is_default is True
    assert tr.start == "2018-07-01"
    assert tr.end == "2018-07-31"


def test_absolute_month():
    tr = resolve_relative_time("2018年6月", as_of="2018-08-31")
    assert tr.start == "2018-06-01"
    assert tr.end == "2018-06-30"


def test_last_30_days():
    tr = resolve_relative_time("最近30天", as_of="2018-08-31")
    assert tr.end == "2018-08-31"
    assert tr.start == "2018-08-02"
