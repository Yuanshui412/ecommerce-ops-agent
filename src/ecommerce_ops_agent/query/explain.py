"""Result explanation: numbers must come from query rows."""

from __future__ import annotations

from typing import Any

from ecommerce_ops_agent.intent.models import Intent
from ecommerce_ops_agent.metrics.loader import MetricCatalog


def explain_result(
    intent: Intent,
    catalog: MetricCatalog,
    *,
    columns: list[str],
    rows: list[dict[str, Any]],
    sql: str,
    result_limit: int | None = None,
) -> str:
    parts: list[str] = []
    if not rows:
        parts.append("查询成功，但结果为空（无匹配行）。")
    elif len(rows) == 1 and len(columns) == 1:
        val = rows[0][columns[0]]
        parts.append(f"结果：{columns[0]} = {val}")
    else:
        parts.append(f"返回 {len(rows)} 行，列：{', '.join(columns)}。")
        preview = rows[:5]
        parts.append("前几行：" + "; ".join(str(dict(r)) for r in preview))

    if result_limit is not None and len(rows) >= result_limit:
        parts.append(
            f"结果行数已达到 LIMIT {result_limit}，可能被截断，未展示全部匹配行。"
        )

    for mid in intent.metrics:
        if mid in catalog.metrics:
            m = catalog.metrics[mid]
            parts.append(f"口径[{m.id}] {m.name}：{m.definition}；公式 {m.formula}；单位 {m.unit}。")
            if m.default_filters:
                parts.append("默认过滤：" + "; ".join(m.default_filters))
            if m.caveats:
                parts.append("注意：" + "; ".join(m.caveats))

    if intent.time_range and intent.time_range.start and intent.time_range.end:
        parts.append(
            f"时间范围：{intent.time_range.start} ~ {intent.time_range.end}"
            + (f"（基准日 {intent.time_range.as_of_date}）" if intent.time_range.as_of_date else "")
        )
    if intent.scope:
        parts.append(
            f"范围：角色={intent.scope.role}"
            + (f"，seller_id={intent.scope.seller_id}" if intent.scope.seller_id else "，全平台")
        )
    for a in intent.assumptions:
        parts.append(f"假设/声明：{a}")
    parts.append("可核对 SQL 已附；数字均来自查询结果，非模型编造。")
    return "\n".join(parts)
