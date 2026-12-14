"""Application settings from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_api_base: str = Field(default="https://api.openai.com/v1", alias="LLM_API_BASE")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.0, alias="LLM_TEMPERATURE")

    database_url: str = Field(default="", alias="DATABASE_URL")
    database_url_readonly: str = Field(default="", alias="DATABASE_URL_READONLY")

    as_of_date: str = Field(default="2018-08-31", alias="AS_OF_DATE")
    sql_statement_timeout_ms: int = Field(default=10000, alias="SQL_STATEMENT_TIMEOUT_MS")
    sql_default_limit: int = Field(default=200, alias="SQL_DEFAULT_LIMIT")
    olist_csv_dir: str = Field(default="data/olist", alias="OLIST_CSV_DIR")

    metric_catalog_path: str = Field(default="config/metrics.yaml", alias="METRIC_CATALOG_PATH")
    forbidden_terms_path: str = Field(default="config/forbidden_terms.yaml", alias="FORBIDDEN_TERMS_PATH")

    # PRD 2.0 agent loop: stub (default, no real Pi model) or pi
    agent_loop_backend: str = Field(default="pi", alias="AGENT_LOOP_BACKEND")
    agent_loop_enabled: bool = Field(default=True, alias="AGENT_LOOP_ENABLED")
    agent_tools_bind_host: str = Field(default="127.0.0.1", alias="AGENT_TOOLS_BIND_HOST")
    agent_tools_base_url: str = Field(default="http://127.0.0.1:8000", alias="AGENT_TOOLS_BASE_URL")
    agent_loop_prompt_model: bool = Field(default=True, alias="AGENT_LOOP_PROMPT_MODEL")

    @property
    def csv_dir(self) -> Path:
        p = Path(self.olist_csv_dir)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def metrics_path(self) -> Path:
        p = Path(self.metric_catalog_path)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def forbidden_path(self) -> Path:
        p = Path(self.forbidden_terms_path)
        return p if p.is_absolute() else REPO_ROOT / p


@lru_cache
def get_settings() -> Settings:
    return Settings()
