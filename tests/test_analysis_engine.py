"""Unit tests for analysis engine pieces (7.1–7.5), no live LLM required."""

from __future__ import annotations

from ecommerce_ops_agent.analysis.allowed import scan_forbidden
from ecommerce_ops_agent.analysis.evidence import (
    EvidenceIndex,
    EvidencePoint,
    FindingDraft,
    deterministic_findings,
    validate_finding,
)
from ecommerce_ops_agent.analysis.planner import plan_fetch_tasks, resolve_analysis_periods
from ecommerce_ops_agent.analysis.suggestions import (
    create_pending_ticket,
    deterministic_suggestions,
    validate_action_payload,
)
from ecommerce_ops_agent.intent.models import Intent, Route, Scope, TimeRange


def _intent(**kwargs) -> Intent:
    base = dict(
        route=Route.analyze,
        metrics=["gmv"],
        time_range=TimeRange(start="2018-08-01", end="2018-08-31", as_of_date="2018-08-31"),
        compare_with="上个月",
        dimensions=[],
        analysis_focus=["类目", "延迟"],
        assumptions=[],
        scope=Scope(role="ops", seller_id=None),
    )
    base.update(kwargs)
    return Intent(**base)


def test_plan_generates_current_and_baseline_tasks():
    tasks, assumptions = plan_fetch_tasks(_intent())
    assert tasks
    assert any(t.period_label == "current" for t in tasks)
    assert any(t.period_label == "baseline" for t in tasks)
    assert any(t.metric_id == "gmv" for t in tasks)
    assert any(t.dimensions == ["category"] for t in tasks)
    assert any("对比期" in a or "完整月" in a or "窗口" in a for a in assumptions)


def test_resolve_periods_shift_month():
    current, baseline, _ = resolve_analysis_periods(_intent())
    assert current.start == "2018-08-01"
    assert current.end == "2018-08-31"
    assert baseline.start == "2018-07-01"
    assert baseline.end == "2018-07-31"


def test_forbidden_scan_blocks_traffic_and_restock():
    assert "流量" in scan_forbidden("主要因为流量下降")
    assert any(x in scan_forbidden("建议立刻补货") for x in ("补货", "库存"))
    assert scan_forbidden("订单量下降导致商品销售额减少") == []


def test_validate_finding_requires_evidence_value():
    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="t01:scalar",
                metric_id="gmv",
                metric_name="商品销售额",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=100.0,
            )
        ]
    )
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="f1",
            statement="商品销售额为 100",
            metric_id="gmv",
            cited_value=100.0,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason

    bad, reason2, _ = validate_finding(
        FindingDraft(
            finding_id="f2",
            statement="商品销售额为 999",
            metric_id="gmv",
            cited_value=999.0,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not bad
    assert reason2 == "value_not_in_evidence"

    forbid, reason3, _ = validate_finding(
        FindingDraft(
            finding_id="f3",
            statement="流量下降导致销售额为 100",
            metric_id="gmv",
            cited_value=100.0,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not forbid
    assert reason3.startswith("forbidden:")


def test_deterministic_findings_from_pair():
    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="order_count",
                metric_name="订单数",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=80.0,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="order_count",
                metric_name="订单数",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=100.0,
            ),
        ]
    )
    findings = deterministic_findings(idx)
    assert len(findings) == 1
    assert findings[0]["metric_id"] == "order_count"
    assert findings[0]["value"] == 80.0
    assert findings[0]["relative_change"] == -0.2


def test_action_payload_schema():
    p = validate_action_payload(
        "action_item", {"body": "跟进延迟订单", "role": "ops"}
    )
    assert p["body"].startswith("跟进")
    try:
        validate_action_payload("price_plan", {"product_id": "p1", "seller_id": "s1", "proposed_price": -1})
        assert False, "expected validation error"
    except Exception:
        pass
    try:
        validate_action_payload("restock", {"qty": 1})
        assert False, "expected reject"
    except Exception:
        pass


def test_deterministic_suggestions_bind_findings_and_pending_shape(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    from ecommerce_ops_agent.config import get_settings

    get_settings.cache_clear()
    findings = [
        {
            "finding_id": "f_gmv",
            "statement": "商品销售额下降",
            "metric_id": "gmv",
            "value": 1,
        }
    ]
    sug = deterministic_suggestions(findings)
    assert any(s["kind"] == "readonly" for s in sug)
    exe = next(s for s in sug if s["kind"] == "executable")
    assert exe["action_type"] == "action_item"
    assert "f_gmv" in exe["basis_finding_ids"]
    ticket = create_pending_ticket(
        action_type="action_item",
        payload=exe["payload"],
        analysis_id="analysis_test",
        basis_summary=exe["text"],
    )
    assert ticket["status"] == "pending_approval"
    assert ticket["persisted"] is False


def test_sql_matches_planned_time_rejects_wrong_month():
    from ecommerce_ops_agent.analysis.evidence import sql_matches_planned_time

    july = ("2018-07-01", "2018-07-31")
    ok_sql = (
        "SELECT SUM(price)/NULLIF(COUNT(*),0) AS unit_price FROM olist.v_order_items "
        "WHERE order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01'"
    )
    bad_sql = (
        "SELECT SUM(price)/NULLIF(COUNT(*),0) AS unit_price FROM olist.v_order_items "
        "WHERE order_purchase_timestamp >= '2018-08-01' "
        "AND order_purchase_timestamp < '2018-09-01'"
    )
    assert sql_matches_planned_time(ok_sql, *july) is True
    assert sql_matches_planned_time(bad_sql, *july) is False
    assert sql_matches_planned_time(None, *july) is False
    between_sql = (
        "SELECT 1 FROM olist.v_orders WHERE order_purchase_timestamp "
        "BETWEEN '2018-07-01' AND '2018-07-31'"
    )
    assert sql_matches_planned_time(between_sql, *july) is True

    cast_sql = (
        "SELECT 1 FROM olist.v_orders WHERE order_purchase_timestamp "
        ">= CAST('2018-07-01 00:00:00' AS TIMESTAMP) "
        "AND order_purchase_timestamp < CAST('2018-08-01 00:00:00' AS TIMESTAMP)"
    )
    assert sql_matches_planned_time(cast_sql, *july) is True



def test_build_evidence_skips_mismatched_sql_time():
    from ecommerce_ops_agent.analysis.evidence import build_evidence_from_fetch
    from ecommerce_ops_agent.analysis.planner import FetchTask
    from ecommerce_ops_agent.intent.models import TimeRange
    from ecommerce_ops_agent.metrics.loader import load_metric_catalog

    task = FetchTask(
        task_id="t08",
        metric_id="unit_price",
        time_range=TimeRange(start="2018-07-01", end="2018-07-31"),
        period_label="baseline",
    )
    catalog = load_metric_catalog()
    bad_sql = (
        "SELECT SUM(price)/NULLIF(COUNT(*),0) AS unit_price FROM olist.v_order_items "
        "WHERE is_canceled_or_unavailable = FALSE AND order_purchase_timestamp >= '2018-08-01' "
        "AND order_purchase_timestamp < '2018-09-01' LIMIT 200"
    )
    points = build_evidence_from_fetch(
        task=task,
        catalog=catalog,
        trace_id="trace_bad",
        status="ok",
        rows=[{"unit_price": 117.63582317073171}],
        sql=bad_sql,
    )
    assert points == []

    good_sql = (
        "SELECT SUM(price)/NULLIF(COUNT(*),0) AS unit_price FROM olist.v_order_items "
        "WHERE is_canceled_or_unavailable = FALSE AND order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01' LIMIT 200"
    )
    points_ok = build_evidence_from_fetch(
        task=task,
        catalog=catalog,
        trace_id="trace_ok",
        status="ok",
        rows=[{"unit_price": 124.74}],
        sql=good_sql,
    )
    assert len(points_ok) == 1
    assert points_ok[0].value == 124.74
    assert points_ok[0].time_start == "2018-07-01"


def test_relative_change_uses_same_dimension_not_scalar():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    # Overall GMV dropped 20%; watches_gifts only dropped 5%.
    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="g_cur",
                metric_id="gmv",
                metric_name="商品销售额",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=80.0,
            ),
            EvidencePoint(
                evidence_id="g_base",
                metric_id="gmv",
                metric_name="商品销售额",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=100.0,
            ),
            EvidencePoint(
                evidence_id="c_cur",
                metric_id="gmv",
                metric_name="商品销售额",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=95.0,
                dimensions=["category"],
                dim_values={"category": "watches_gifts"},
            ),
            EvidencePoint(
                evidence_id="c_base",
                metric_id="gmv",
                metric_name="商品销售额",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=100.0,
                dimensions=["category"],
                dim_values={"category": "watches_gifts"},
            ),
        ]
    )
    # Correct same-dimension relative change (-5%) must pass even though scalar is -20%.
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="f_cat",
            statement="watches_gifts 商品销售额为 95.0，相对基期 100.0 下降",
            metric_id="gmv",
            cited_value=95.0,
            time_start="2018-08-01",
            time_end="2018-08-31",
            relative_change=-0.05,
        ),
        idx,
    )
    assert ok, reason

    # Wrongly using overall -20% for the category finding must fail.
    bad, reason2, _ = validate_finding(
        FindingDraft(
            finding_id="f_cat_bad",
            statement="watches_gifts 商品销售额为 95.0，相对基期 100.0 下降",
            metric_id="gmv",
            cited_value=95.0,
            time_start="2018-08-01",
            time_end="2018-08-31",
            relative_change=-0.20,
        ),
        idx,
    )
    assert not bad
    assert reason2 == "relative_change_mismatch"


def test_statement_baseline_number_must_be_in_evidence():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=117.6358,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=124.74,
            ),
        ]
    )
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="f1",
            statement="件单价2018年8月为117.6358，相对2018年7月的124.74下降",
            metric_id="unit_price",
            cited_value=117.6358,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason

    bad, reason2, _ = validate_finding(
        FindingDraft(
            finding_id="f2",
            statement="件单价2018年8月为117.6358，相对2018年7月的999.0下降",
            metric_id="unit_price",
            cited_value=117.6358,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not bad
    assert reason2 == "statement_value_not_in_evidence"


def test_statement_allows_evidenced_delta_but_not_fabricated_baseline():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=117.6358,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=124.74,
            ),
        ]
    )
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="f_delta",
            statement="件单价从124.74降至117.6358，减少7.1042",
            metric_id="unit_price",
            cited_value=117.6358,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason



def test_statement_baseline_must_match_baseline_evidence():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=117.6358,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=124.74,
            ),
        ]
    )
    bad, reason, _ = validate_finding(
        FindingDraft(
            finding_id="f_wrong_base",
            statement="件单价从2018年7月的117.6358降至2018年8月的117.6358",
            metric_id="unit_price",
            cited_value=117.6358,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not bad
    assert reason == "statement_value_not_in_evidence"


def test_sql_comment_and_or_windows_are_rejected():
    from ecommerce_ops_agent.analysis.evidence import sql_matches_planned_time

    july = ("2018-07-01", "2018-07-31")
    comment_sql = (
        "SELECT 1 FROM olist.v_orders "
        "WHERE order_purchase_timestamp >= '2018-08-01' "
        "AND order_purchase_timestamp < '2018-09-01' "
        "-- >= '2018-07-01' AND < '2018-08-01'"
    )
    block_sql = (
        "SELECT 1 FROM olist.v_orders "
        "WHERE order_purchase_timestamp >= '2018-08-01' "
        "AND order_purchase_timestamp < '2018-09-01' "
        "/* >= '2018-07-01' AND < '2018-08-01' */"
    )
    or_sql = (
        "SELECT 1 FROM olist.v_orders WHERE "
        "(order_purchase_timestamp >= '2018-07-01' AND order_purchase_timestamp < '2018-08-01') "
        "OR (order_purchase_timestamp >= '2018-08-01' AND order_purchase_timestamp < '2018-09-01')"
    )
    july_sql = (
        "SELECT 1 FROM olist.v_orders WHERE order_purchase_timestamp >= '2018-07-01' "
        "AND order_purchase_timestamp < '2018-08-01'"
    )
    cast_sql = (
        "SELECT 1 FROM olist.v_orders WHERE order_purchase_timestamp "
        ">= CAST('2018-07-01 00:00:00' AS TIMESTAMP) "
        "AND order_purchase_timestamp < CAST('2018-08-01 00:00:00' AS TIMESTAMP)"
    )
    aug_sql = (
        "SELECT 1 FROM olist.v_orders WHERE order_purchase_timestamp >= '2018-08-01' "
        "AND order_purchase_timestamp < '2018-09-01'"
    )
    assert sql_matches_planned_time(comment_sql, *july) is False
    assert sql_matches_planned_time(block_sql, *july) is False
    assert sql_matches_planned_time(or_sql, *july) is False
    assert sql_matches_planned_time(july_sql, *july) is True
    assert sql_matches_planned_time(cast_sql, *july) is True
    assert sql_matches_planned_time(aug_sql, *july) is False


def test_baseline_month_adjacent_wrong_value_is_rejected():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    idx = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=117.63582317073171,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=124.73991618127575,
            ),
        ]
    )
    bad_statements = [
        "件单价与2018年7月持平，为117.6358",
        "件单价2018年8月117.63，2018年7月117.63",
        "件单价较7月117.63基本持平",
        "件单价2018年8月为117.6358，2018年7月持平为117.6358",
    ]
    for statement in bad_statements:
        ok, reason, _ = validate_finding(
            FindingDraft(
                finding_id="bad",
                statement=statement,
                metric_id="unit_price",
                cited_value=117.63582317073171,
                time_start="2018-08-01",
                time_end="2018-08-31",
            ),
            idx,
        )
        assert not ok, statement
        assert reason == "statement_value_not_in_evidence"

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="good",
            statement="由2018年7月的124.7399降至2018年8月的117.6358",
            metric_id="unit_price",
            cited_value=117.63582317073171,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason

def test_statement_rounded_delta_matches_written_decimals():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    aov = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="aov",
                metric_name="客单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=155.26763899704096,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="aov",
                metric_name="客单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=166.8191208085994,
            ),
        ]
    )
    unit = EvidenceIndex(
        [
            EvidencePoint(
                evidence_id="c",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-08-01",
                time_end="2018-08-31",
                period_label="current",
                value=117.63582317073171,
            ),
            EvidencePoint(
                evidence_id="b",
                metric_id="unit_price",
                metric_name="件单价",
                time_start="2018-07-01",
                time_end="2018-07-31",
                period_label="baseline",
                value=124.73991618127575,
            ),
        ]
    )

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="aov",
            statement="客单价由166.82降至155.27，减少11.55",
            metric_id="aov",
            cited_value=155.26763899704096,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        aov,
    )
    assert ok, reason

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="unit",
            statement="件单价由124.74降至117.64，减少7.10",
            metric_id="unit_price",
            cited_value=117.63582317073171,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        unit,
    )
    assert ok, reason

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="wrong-delta",
            statement="客单价由166.82降至155.27，减少11.56",
            metric_id="aov",
            cited_value=155.26763899704096,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        aov,
    )
    assert not ok
    assert reason == "statement_value_not_in_evidence"

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="wrong-baseline",
            statement="件单价与2018年7月持平，为117.6358",
            metric_id="unit_price",
            cited_value=117.63582317073171,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        unit,
    )
    assert not ok
    assert reason == "statement_value_not_in_evidence"

def test_multi_dimension_baseline_numbers_use_their_own_dimension():
    from ecommerce_ops_agent.analysis.evidence import (
        EvidenceIndex,
        EvidencePoint,
        FindingDraft,
        validate_finding,
    )

    def point(eid, period, value, dim_key, dim_value, start, end):
        return EvidencePoint(
            evidence_id=eid,
            metric_id="gmv",
            metric_name="商品销售额",
            time_start=start,
            time_end=end,
            period_label=period,
            value=value,
            dimensions=[dim_key],
            dim_values={dim_key: dim_value},
        )

    idx = EvidenceIndex(
        [
            point("sp-c", "current", 394403.11, "customer_state", "SP", "2018-08-01", "2018-08-31"),
            point("sp-b", "baseline", 324517.71, "customer_state", "SP", "2018-07-01", "2018-07-31"),
            point("ba-c", "current", 21846.84, "customer_state", "BA", "2018-08-01", "2018-08-31"),
            point("ba-b", "baseline", 42596.91, "customer_state", "BA", "2018-07-01", "2018-07-31"),
            point("pe-c", "current", 11927.03, "customer_state", "PE", "2018-08-01", "2018-08-31"),
            point("pe-b", "baseline", 24482.03, "customer_state", "PE", "2018-07-01", "2018-07-31"),
            point("es-c", "current", 16496.94, "customer_state", "ES", "2018-08-01", "2018-08-31"),
            point("es-b", "baseline", 30146.35, "customer_state", "ES", "2018-07-01", "2018-07-31"),
            point("bo-c", "current", 117691.08, "payment_type", "boleto", "2018-08-01", "2018-08-31"),
            point("bo-b", "baseline", 161525.22, "payment_type", "boleto", "2018-07-01", "2018-07-31"),
            point("cc-c", "current", 685591.8, "payment_type", "credit_card", "2018-08-01", "2018-08-31"),
            point("cc-b", "baseline", 674537.48, "payment_type", "credit_card", "2018-07-01", "2018-07-31"),
        ]
    )
    region = (
        "客户地区结构中，SP 商品销售额由2018年7月的324517.71升至2018年8月的394403.11，增长21.54%；"
        "同期 BA 由42596.91降至21846.84，下降48.72%，PE 由24482.03降至11927.03，下降51.28%，"
        "ES 由30146.35降至16496.94，下降45.28%。"
    )
    pay = (
        "支付方式结构中，boleto 商品销售额由2018年7月的161525.22降至2018年8月的117691.08，下降27.14%；"
        "credit_card 由674537.48升至685591.8，增长1.64%。"
    )
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="region",
            statement=region,
            metric_id="gmv",
            cited_value=394403.11,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason
    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="pay",
            statement=pay,
            metric_id="gmv",
            cited_value=117691.08,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert ok, reason

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="bad-ba",
            statement="客户地区结构中，BA 商品销售额的2018年7月基期为21846.84。",
            metric_id="gmv",
            cited_value=21846.84,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not ok
    assert reason == "statement_value_not_in_evidence"

    ok, reason, _ = validate_finding(
        FindingDraft(
            finding_id="bad-cc",
            statement="支付方式结构中，credit_card 商品销售额的2018年7月基期为681330.75。",
            metric_id="gmv",
            cited_value=685591.8,
            time_start="2018-08-01",
            time_end="2018-08-31",
        ),
        idx,
    )
    assert not ok
    assert reason == "statement_value_not_in_evidence"
