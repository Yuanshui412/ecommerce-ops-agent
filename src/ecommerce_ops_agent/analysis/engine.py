"""Analysis engine orchestrator (tasks 7.1–7.6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from ecommerce_ops_agent.analysis.fetch import AnalysisFetcher
from ecommerce_ops_agent.analysis.planner import plan_fetch_tasks
from ecommerce_ops_agent.analysis.suggestions import grade_and_materialize_suggestions
from ecommerce_ops_agent.analysis.synthesize import synthesize_findings
from ecommerce_ops_agent.analysis.traces import AnalysisTrace, new_analysis_id, save_analysis_trace
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route
from ecommerce_ops_agent.llm.client import LLMClient
from ecommerce_ops_agent.metrics.loader import MetricCatalog, load_metric_catalog


@dataclass
class AnalysisResult:
    status: Literal["ok", "failed", "unsupported"]
    analysis_id: str
    answer: str
    findings: list[dict[str, Any]] = field(default_factory=list)
    suggestions: list[dict[str, Any]] = field(default_factory=list)
    tickets: list[dict[str, Any]] = field(default_factory=list)
    query_trace_ids: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    blocked_ungrounded: bool = False
    fail_stage: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


class AnalysisEngine:
    def __init__(
        self,
        *,
        catalog: MetricCatalog | None = None,
        llm: LLMClient | None = None,
        settings: Settings | None = None,
        fetcher: AnalysisFetcher | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.catalog = catalog or load_metric_catalog()
        self.llm = llm or LLMClient(self.settings)
        self.fetcher = fetcher or AnalysisFetcher(
            catalog=self.catalog, llm=self.llm, settings=self.settings
        )

    def run(self, intent: Intent, *, question: str) -> AnalysisResult:
        analysis_id = new_analysis_id()
        if intent.route != Route.analyze:
            return AnalysisResult(
                status="failed",
                analysis_id=analysis_id,
                answer=f"route={intent.route.value} 不走分析引擎",
                fail_stage="route",
            )

        tasks, plan_assumptions = plan_fetch_tasks(intent)
        assumptions = list(intent.assumptions or []) + plan_assumptions
        if not tasks:
            result = AnalysisResult(
                status="unsupported",
                analysis_id=analysis_id,
                answer="数据不支持：无法在允许维度内规划取数任务。",
                assumptions=assumptions,
                fail_stage="plan",
                blocked_ungrounded=True,
            )
            self._save(result, question)
            return result

        bundle = self.fetcher.run_all(
            tasks, base_intent=intent, analysis_id=analysis_id, question=question
        )
        ok_fetches = sum(1 for o in bundle.outcomes if o.result.status == "ok")
        if ok_fetches == 0:
            result = AnalysisResult(
                status="failed",
                analysis_id=analysis_id,
                answer="无法可靠回答：分析取数全部失败，未返回猜测原因。",
                query_trace_ids=bundle.query_trace_ids,
                assumptions=assumptions,
                fail_stage="fetch",
            )
            self._save(result, question)
            return result

        synth = synthesize_findings(
            question=question,
            index=bundle.evidence,
            llm=self.llm,
            assumptions=assumptions,
        )
        findings = list(synth.get("findings") or [])
        if not findings:
            result = AnalysisResult(
                status="unsupported",
                analysis_id=analysis_id,
                answer="数据不支持：取数完成但没有通过依据校验的结论（可能命中禁止维度或数值无法对齐）。",
                query_trace_ids=bundle.query_trace_ids,
                assumptions=assumptions,
                blocked_ungrounded=True,
                fail_stage="synthesize",
                meta={"synth": {k: synth.get(k) for k in ("blocked", "synth_source", "retries")}},
            )
            self._save(result, question, findings=[], suggestions=[])
            return result

        role = intent.scope.role if intent.scope else "ops"
        seller_id = intent.scope.seller_id if intent.scope else None
        graded = grade_and_materialize_suggestions(
            question=question,
            findings=findings,
            analysis_id=analysis_id,
            llm=self.llm,
            settings=self.settings,
            role=role,
            seller_id=seller_id,
        )
        suggestions = list(graded.get("suggestions") or [])
        tickets = list(graded.get("tickets") or [])

        answer_lines = [
            "分析结论（均已绑定取数依据）：",
        ]
        for f in findings:
            tr = f.get("time_range") or {}
            answer_lines.append(
                f"- [{f.get('metric_id')}] {f.get('statement')} "
                f"(值={f.get('value')}, 时间={tr.get('start')}~{tr.get('end')})"
            )
        if suggestions:
            answer_lines.append("")
            answer_lines.append("建议：")
            for s in suggestions:
                kind = s.get("kind")
                extra = ""
                if kind == "executable":
                    extra = f" [待审批 ticket_id={s.get('ticket_id')}]"
                answer_lines.append(f"- ({kind}) {s.get('text')}{extra}")

        result = AnalysisResult(
            status="ok",
            analysis_id=analysis_id,
            answer="\n".join(answer_lines),
            findings=findings,
            suggestions=suggestions,
            tickets=tickets,
            query_trace_ids=bundle.query_trace_ids,
            assumptions=assumptions,
            blocked_ungrounded=bool(synth.get("blocked_ungrounded")),
            meta={
                "task_count": len(tasks),
                "ok_fetches": ok_fetches,
                "synth_source": synth.get("synth_source"),
                "suggest_source": graded.get("suggest_source"),
                "blocked_findings": synth.get("blocked") or [],
                "blocked_suggestions": graded.get("blocked_suggestions") or [],
            },
        )
        self._save(result, question)
        return result

    def _save(
        self,
        result: AnalysisResult,
        question: str,
        findings: list[dict[str, Any]] | None = None,
        suggestions: list[dict[str, Any]] | None = None,
    ) -> None:
        save_analysis_trace(
            AnalysisTrace(
                analysis_id=result.analysis_id,
                question=question,
                query_trace_ids=list(result.query_trace_ids),
                findings=list(result.findings if findings is None else findings),
                suggestions=list(result.suggestions if suggestions is None else suggestions),
                blocked_ungrounded=result.blocked_ungrounded,
                status=result.status,
                fail_stage=result.fail_stage,
                extra=dict(result.meta),
            ),
            self.settings,
        )
