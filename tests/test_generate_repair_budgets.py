# -*- coding: utf-8 -*-
"""Unit tests: generate retries vs repair budget; full_result vs truncated 200-row windows."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from ecommerce_ops_agent.intent.models import Intent, Route, Scope
from ecommerce_ops_agent.llm.client import LLMError
from ecommerce_ops_agent.query.engine import QueryEngine
from ecommerce_ops_agent.query.execute import ExecResult
from ecommerce_ops_agent.query.result_compare import compare_result_rows
from ecommerce_ops_agent.query.sql_validate import ValidationResult


def test_limit_200_truncation_without_full_compare_not_match():
    """Both sides still LIMIT-truncated (200 rows): must not match."""
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "limit_truncation"


def test_full_result_exactly_200_identical_can_match():
    """After no-LIMIT full compare, exactly 200 identical rows may match."""
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False, full_result=True)
    assert cmp["match"] is True
    assert cmp["mismatch_kind"] == "match"


def test_full_result_exactly_200_mismatch_still_false():
    """Full compare with exactly 200 rows but different values must not match."""
    std = [{"seller_id": f"s{i}", "gmv": float(i)} for i in range(200)]
    ag = [{"seller_id": f"s{i}", "gmv": float(i + 1)} for i in range(200)]
    cmp = compare_result_rows(std, ag, ordered=False, full_result=True)
    assert cmp["match"] is False
    assert cmp["mismatch_kind"] == "label_or_value"


def _ops_intent() -> Intent:
    return Intent(
        route=Route.query,
        metrics=["gmv"],
        dimensions=[],
        scope=Scope(role="ops", seller_id=None),
        assumptions=[],
    )


def test_generate_retries_do_not_consume_repair_budget():
    """After sql_generate used retries, validate/execute still get up to 2 repairs."""
    catalog = MagicMock()
    llm = MagicMock()
    settings = MagicMock()
    settings.sql_default_limit = 200

    engine = QueryEngine(catalog=catalog, llm=llm, settings=settings)
    intent = _ops_intent()

    gen_calls = {"n": 0}
    repair_calls = {"n": 0}

    def fake_generate(intent_arg, catalog_arg, llm_arg):
        gen_calls["n"] += 1
        if gen_calls["n"] <= 2:
            raise LLMError("Model returned non-JSON: unexpected")
        return ("SELECT 1 AS gmv", [])

    def fake_repair(intent_arg, catalog_arg, llm_arg, *, previous_sql, error):
        repair_calls["n"] += 1
        return (f"SELECT {repair_calls['n']} AS gmv -- repaired", [])

    bad_v = ValidationResult(ok=False, errors=["bad sql"], normalized_sql=None, tables=[])
    good_sql = "SELECT 2 AS gmv -- repaired"
    good_v = ValidationResult(ok=True, errors=[], normalized_sql=good_sql, tables=["v_order_items"])

    validate_seq = [bad_v, bad_v, good_v]
    validate_calls = {"n": 0}

    def fake_validate(sql, *, role, seller_id, default_limit=200, inject_limit=True):
        validate_calls["n"] += 1
        idx = min(validate_calls["n"] - 1, len(validate_seq) - 1)
        return validate_seq[idx]

    good_exe = ExecResult(ok=True, columns=["gmv"], rows=[{"gmv": 1.0}], error=None)

    with (
        patch("ecommerce_ops_agent.query.engine.generate_sql", side_effect=fake_generate),
        patch("ecommerce_ops_agent.query.engine.repair_sql", side_effect=fake_repair),
        patch("ecommerce_ops_agent.query.engine.validate_sql", side_effect=fake_validate),
        patch(
            "ecommerce_ops_agent.query.engine.ensure_merchant_seller_column",
            side_effect=lambda sql, role, seller_id: sql,
        ),
        patch(
            "ecommerce_ops_agent.query.engine.execute_readonly",
            return_value=good_exe,
        ),
        patch(
            "ecommerce_ops_agent.query.engine.validate_result",
            return_value=[],
        ),
        patch(
            "ecommerce_ops_agent.query.engine.explain_result",
            return_value="ok answer",
        ),
        patch("ecommerce_ops_agent.query.engine.save_query_trace"),
    ):
        result = engine.run(intent, question="总商品销售额")

    assert gen_calls["n"] == 3  # 2 failures + 1 success
    assert repair_calls["n"] == 2  # still allowed full repair budget
    assert result.status == "ok"
    assert result.retries == 2  # repair_retries only
    assert result.sql == good_sql
