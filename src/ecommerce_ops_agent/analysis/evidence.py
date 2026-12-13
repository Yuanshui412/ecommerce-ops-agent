"""Evidence index + finding grounding checks (AC-8)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from ecommerce_ops_agent.analysis.allowed import is_allowed_metric, scan_forbidden
from ecommerce_ops_agent.analysis.planner import FetchTask
from ecommerce_ops_agent.metrics.loader import MetricCatalog


def _to_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str):
        s = value.strip().replace(",", "")
        if not s:
            return None
        try:
            return float(Decimal(s))
        except (InvalidOperation, ValueError):
            return None
    return None


def _numbers_close(a: float, b: float, rel_tol: float = 1e-6, abs_tol: float = 1e-6) -> bool:
    return abs(a - b) <= max(abs_tol, rel_tol * max(abs(a), abs(b)))


def _parse_ymd(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


_DATE_TOKEN = r"(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?)"
# Plain literal, TIMESTAMP '…', CAST('…' AS TIMESTAMP/DATE), or '…'::timestamp
_DATE_EXPR = (
    rf"(?:CAST\s*\(\s*['\"]{_DATE_TOKEN}['\"]\s+AS\s+(?:TIMESTAMP|DATE)\s*\)"
    rf"|(?:TIMESTAMP\s+)?['\"]{_DATE_TOKEN}['\"]\s*::\s*(?:timestamp|date)"
    rf"|(?:TIMESTAMP\s+)?['\"]{_DATE_TOKEN}['\"])"
)
_BOUND_RE = re.compile(
    rf"(?P<op>>=|<=|>|<)\s*{_DATE_EXPR}",
    re.IGNORECASE,
)
_BETWEEN_RE = re.compile(
    rf"BETWEEN\s+{_DATE_EXPR}\s+AND\s+{_DATE_EXPR}",
    re.IGNORECASE,
)



def _to_date_only(raw: str) -> date | None:
    raw = raw.strip()
    try:
        if "T" in raw or " " in raw:
            return datetime.fromisoformat(raw.replace(" ", "T")).date()
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None



def _strip_sql_comments(sql: str) -> str:
    """Remove -- and /* */ comments, leaving quoted string contents intact."""
    out: list[str] = []
    i = 0
    n = len(sql)
    quote = None
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if quote:
            out.append(ch)
            if ch == quote:
                if nxt == quote:
                    out.append(nxt)
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] not in "\r\n":
                i += 1
            out.append(" ")
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i = min(n, i + 2)
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def extract_sql_time_bounds(sql: str) -> tuple[date | None, date | None, str | None]:
    """Extract a primary lower/upper date bound from SQL predicates.

    Returns (lower_inclusive, upper, upper_mode) where upper_mode is
    'inclusive', 'exclusive', or None.
    """
    if not sql:
        return None, None, None
    sql = _strip_sql_comments(sql)
    lowers: list[date] = []
    uppers: list[tuple[date, str]] = []

    for m in _BETWEEN_RE.finditer(sql):
        dates = [
            m.group(i)
            for i in range(1, (m.lastindex or 0) + 1)
            if m.group(i) and re.match(r"\d{4}-\d{2}-\d{2}", m.group(i))
        ]
        a = _to_date_only(dates[0]) if dates else None
        b = _to_date_only(dates[1]) if len(dates) > 1 else None
        if a is not None:
            lowers.append(a)
        if b is not None:
            uppers.append((b, "inclusive"))

    for m in _BOUND_RE.finditer(sql):
        op = m.group("op")
        dates = [
            m.group(i)
            for i in range(1, (m.lastindex or 0) + 1)
            if m.group(i) and re.match(r"\d{4}-\d{2}-\d{2}", m.group(i))
        ]
        d = _to_date_only(dates[0]) if dates else None
        if d is None:
            continue
        if op == ">=":
            lowers.append(d)
        elif op == ">":
            lowers.append(d + timedelta(days=1))
        elif op == "<":
            uppers.append((d, "exclusive"))
        elif op == "<=":
            uppers.append((d, "inclusive"))

    lower = min(lowers) if lowers else None
    if not uppers:
        return lower, None, None
    upper, mode = uppers[0]
    for u, m in uppers[1:]:
        u_incl = u - timedelta(days=1) if m == "exclusive" else u
        cur_incl = upper - timedelta(days=1) if mode == "exclusive" else upper
        if u_incl < cur_incl:
            upper, mode = u, m
    return lower, upper, mode



def _exclusive_upper(upper: date, mode: str) -> date:
    return upper if mode == "exclusive" else upper + timedelta(days=1)


def _sql_has_multiple_date_windows(sql: str) -> bool:
    """True when date predicates describe more than one distinct window.

    OR-combined July and August windows otherwise collapse to the earliest
    lower bound and the tightest upper bound, which can look like July only.
    Repeated copies of the same window, such as a join filtered twice, stay allowed.
    """
    windows: set[tuple[date, date]] = set()
    lowers: list[date] = []
    uppers: list[tuple[date, str]] = []

    for m in _BETWEEN_RE.finditer(sql):
        dates = [
            m.group(i)
            for i in range(1, (m.lastindex or 0) + 1)
            if m.group(i) and re.match(r"\d{4}-\d{2}-\d{2}", m.group(i))
        ]
        a = _to_date_only(dates[0]) if dates else None
        b = _to_date_only(dates[1]) if len(dates) > 1 else None
        if a is not None and b is not None:
            windows.add((a, b + timedelta(days=1)))

    for m in _BOUND_RE.finditer(sql):
        op = m.group("op")
        dates = [
            m.group(i)
            for i in range(1, (m.lastindex or 0) + 1)
            if m.group(i) and re.match(r"\d{4}-\d{2}-\d{2}", m.group(i))
        ]
        d = _to_date_only(dates[0]) if dates else None
        if d is None:
            continue
        if op == ">=":
            lowers.append(d)
        elif op == ">":
            lowers.append(d + timedelta(days=1))
        elif op == "<":
            uppers.append((d, "exclusive"))
        elif op == "<=":
            uppers.append((d, "inclusive"))

    distinct_lowers = set(lowers)
    distinct_uppers = {_exclusive_upper(u, mode) for u, mode in uppers}
    if len(distinct_lowers) > 1 or len(distinct_uppers) > 1:
        return True
    if windows:
        if len(windows) > 1:
            return True
        only = next(iter(windows))
        if distinct_lowers and only[0] not in distinct_lowers:
            return True
        if distinct_uppers and only[1] not in distinct_uppers:
            return True
    return False


def sql_matches_planned_time(
    sql: str | None,
    time_start: str | None,
    time_end: str | None,
) -> bool:
    """True iff SQL date predicates align with the planned inclusive task window.

    Analysis evidence must not use a fetch whose SQL covers a different period
    than the planned task time (e.g. August SQL for a July baseline task).
    """
    expected_start = _parse_ymd(time_start)
    expected_end = _parse_ymd(time_end)
    if expected_start is None or expected_end is None:
        return True
    if not sql or not str(sql).strip():
        return False

    cleaned = _strip_sql_comments(str(sql))
    if _sql_has_multiple_date_windows(cleaned):
        return False
    lower, upper, mode = extract_sql_time_bounds(cleaned)
    if lower is None or upper is None or mode is None:
        return False
    if lower != expected_start:
        return False
    if mode == "exclusive":
        return upper == expected_end + timedelta(days=1)
    return upper == expected_end


def _strip_non_metric_numbers(statement: str) -> str:
    """Remove years/dates/percentages so remaining numbers are metric-like."""
    text = statement
    text = re.sub(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2})?", " ", text)
    text = re.sub(r"\d{4}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?", " ", text)
    text = re.sub(r"\d{1,2}\s*月\s*\d{1,2}\s*日", " ", text)
    text = re.sub(r"\d{4}\s*年", " ", text)
    text = re.sub(r"\d+(?:\.\d+)?\s*%", " ", text)
    return text


def _strip_thousands_separators(text: str) -> str:
    """Join 878,044.27 into 878044.27 so statement checks see the written metric value."""
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"(\d),(\d{3})(?!\d)", r"\1\2", text)
    return text


def _written_decimal_places(raw: str) -> int:
    if "." not in raw:
        return 0
    return len(raw.split(".", 1)[1])


def _round_half_up(value: float, decimals: int) -> Decimal:
    quantum = Decimal("1").scaleb(-decimals)
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)


def _matches_evidence_number(raw: str, evidence: float) -> bool:
    """True if written number matches evidence, including rounding to written decimals."""
    try:
        written = float(raw)
    except ValueError:
        return False
    if _numbers_close(written, evidence, rel_tol=1e-4, abs_tol=1e-4):
        return True
    decimals = _written_decimal_places(raw)
    try:
        return _round_half_up(evidence, decimals) == _round_half_up(written, decimals)
    except (InvalidOperation, ValueError):
        return False


def extract_statement_metric_number_tokens(statement: str) -> list[str]:
    text = _strip_non_metric_numbers(_strip_thousands_separators(statement or ""))
    tokens: list[str] = []
    for m in re.finditer(r"(?<![0-9.])(-?\d+(?:\.\d+)?)(?![0-9.])", text):
        raw = m.group(1)
        if re.fullmatch(r"-?\d+", raw):
            iv = int(raw)
            if 1 <= abs(iv) <= 31:
                continue
            if 1900 <= abs(iv) <= 2100:
                continue
        tokens.append(raw)
    return tokens


def extract_statement_metric_numbers(statement: str) -> list[float]:
    nums: list[float] = []
    for raw in extract_statement_metric_number_tokens(statement):
        try:
            nums.append(float(raw))
        except ValueError:
            continue
    return nums


@dataclass
class EvidencePoint:
    evidence_id: str
    metric_id: str
    metric_name: str
    time_start: str | None
    time_end: str | None
    period_label: str
    value: float | None
    unit: str | None = None
    dimensions: list[str] = field(default_factory=list)
    dim_values: dict[str, Any] = field(default_factory=dict)
    query_trace_id: str | None = None
    task_id: str | None = None
    raw_row: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FindingDraft:
    finding_id: str
    statement: str
    metric_id: str
    cited_value: float | None
    time_start: str | None = None
    time_end: str | None = None
    relative_change: float | None = None
    evidence_ids: list[str] = field(default_factory=list)
    period_label: str | None = None


def extract_metric_value(
    rows: list[dict[str, Any]], metric_id: str
) -> tuple[float | None, dict[str, Any]]:
    if not rows:
        return None, {}
    if len(rows) == 1:
        row = rows[0]
        for key in (metric_id, f"{metric_id}_value", "value", "metric_value"):
            if key in row:
                num = _to_number(row[key])
                if num is not None:
                    return num, dict(row)
        nums = [(k, _to_number(v)) for k, v in row.items()]
        nums = [(k, v) for k, v in nums if v is not None]
        if len(nums) == 1:
            return nums[0][1], dict(row)
        for k, v in nums:
            if k.endswith("_id") or k in {"seller_id", "product_id", "order_id"}:
                continue
            return v, dict(row)
        return None, dict(row)
    return None, {}


def build_evidence_from_fetch(
    *,
    task: FetchTask,
    catalog: MetricCatalog,
    trace_id: str,
    status: str,
    rows: list[dict[str, Any]],
    sql: str | None = None,
) -> list[EvidencePoint]:
    if status != "ok":
        return []
    # Gate: planned task time must constrain the actual SQL window.
    if not sql_matches_planned_time(sql, task.time_range.start, task.time_range.end):
        return []
    try:
        mdef = catalog.get(task.metric_id)
        name, unit = mdef.name, mdef.unit
    except KeyError:
        name, unit = task.metric_id, None

    points: list[EvidencePoint] = []
    if not task.dimensions:
        value, row = extract_metric_value(rows, task.metric_id)
        points.append(
            EvidencePoint(
                evidence_id=f"{task.task_id}:scalar",
                metric_id=task.metric_id,
                metric_name=name,
                time_start=task.time_range.start,
                time_end=task.time_range.end,
                period_label=task.period_label,
                value=value,
                unit=unit,
                dimensions=[],
                query_trace_id=trace_id,
                task_id=task.task_id,
                raw_row=row,
            )
        )
        return points

    for i, row in enumerate(rows[:50]):
        value, _ = extract_metric_value([row], task.metric_id)
        dim_values = {d: row.get(d) for d in task.dimensions if d in row}
        if not dim_values:
            for k, v in row.items():
                if k == task.metric_id:
                    continue
                if _to_number(v) is None:
                    dim_values[k] = v
        points.append(
            EvidencePoint(
                evidence_id=f"{task.task_id}:r{i}",
                metric_id=task.metric_id,
                metric_name=name,
                time_start=task.time_range.start,
                time_end=task.time_range.end,
                period_label=task.period_label,
                value=value,
                unit=unit,
                dimensions=list(task.dimensions),
                dim_values=dim_values,
                query_trace_id=trace_id,
                task_id=task.task_id,
                raw_row=dict(row),
            )
        )
    return points


def _dim_values_equal(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if set(a.keys()) != set(b.keys()):
        if len(a) != len(b):
            return False
        av = sorted(str(v) for v in a.values())
        bv = sorted(str(v) for v in b.values())
        return av == bv
    for k, v in a.items():
        if str(b.get(k)) != str(v):
            return False
    return True


class EvidenceIndex:
    def __init__(self, points: list[EvidencePoint] | None = None) -> None:
        self.points: list[EvidencePoint] = list(points or [])

    def add_many(self, points: list[EvidencePoint]) -> None:
        self.points.extend(points)

    def scalars(self) -> list[EvidencePoint]:
        return [p for p in self.points if not p.dimensions]

    def find_matching(
        self,
        *,
        metric_id: str,
        value: float,
        time_start: str | None = None,
        time_end: str | None = None,
    ) -> EvidencePoint | None:
        candidates = [
            p
            for p in self.points
            if p.metric_id == metric_id and p.value is not None and _numbers_close(p.value, value)
        ]
        if time_start:
            narrowed = [p for p in candidates if p.time_start == time_start]
            if narrowed:
                candidates = narrowed
        if time_end:
            narrowed = [p for p in candidates if p.time_end == time_end]
            if narrowed:
                candidates = narrowed
        return candidates[0] if candidates else None

    def pair_change(self, metric_id: str) -> dict[str, Any] | None:
        cur = next(
            (p for p in self.scalars() if p.metric_id == metric_id and p.period_label == "current"),
            None,
        )
        base = next(
            (p for p in self.scalars() if p.metric_id == metric_id and p.period_label == "baseline"),
            None,
        )
        if not cur or not base or cur.value is None or base.value is None:
            return None
        change = None
        if base.value != 0:
            change = (cur.value - base.value) / abs(base.value)
        return {
            "metric_id": metric_id,
            "current": cur,
            "baseline": base,
            "absolute_change": cur.value - base.value,
            "relative_change": change,
        }

    def pair_change_for_dims(
        self,
        *,
        metric_id: str,
        dim_values: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Relative change for the same dimension values across current vs baseline."""
        cur = next(
            (
                p
                for p in self.points
                if p.metric_id == metric_id
                and p.period_label == "current"
                and p.dimensions
                and p.value is not None
                and _dim_values_equal(p.dim_values, dim_values)
            ),
            None,
        )
        base = next(
            (
                p
                for p in self.points
                if p.metric_id == metric_id
                and p.period_label == "baseline"
                and p.dimensions
                and p.value is not None
                and _dim_values_equal(p.dim_values, dim_values)
            ),
            None,
        )
        if not cur or not base:
            return None
        change = None
        if base.value != 0:
            change = (cur.value - base.value) / abs(base.value)
        return {
            "metric_id": metric_id,
            "current": cur,
            "baseline": base,
            "absolute_change": cur.value - base.value,
            "relative_change": change,
        }

    def values_for_metric(self, metric_id: str) -> list[float]:
        return [p.value for p in self.points if p.metric_id == metric_id and p.value is not None]

    def to_prompt_block(self) -> str:
        lines: list[str] = []
        for p in self.points:
            if p.value is None:
                continue
            dim = ""
            if p.dim_values:
                dim = " dims=" + ",".join(f"{k}={v}" for k, v in p.dim_values.items())
            lines.append(
                f"- {p.evidence_id}: metric={p.metric_id}({p.metric_name}) "
                f"period={p.period_label} {p.time_start}~{p.time_end} value={p.value}{dim} "
                f"trace={p.query_trace_id}"
            )
        return "\n".join(lines) if lines else "(no numeric evidence)"


def _relative_pair_for_finding(
    draft: FindingDraft, matched: EvidencePoint, index: EvidenceIndex
) -> dict[str, Any] | None:
    if matched.dimensions and matched.dim_values:
        return index.pair_change_for_dims(metric_id=draft.metric_id, dim_values=matched.dim_values)
    return index.pair_change(draft.metric_id)


def _statement_numbers_in_evidence(
    statement: str,
    *,
    metric_id: str,
    index: EvidenceIndex,
    matched: EvidencePoint,
) -> bool:
    """Every metric-like number in the statement must be grounded.

    Allowed anchors: evidence values for the same metric (current and baseline),
    and absolute differences between any two of those values (so '减少 29184'
    derived from two evidenced period values still passes). Fabricated baseline
    figures that appear in neither evidence nor such a difference are rejected.
    """
    tokens = extract_statement_metric_number_tokens(statement)
    if not tokens:
        return True
    allowed = list(index.values_for_metric(metric_id))
    if matched.value is not None and not any(_numbers_close(matched.value, a) for a in allowed):
        allowed.append(matched.value)
    if not allowed:
        return False
    # Absolute deltas between evidenced values (same metric) are also OK.
    deltas: list[float] = []
    for i, a in enumerate(allowed):
        for b in allowed[i + 1 :]:
            deltas.append(abs(a - b))
    pool = list(allowed) + deltas
    for raw in tokens:
        if not any(_matches_evidence_number(raw, a) for a in pool):
            return False
    return True


def _baseline_points_for_finding(
    index: EvidenceIndex, metric_id: str, matched: EvidencePoint
) -> list[EvidencePoint]:
    points = [
        p
        for p in index.points
        if p.metric_id == metric_id and p.period_label == "baseline" and p.value is not None
    ]
    if matched.dimensions and matched.dim_values:
        return [
            p
            for p in points
            if p.dimensions and _dim_values_equal(p.dim_values, matched.dim_values)
        ]
    return [p for p in points if not p.dimensions]


def _baseline_attributed_numbers(statement: str, baseline_months: set[int]) -> list[tuple[str, int]]:
    """Numbers the statement presents as the baseline-period value."""
    text = _strip_thousands_separators(statement or "")
    found: list[tuple[str, int]] = []

    def add(raw: str, pos: int) -> None:
        try:
            float(raw)
        except ValueError:
            return
        found.append((raw, pos))

    for m in re.finditer(r"基期[^0-9\-]{0,12}(-?\d+(?:\.\d+)?)", text):
        add(m.group(1), m.start(1))
    for month in baseline_months:
        pat = rf"{month}\s*月\s*(?:的|为|是)\s*(-?\d+(?:\.\d+)?)"
        for m in re.finditer(pat, text):
            add(m.group(1), m.start(1))
    for m in re.finditer(
        r"(?:从|由)\s*(-?\d+(?:\.\d+)?)\s*(?:降至|升至|降到|升到|下降至|上升至|下降到|上升到|变为)",
        text,
    ):
        add(m.group(1), m.start(1))

    # A metric number written beside the baseline month belongs to that baseline,
    # even without 的/为/是 or 从/由. Do not treat a later delta as that value.
    month_hits = [
        (m.start(), int(m.group(1)))
        for m in re.finditer(r"(?<!\d)(\d{1,2})\s*月", text)
    ]
    for m in re.finditer(r"(?<![0-9.])(-?\d+(?:\.\d+)?)(?![0-9.])", text):
        raw = m.group(1)
        if re.fullmatch(r"-?\d+", raw):
            iv = abs(int(raw))
            if 1900 <= iv <= 2100:
                continue
            after = text[m.end(): m.end() + 2]
            if "日" in after or "月" in after:
                continue
        before = text[max(0, m.start() - 8): m.start()]
        if re.search(r"(减少|增加|下降|上升|增长|降低|升高)\s*$", before):
            continue
        if text[m.end(): m.end() + 2].lstrip().startswith("%"):
            continue
        preceding = [month for pos, month in month_hits if pos < m.start()]
        if not preceding:
            continue
        if preceding[-1] in baseline_months:
            add(raw, m.start(1))
    return found



def _dimension_labels_in_statement(
    text: str, index: EvidenceIndex, metric_id: str
) -> list[tuple[int, int, dict[str, Any]]]:
    """Dimension labels written in the statement, as (start, end, dim_values)."""
    labels: list[tuple[int, int, dict[str, Any]]] = []
    seen: set[tuple[str, str]] = set()
    for p in index.points:
        if p.metric_id != metric_id or not p.dim_values:
            continue
        for value in p.dim_values.values():
            label = str(value)
            key = (label, str(sorted((k, str(v)) for k, v in p.dim_values.items())))
            if not label or key in seen:
                continue
            seen.add(key)
            for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(label)}(?![A-Za-z0-9_])", text):
                labels.append((m.start(), m.end(), dict(p.dim_values)))
    labels.sort(key=lambda item: item[0])
    return labels


def _baseline_points_for_attributed_number(
    index: EvidenceIndex,
    metric_id: str,
    matched: EvidencePoint,
    text: str,
    pos: int,
    labels: list[tuple[int, int, dict[str, Any]]],
    matched_bases: list[EvidencePoint],
) -> list[EvidencePoint]:
    """Baseline evidence for the dimension this number belongs to.

    A sentence can name several dimensions. Use the nearest dimension label
    written before the number. If none is written, keep the matched finding's
    corresponding baseline.
    """
    preceding = [item for item in labels if item[1] <= pos]
    if not preceding:
        return matched_bases
    _, _, dim_values = preceding[-1]
    return [
        p
        for p in index.points
        if p.metric_id == metric_id
        and p.period_label == "baseline"
        and p.value is not None
        and p.dimensions
        and _dim_values_equal(p.dim_values, dim_values)
    ]


def _baseline_numbers_in_corresponding_evidence(
    statement: str,
    *,
    metric_id: str,
    index: EvidenceIndex,
    matched: EvidencePoint,
) -> bool:
    bases = _baseline_points_for_finding(index, metric_id, matched)
    months: set[int] = set()
    for p in index.points:
        if p.period_label != "baseline":
            continue
        d = _parse_ymd(p.time_start)
        if d is not None:
            months.add(d.month)
    nums = _baseline_attributed_numbers(statement, months)
    if not nums:
        return True
    text = _strip_thousands_separators(statement or "")
    labels = _dimension_labels_in_statement(text, index, metric_id)
    for raw, pos in nums:
        allowed_points = _baseline_points_for_attributed_number(
            index, metric_id, matched, text, pos, labels, bases
        )
        if not allowed_points:
            return False
        allowed = [p.value for p in allowed_points if p.value is not None]
        if not any(_matches_evidence_number(raw, a) for a in allowed):
            return False
    return True


def validate_finding(
    draft: FindingDraft,
    index: EvidenceIndex,
) -> tuple[bool, str, EvidencePoint | None]:
    if not draft.statement or not draft.statement.strip():
        return False, "empty_statement", None
    if not is_allowed_metric(draft.metric_id):
        return False, "metric_not_allowed", None
    if draft.cited_value is None:
        return False, "missing_cited_value", None
    hits = scan_forbidden(draft.statement)
    if hits:
        return False, f"forbidden:{','.join(hits)}", None
    matched = index.find_matching(
        metric_id=draft.metric_id,
        value=float(draft.cited_value),
        time_start=draft.time_start,
        time_end=draft.time_end,
    )
    if matched is None:
        return False, "value_not_in_evidence", None
    # Numbers written in the statement (including baseline figures) must appear in evidence.
    if not _statement_numbers_in_evidence(
        draft.statement, metric_id=draft.metric_id, index=index, matched=matched
    ):
        return False, "statement_value_not_in_evidence", matched
    # A number written as the baseline value must be in the corresponding baseline evidence,
    # not merely equal to the current-period value of the same metric.
    if not _baseline_numbers_in_corresponding_evidence(
        draft.statement, metric_id=draft.metric_id, index=index, matched=matched
    ):
        return False, "statement_value_not_in_evidence", matched
    if draft.relative_change is not None:
        pair = _relative_pair_for_finding(draft, matched, index)
        # Dimensional findings must NOT be checked against overall scalar relative_change.
        if pair and pair.get("relative_change") is not None:
            if not _numbers_close(
                float(draft.relative_change),
                float(pair["relative_change"]),
                rel_tol=1e-3,
                abs_tol=1e-3,
            ):
                return False, "relative_change_mismatch", matched
        elif matched.dimensions:
            # No same-dimension pair available: do not fall back to scalar; skip check.
            pass
        else:
            return False, "relative_change_mismatch", matched
    return True, "ok", matched


def deterministic_findings(index: EvidenceIndex) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for mid in {p.metric_id for p in index.scalars()}:
        pair = index.pair_change(mid)
        if not pair:
            continue
        cur: EvidencePoint = pair["current"]
        base: EvidencePoint = pair["baseline"]
        rel = pair["relative_change"]
        abs_chg = pair["absolute_change"]
        if cur.value is None or base.value is None:
            continue
        direction = "下降" if abs_chg < 0 else ("上升" if abs_chg > 0 else "持平")
        rel_txt = f"{rel * 100:.1f}%" if rel is not None else "N/A"
        fid = f"f_{mid}"
        if fid in seen:
            continue
        seen.add(fid)
        statement = (
            f"{cur.metric_name}在 {cur.time_start}~{cur.time_end} 为 {cur.value}，"
            f"相对基期 {base.time_start}~{base.time_end} 的 {base.value} {direction}"
            f"（相对变化 {rel_txt}）。"
        )
        out.append(
            {
                "finding_id": fid,
                "statement": statement,
                "metric_id": mid,
                "metric_name": cur.metric_name,
                "value": cur.value,
                "baseline_value": base.value,
                "relative_change": rel,
                "time_range": {"start": cur.time_start, "end": cur.time_end},
                "baseline_time_range": {"start": base.time_start, "end": base.time_end},
                "evidence_ids": [cur.evidence_id, base.evidence_id],
                "query_trace_ids": [x for x in [cur.query_trace_id, base.query_trace_id] if x],
                "unit": cur.unit,
            }
        )
    return out
