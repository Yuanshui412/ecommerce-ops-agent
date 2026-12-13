"""Readonly SQL execution and result checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.db import connect_readonly
from ecommerce_ops_agent.query.json_util import json_ready


@dataclass
class ExecResult:
    ok: bool
    columns: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    empty: bool = False


def execute_readonly(sql: str, settings: Settings | None = None) -> ExecResult:
    settings = settings or get_settings()
    try:
        with connect_readonly(settings) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                if cur.description is None:
                    return ExecResult(ok=False, error="statement returned no result set")
                cols = [d.name for d in cur.description]
                raw_rows = cur.fetchall()
                rows = [json_ready(dict(r)) for r in raw_rows]
                return ExecResult(ok=True, columns=cols, rows=rows, empty=len(rows) == 0)
    except Exception as e:  # noqa: BLE001 - surface DB errors to repair loop
        return ExecResult(ok=False, error=str(e))


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    return None


def _is_rate_column(name: str) -> bool:
    lowered = name.lower()
    return "rate" in lowered or "ratio" in lowered or lowered.endswith("_pct")


def _is_amount_column(name: str) -> bool:
    lowered = name.lower()
    keys = ("price", "freight", "gmv", "payment_value", "amount", "sales")
    return any(k in lowered for k in keys) and not _is_rate_column(lowered)


def validate_result(
    result: ExecResult,
    *,
    expect_single_value: bool = False,
    expected_columns: list[str] | None = None,
    role: str | None = None,
    seller_id: str | None = None,
) -> list[str]:
    """Check an executed result.

    An empty result is allowed: it means no matching rows, not a guessed zero.
    Callers can read result.empty. A single-value query that returns no row is
    not reasonable, because an aggregate should still return one row.
    """
    errors: list[str] = []
    if not result.ok:
        errors.append(result.error or "execution failed")
        return errors

    if not result.columns:
        errors.append("result has no columns")
    if len(result.columns) != len(set(result.columns)):
        errors.append("result has duplicate column names")

    if expected_columns is not None:
        got = [c.lower() for c in result.columns]
        want = [c.lower() for c in expected_columns]
        if got != want:
            errors.append(
                "column mismatch: expected "
                + ", ".join(expected_columns)
                + "; got "
                + ", ".join(result.columns)
            )

    if expect_single_value and len(result.rows) == 0:
        errors.append("expected single-row aggregate but result is empty")
    if expect_single_value and len(result.rows) > 1:
        errors.append("expected single-row aggregate but got multiple rows")
    value_columns = list(result.columns)
    if role == "merchant" and "seller_id" in [c.lower() for c in value_columns]:
        value_columns = [c for c in value_columns if c.lower() != "seller_id"]
    # True single-value queries: one row and one value column.
    # Single-row multi-metric / comparison results (multiple columns) are allowed
    # when expect_single_value is False.
    if expect_single_value and len(result.rows) == 1 and len(value_columns) != 1:
        errors.append("expected single value but got multiple columns")

    for row in result.rows:
        for k, v in row.items():
            if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                errors.append(f"anomalous value in column {k}: {v}")
                continue
            num = _as_number(v)
            if num is None:
                continue
            if _is_rate_column(k) and (num < 0 or num > 1):
                errors.append(f"rate out of range in column {k}: {v}")
            if _is_amount_column(k) and num < 0:
                errors.append(f"negative amount in column {k}: {v}")

    if role == "merchant":
        if not seller_id:
            errors.append("merchant result check requires seller_id")
        elif "seller_id" not in [c.lower() for c in result.columns]:
            # Cannot confirm scope from the returned columns. Do not treat this as passed.
            errors.append("merchant result scope cannot be verified: seller_id column missing")
        else:
            key = next(c for c in result.columns if c.lower() == "seller_id")
            for row in result.rows:
                got = row.get(key)
                if got is None or str(got) != str(seller_id):
                    errors.append(
                        "merchant result contains another seller_id: "
                        + ("<null>" if got is None else str(got))
                    )
                    break
    return errors