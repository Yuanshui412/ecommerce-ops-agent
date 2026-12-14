"""Structured intent models. scope is system-filled only."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Route(str, Enum):
    query = "query"
    analyze = "analyze"
    clarify = "clarify"
    unsupported = "unsupported"
    irrelevant = "irrelevant"
    execute_followup = "execute_followup"
    report = "report"


class Scope(BaseModel):
    role: Literal["merchant", "ops"]
    seller_id: str | None = None

    @field_validator("seller_id")
    @classmethod
    def merchant_needs_seller(cls, v: str | None, info: Any) -> str | None:
        # validated at assembly time with role
        return v


class TimeRange(BaseModel):
    start: str | None = None
    end: str | None = None
    expression: str | None = None
    as_of_date: str | None = None
    is_default: bool = False


class ClarifyPayload(BaseModel):
    question: str
    options: list[str] = Field(default_factory=list)


class Intent(BaseModel):
    route: Route
    metrics: list[str] = Field(default_factory=list)
    time_range: TimeRange | None = None
    time_expression: str | None = None
    compare_with: str | dict[str, Any] | None = None
    dimensions: list[str] = Field(default_factory=list)
    filters: dict[str, Any] = Field(default_factory=dict)
    order_by: list[str] = Field(default_factory=list)
    limit: int | None = None
    analysis_focus: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    clarify: ClarifyPayload | None = None
    unsupported_reason: str | None = None
    # System-only: never trust model-provided scope
    scope: Scope | None = None
    raw_model: dict[str, Any] | None = None


class IntentModelOutput(BaseModel):
    """Subset the LLM is allowed to fill. scope is stripped if present."""

    route: Route
    metrics: list[str] = Field(default_factory=list)
    time_expression: str | None = None
    time_start: str | None = None
    time_end: str | None = None
    compare_with: str | dict[str, Any] | None = None
    dimensions: list[str] = Field(default_factory=list)
    filters: dict[str, Any] = Field(default_factory=dict)
    order_by: list[str] = Field(default_factory=list)
    limit: int | None = None
    analysis_focus: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    clarify_question: str | None = None
    clarify_options: list[str] = Field(default_factory=list)
    unsupported_reason: str | None = None
