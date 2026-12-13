"""Result comparison for development query eval.

Project rule: unordered unless ranking (ordered).
Column aliases may differ between standard and agent SQL; shared non-numeric
column names are aligned by name so BA/BA cannot match PR/BA. When names differ
and both sides have exactly one dimension label, labels are compared by value.
When names differ and a side has two or more labels, values are aligned by
column appearance order, so swapped dimensions do not match.
Extra numeric columns on the agent side are allowed when standard numbers/labels match.
"""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal


def _is_number(value: Any) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float, Decimal)):
        return True
    if isinstance(value, str):
        try:
            float(value)
            return True
        except ValueError:
            return False
    return False


def _as_float(value: Any) -> float:
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _normalize_label(value: Any) -> str:
    s = str(value).strip()
    # ISO datetime / date → YYYY-MM-DD
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        head = s[:10]
        if head[0:4].isdigit() and head[5:7].isdigit() and head[8:10].isdigit():
            # Month-grain labels: compare as YYYY-MM so 2018-02 vs 2018-02-01 match
            return head[:7]
        return head
    # Bare year-month 2018-02 / 2018/02
    m = re.match(r"^(20\d{2})[-/](\d{1,2})$", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    # date_trunc style without day already covered
    return s


def _label_items(row: dict[str, Any]) -> list[tuple[str, str]]:
    """Non-numeric (column_name, normalized_label) pairs in row order."""
    out: list[tuple[str, str]] = []
    for key, value in row.items():
        if value is None or _is_number(value):
            continue
        out.append((str(key), _normalize_label(value)))
    return out


def _labels(row: dict[str, Any]) -> list[str]:
    return [label for _, label in _label_items(row)]


def _numbers(row: dict[str, Any]) -> list[float]:
    return [_as_float(v) for v in row.values() if _is_number(v)]


def _nums_close(a: list[float], b: list[float], tol: float) -> bool:
    if len(a) != len(b):
        return False
    return all(_num_close(x, y, tol) for x, y in zip(a, b))


def _num_close(x: float, y: float, tol: float) -> bool:
    if abs(x - y) <= tol:
        return True
    # Amounts/rates shown to 2 decimals should not fail on 1e-6 noise.
    if abs(_round2(x) - _round2(y)) <= max(tol, 0.00):
        return True
    if abs(_round2(x) - _round2(y)) <= 0.01 and abs(x - y) <= 0.01 + tol:
        return True
    return abs(_round2(x) - y) <= max(0.01, tol) or abs(x - _round2(y)) <= max(0.01, tol)


def _nums_subset(need: list[float], have: list[float], tol: float) -> bool:
    """Every needed number appears once in have (order ignored), extras allowed."""
    remaining = list(have)
    for n in need:
        found = None
        for i, h in enumerate(remaining):
            if _num_close(h, n, tol):
                found = i
                break
        if found is None:
            return False
        remaining.pop(found)
    return True


def _labels_multiset_subset(need: list[str], have: list[str]) -> bool:
    """Every needed label appears once in have (order ignored), extras allowed.

    Multiplicity matters: need [BA, BA] is not satisfied by have [BA, PR].
    """
    remaining = list(have)
    for label in need:
        try:
            remaining.remove(label)
        except ValueError:
            return False
    return True


def _labels_compatible(std: dict[str, Any], agent: dict[str, Any]) -> bool:
    """Compare dimension labels with name alignment when column names overlap.

    - Shared non-numeric column names: values must match per name (BA/BA vs PR/BA fails).
    - Remaining differently named labels after a shared-name match: multiset
      subset with multiplicity.
    - No shared names, both sides exactly one label: compare by value
      (preserves alias differences such as category vs product_category_name).
    - No shared names, otherwise: align by column appearance order.
    """
    std_items = _label_items(std)
    agent_items = _label_items(agent)
    if not std_items:
        return True

    std_by_name = {name: label for name, label in std_items}
    agent_by_name = {name: label for name, label in agent_items}
    shared = set(std_by_name) & set(agent_by_name)

    if shared:
        for name in shared:
            if std_by_name[name] != agent_by_name[name]:
                return False
        std_rest = [label for name, label in std_items if name not in shared]
        agent_rest = [label for name, label in agent_items if name not in shared]
        return _labels_multiset_subset(std_rest, agent_rest)

    # No shared column names.
    # Both sides have exactly one dimension label: compare by value, so single
    # dimension aliases (category vs product_category_name) still match.
    if len(std_items) == 1 and len(agent_items) == 1:
        return std_items[0][1] == agent_items[0][1]
    # Agent has no dimension label at all: cannot cover the standard labels.
    if not agent_items:
        return False
    # Two or more dimension labels on a side: align by column appearance order.
    # Swapped values (BA/PR vs PR/BA) must not be compatible. Extra trailing
    # agent labels are allowed, as before.
    std_labels = [label for _, label in std_items]
    agent_labels = [label for _, label in agent_items]
    if len(agent_labels) < len(std_labels):
        return False
    return std_labels == agent_labels[: len(std_labels)]


def _row_compatible(
    std: dict[str, Any],
    agent: dict[str, Any],
    *,
    tol: float,
) -> bool:
    if not _labels_compatible(std, agent):
        return False
    std_nums = _numbers(std)
    agent_nums = _numbers(agent)
    if not std_nums and not agent_nums:
        # Labels already checked; both sides non-numeric only.
        return True
    return _nums_subset(std_nums, agent_nums, tol)


def _old_sorted_numbers_match(
    standard_rows: list[dict[str, Any]],
    agent_rows: list[dict[str, Any]],
    *,
    tol: float = 1e-6,
) -> bool:
    """Legacy comparator: sorted flat numbers only (no labels; extras break match)."""

    def flat(rows: list[dict[str, Any]]) -> list[float]:
        out: list[float] = []
        for row in rows:
            out.extend(_numbers(row))
        return sorted(out)

    a = flat(standard_rows)
    b = flat(agent_rows)
    if len(a) != len(b):
        return False
    return all(_num_close(x, y, tol) for x, y in zip(a, b))



def _dim_key(row: dict[str, Any]) -> tuple[str, ...]:
    """Dimension key for truncation overlap maps.

    Include column names so seller_state=BA/customer_state=PR does not collide
    with seller_state=PR/customer_state=BA. Sorted by column name for stability.
    """
    items = _label_items(row)
    if not items:
        return tuple()
    return tuple(f"{name}={label}" for name, label in sorted(items, key=lambda x: x[0]))


def _is_zero_value_row(row: dict[str, Any], *, tol: float) -> bool:
    nums = _numbers(row)
    if not nums:
        return False
    return all(abs(n) <= tol or abs(_round2(n)) <= 0.0 for n in nums)


def _compare_truncated_by_dim_key(
    std: list[dict[str, Any]],
    ag: list[dict[str, Any]],
    *,
    tol: float,
    old_match: bool,
) -> dict[str, Any]:
    """Both sides hit LIMIT: never match without a full (no-LIMIT) compare elsewhere.

    Partial or even complete overlap of the truncated windows is insufficient:
    different ORDER BY / unstable sort can share some keys while missing others.
    Eval harness should strip LIMIT and compare full results when both are truncated.
    """
    std_map: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in std:
        key = _dim_key(row)
        if key:
            std_map[key] = row
    ag_map: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in ag:
        key = _dim_key(row)
        if key:
            ag_map[key] = row
    overlap = set(std_map) & set(ag_map)
    value_mismatch = False
    for key in overlap:
        if not _row_compatible(std_map[key], ag_map[key], tol=tol):
            value_mismatch = True
            break
    kind = "label_or_value" if value_mismatch else "limit_truncation"
    return {
        "match": False,
        "mismatch_kind": kind,
        "old_comparator_match": old_match,
        "comparator_artifact": not value_mismatch,
        "truncation_overlap": len(overlap),
        "truncation_note": (
            "both sides LIMIT-truncated; refuse match without full no-LIMIT compare"
        ),
    }


MismatchKind = Literal[
    "match",
    "row_count",
    "label_or_value",
    "order",
    "limit_truncation",
]


def compare_result_rows(
    standard_rows: list[dict[str, Any]],
    agent_rows: list[dict[str, Any]],
    *,
    ordered: bool = False,
    tol: float = 1e-6,
    default_limit: int = 200,
    single_highest: bool = False,
    full_result: bool = False,
) -> dict[str, Any]:
    """Compare result rows.

    Unordered: multiset of rows by (name-aligned labels, numbers subset).
    Ordered (ranking): same sequence.

    When both sides have default_limit rows and full_result is False, treat the
    windows as still LIMIT-truncated and refuse match (eval should strip LIMIT and
    re-compare with full_result=True). When full_result is True, the rows are
    already the complete no-LIMIT result, so exactly default_limit rows may match.
    """
    std = list(standard_rows or [])
    ag = list(agent_rows or [])
    old_match = _old_sorted_numbers_match(std, ag, tol=tol)


    # Both sides hit default LIMIT: still a truncated window unless caller says full.
    if (
        not full_result
        and len(std) == len(ag) == default_limit
        and not ordered
        and not single_highest
    ):
        return _compare_truncated_by_dim_key(std, ag, tol=tol, old_match=old_match)

    # 「最高/最多」: agent returned only the top row; standard may be top-N.
    if single_highest and len(ag) == 1 and len(std) >= 1:
        top = std[0]
        # If standard is not ordered by metric, pick max numeric row.
        if not ordered:
            def score(row: dict[str, Any]) -> float:
                nums = _numbers(row)
                return max(nums) if nums else float("-inf")

            top = max(std, key=score)
        if _row_compatible(top, ag[0], tol=tol):
            return {
                "match": True,
                "mismatch_kind": "match",
                "old_comparator_match": old_match,
                "comparator_artifact": len(std) != 1,
            }

    # Ignore all-zero empty-bucket rows on either side (empty months), except when
    # both sides are still LIMIT-truncated windows (handled above).
    if (
        not ordered
        and not single_highest
        and (
            full_result
            or not (len(standard_rows or []) == len(agent_rows or []) == default_limit)
        )
    ):
        std = [r for r in std if not _is_zero_value_row(r, tol=tol)]
        ag = [r for r in ag if not _is_zero_value_row(r, tol=tol)]

    if len(std) != len(ag):
        # Also allow agent top-1 vs standard top-N for ranking tags without single_highest flag
        if ordered and len(ag) == 1 and len(std) >= 1 and _row_compatible(std[0], ag[0], tol=tol):
            return {
                "match": True,
                "mismatch_kind": "match",
                "old_comparator_match": old_match,
                "comparator_artifact": True,
            }
        # Unordered: allow agent to have extra all-zero empty-bucket rows (handled below).
        if not ordered and len(ag) > len(std):
            pass
        else:
            return {
                "match": False,
                "mismatch_kind": "row_count",
                "old_comparator_match": old_match,
                "comparator_artifact": False,
            }

    if ordered:
        for s_row, a_row in zip(std, ag):
            if not _row_compatible(s_row, a_row, tol=tol):
                return {
                    "match": False,
                    "mismatch_kind": "order" if _row_compatible_any_perm(s_row, ag, tol=tol) else "label_or_value",
                    "old_comparator_match": old_match,
                    "comparator_artifact": False,
                }
        match = True
        kind: MismatchKind = "match"
    else:
        unused = list(range(len(ag)))
        ok = True
        for s_row in std:
            found = None
            for idx in unused:
                if _row_compatible(s_row, ag[idx], tol=tol):
                    found = idx
                    break
            if found is None:
                ok = False
                break
            unused.remove(found)
        if ok and unused:
            for idx in unused:
                if not _is_zero_value_row(ag[idx], tol=tol):
                    ok = False
                    break
        match = ok
        kind = "match" if ok else "label_or_value"

    artifact = match != old_match
    return {
        "match": match,
        "mismatch_kind": kind if not match else "match",
        "old_comparator_match": old_match,
        "comparator_artifact": artifact,
    }


def _row_compatible_any_perm(
    std_row: dict[str, Any],
    agent_rows: list[dict[str, Any]],
    *,
    tol: float,
) -> bool:
    return any(_row_compatible(std_row, a, tol=tol) for a in agent_rows)


def is_ranking_question(question: dict[str, Any]) -> bool:
    tags = question.get("tags") or []
    if "ranking" in tags:
        return True
    q = question.get("question") or ""
    return "排名" in q or "排行" in q.lower() or "top" in q.lower()


def is_single_highest_question(question: dict[str, Any]) -> bool:
    from ecommerce_ops_agent.intent.normalize import looks_like_single_highest

    return looks_like_single_highest(question.get("question") or "")
