"""Eval run metadata: model, metric catalog version, prompt versions, time."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ecommerce_ops_agent.config import Settings, get_settings

ROOT = Path(__file__).resolve().parents[2]


def load_prompt_versions(path: Path | None = None) -> dict[str, Any]:
    p = path or (ROOT / "config" / "prompt_versions.yaml")
    if not p.exists():
        return {"version": None, "prompts": {}}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_yaml_version(rel: str) -> str | None:
    p = ROOT / rel
    if not p.exists():
        return None
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return data.get("version")


def build_eval_metadata(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    prompts = load_prompt_versions()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timezone_note": "generated_at is UTC; report Hong Kong time as UTC+8",
        "model_name": settings.llm_model,
        "llm_api_base": settings.llm_api_base,
        "metric_catalog_version": load_yaml_version("config/metrics.yaml"),
        "forbidden_terms_version": load_yaml_version("config/forbidden_terms.yaml"),
        "prompt_versions": prompts.get("prompts") or {},
        "prompt_bundle_version": prompts.get("version"),
        "as_of_date_default": settings.as_of_date,
    }
