"""YAML metric catalog loader."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ecommerce_ops_agent.config import get_settings


@dataclass(frozen=True)
class MetricDef:
    id: str
    name: str
    synonyms: list[str]
    definition: str
    formula: str
    grain: str
    default_filters: list[str]
    time_field: str
    unit: str
    caveats: list[str]
    derived: bool
    views: list[str] = field(default_factory=list)

    def to_prompt_block(self) -> str:
        syn = ", ".join(self.synonyms) if self.synonyms else "-"
        filters = "; ".join(self.default_filters) if self.default_filters else "(none)"
        caves = "; ".join(self.caveats) if self.caveats else "-"
        return (
            f"- id={self.id} name={self.name} synonyms=[{syn}]\n"
            f"  definition={self.definition}\n"
            f"  formula={self.formula} grain={self.grain} unit={self.unit} derived={self.derived}\n"
            f"  time_field={self.time_field} default_filters={filters}\n"
            f"  caveats={caves}"
        )


@dataclass
class MetricCatalog:
    version: str
    default_time_field: str
    currency: str
    metrics: dict[str, MetricDef]
    dimensions: list[dict[str, Any]]
    unsupported_topics: list[dict[str, Any]]
    raw: dict[str, Any]

    def get(self, metric_id: str) -> MetricDef:
        if metric_id not in self.metrics:
            raise KeyError(f"Unknown metric id: {metric_id}")
        return self.metrics[metric_id]

    def find_by_name_or_synonym(self, text: str) -> MetricDef | None:
        t = text.strip().lower()
        for m in self.metrics.values():
            if m.name.lower() == t or m.id.lower() == t:
                return m
            if any(s.lower() == t for s in m.synonyms):
                return m
        return None

    def prompt_catalog(self) -> str:
        return "\n".join(m.to_prompt_block() for m in self.metrics.values())


def _parse_metric(item: dict[str, Any]) -> MetricDef:
    required = [
        "id", "name", "definition", "formula", "grain",
        "time_field", "unit", "derived",
    ]
    missing = [k for k in required if k not in item]
    if missing:
        raise ValueError(f"Metric missing fields {missing}: {item.get('id')}")
    return MetricDef(
        id=str(item["id"]),
        name=str(item["name"]),
        synonyms=list(item.get("synonyms") or []),
        definition=str(item["definition"]),
        formula=str(item["formula"]),
        grain=str(item["grain"]),
        default_filters=list(item.get("default_filters") or []),
        time_field=str(item["time_field"]),
        unit=str(item["unit"]),
        caveats=list(item.get("caveats") or []),
        derived=bool(item["derived"]),
        views=list(item.get("views") or []),
    )


def load_metric_catalog(path: Path | None = None) -> MetricCatalog:
    p = path or get_settings().metrics_path
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("metrics.yaml root must be a mapping")
    metrics_list = data.get("metrics") or []
    metrics: dict[str, MetricDef] = {}
    for item in metrics_list:
        m = _parse_metric(item)
        if m.id in metrics:
            raise ValueError(f"Duplicate metric id: {m.id}")
        metrics[m.id] = m
    return MetricCatalog(
        version=str(data.get("version", "0")),
        default_time_field=str(data.get("default_time_field", "order_purchase_timestamp")),
        currency=str(data.get("currency", "BRL")),
        metrics=metrics,
        dimensions=list(data.get("dimensions") or []),
        unsupported_topics=list(data.get("unsupported_topics") or []),
        raw=data,
    )


def load_forbidden_terms(path: Path | None = None) -> dict[str, Any]:
    p = path or get_settings().forbidden_path
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("forbidden_terms.yaml root must be a mapping")
    return data
