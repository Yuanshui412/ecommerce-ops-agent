"""7.2 In-process structured fetch entry reusing QueryEngine under one analysis_id."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ecommerce_ops_agent.analysis.evidence import EvidenceIndex, build_evidence_from_fetch
from ecommerce_ops_agent.analysis.planner import FetchTask
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import MetricCatalog, load_metric_catalog
from ecommerce_ops_agent.query.engine import QueryEngine, QueryResult


@dataclass
class FetchOutcome:
    task: FetchTask
    result: QueryResult
    analysis_id: str


@dataclass
class AnalysisFetchBundle:
    analysis_id: str
    outcomes: list[FetchOutcome] = field(default_factory=list)
    evidence: EvidenceIndex = field(default_factory=EvidenceIndex)
    query_trace_ids: list[str] = field(default_factory=list)


def task_to_intent(task: FetchTask, *, base: Intent) -> Intent:
    """Map a planned fetch task into a query Intent for the shared query engine."""
    scope = base.scope or Scope(role="ops", seller_id=None)
    assumptions = list(base.assumptions or [])
    assumptions.append(
        f"分析取数任务 {task.task_id}: metric={task.metric_id} period={task.period_label} "
        f"{task.time_range.start}~{task.time_range.end}"
    )
    return Intent(
        route=Route.query,
        metrics=[task.metric_id],
        time_range=task.time_range,
        time_expression=task.time_range.expression,
        compare_with=None,
        dimensions=list(task.dimensions),
        filters=dict(task.filters),
        order_by=[],
        limit=50 if task.dimensions else 1,
        analysis_focus=[],
        assumptions=assumptions,
        scope=scope,
    )


class AnalysisFetcher:
    """Process-local structured fetch; does not expose internal HTTP."""

    def __init__(
        self,
        *,
        catalog: MetricCatalog | None = None,
        llm: LLMClient | None = None,
        settings: Settings | None = None,
        engine: QueryEngine | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.catalog = catalog or load_metric_catalog()
        self.llm = llm or LLMClient(self.settings)
        self.engine = engine or QueryEngine(catalog=self.catalog, llm=self.llm, settings=self.settings)

    def run_task(self, task: FetchTask, *, base_intent: Intent, analysis_id: str, question: str) -> FetchOutcome:
        q_intent = task_to_intent(task, base=base_intent)
        # Tag question so traces remain attributable to the analysis ask.
        # Explicitly restate the planned window so SQL generation sees the task time
        # (still gated later: mismatched SQL does not enter evidence).
        start = task.time_range.start or "?"
        end = task.time_range.end or "?"
        tagged = (
            f"[analysis:{analysis_id}/{task.task_id}] "
            f"统计区间必须是 {start} 至 {end}（含两端）。原问：{question}"
        )
        result = self.engine.run(q_intent, question=tagged)
        return FetchOutcome(task=task, result=result, analysis_id=analysis_id)

    def run_all(
        self,
        tasks: list[FetchTask],
        *,
        base_intent: Intent,
        analysis_id: str,
        question: str,
    ) -> AnalysisFetchBundle:
        bundle = AnalysisFetchBundle(analysis_id=analysis_id)
        for task in tasks:
            outcome = self.run_task(task, base_intent=base_intent, analysis_id=analysis_id, question=question)
            bundle.outcomes.append(outcome)
            if outcome.result.trace_id:
                bundle.query_trace_ids.append(outcome.result.trace_id)
            points = build_evidence_from_fetch(
                task=task,
                catalog=self.catalog,
                trace_id=outcome.result.trace_id,
                status=outcome.result.status,
                rows=outcome.result.rows,
                sql=outcome.result.sql,
            )
            bundle.evidence.add_many(points)
        return bundle
