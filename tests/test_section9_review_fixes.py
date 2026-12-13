
"""Section 9 review fixes: title draft NL path + 如何影响 cause routing."""

from __future__ import annotations

from ecommerce_ops_agent.analysis.suggestions import (
    deterministic_suggestions,
    wants_title_draft,
)
from ecommerce_ops_agent.intent.models import Route
from ecommerce_ops_agent.intent.normalize import (
    coerce_route_for_question,
    looks_like_cause_analysis,
    looks_like_descriptive_query,
)


def test_how_affect_counts_as_cause_not_downgraded_by_compare():
    q = "对比2018年7月和8月，类目结构如何影响商品销售额？"
    assert looks_like_cause_analysis(q) is True
    assert looks_like_descriptive_query(q) is False
    assert coerce_route_for_question(q, Route.analyze) == Route.analyze


def test_plain_compare_still_coerces_to_query():
    q = "对比2018年7月和8月支付方式结构"
    assert looks_like_cause_analysis(q) is False
    assert looks_like_descriptive_query(q) is True
    assert coerce_route_for_question(q, Route.analyze) == Route.query


def test_wants_title_draft_detection():
    assert wants_title_draft("请给出本地标题草稿建议") is True
    assert wants_title_draft("为什么销售额下降了？") is False


def test_deterministic_title_draft_when_asked():
    findings = [
        {"finding_id": "f_gmv", "statement": "2018年8月商品销售额相对7月下降"},
    ]
    out = deterministic_suggestions(
        findings,
        question="为什么2018年8月相对7月商品销售额下降了？请给出本地标题草稿建议。",
    )
    drafts = [x for x in out if x.get("action_type") == "title_draft"]
    assert len(drafts) == 1
    payload = drafts[0]["payload"]
    assert drafts[0]["kind"] == "executable"
    assert payload["product_id"]
    assert payload["seller_id"]
    assert payload["draft_text"]
    assert "已同步平台" not in payload["draft_text"]
