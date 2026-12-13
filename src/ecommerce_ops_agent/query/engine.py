"""Query engine: generate (retry max 2) → validate → execute → repair (max 2) → explain → trace.

sql_generate retries and validate/execute repair retries are separate budgets.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route
from ecommerce_ops_agent.llm.client import LLMClient, LLMError
from ecommerce_ops_agent.metrics.loader import MetricCatalog, load_metric_catalog
from ecommerce_ops_agent.query.execute import execute_readonly, validate_result
from ecommerce_ops_agent.query.explain import explain_result
from ecommerce_ops_agent.query.sql_gen import generate_sql, repair_sql
from ecommerce_ops_agent.query.sql_validate import ensure_merchant_seller_column, validate_sql
from ecommerce_ops_agent.query.traces import QueryTrace, new_trace_id, save_query_trace

def _classify_llm_error(message: str) -> str:
    """Distinguish API/transport failures from unparseable model content."""
    m = (message or "").lower()
    if m.startswith("llm api error") or "api connection" in m or "timeout" in m:
        return "api_error"
    if "non-json" in m or "json root" in m:
        return "parse_error"
    if "llm_api_key is empty" in m:
        return "config_error"
    return "llm_error"


@dataclass
class QueryResult:
    status: Literal["ok", "failed", "skipped"]
    trace_id: str
    answer: str
    sql: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    fail_stage: str | None = None
    retries: int = 0
    assumptions: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)


class QueryEngine:
    def __init__(
        self,
        *,
        catalog: MetricCatalog | None = None,
        llm: LLMClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.catalog = catalog or load_metric_catalog()
        self.llm = llm or LLMClient(self.settings)

    def run(self, intent: Intent, *, question: str | None = None) -> QueryResult:
        t0 = time.perf_counter()
        trace_id = new_trace_id()
        if intent.route != Route.query:
            return QueryResult(
                status="skipped",
                trace_id=trace_id,
                answer=f"route={intent.route.value} 不走问数引擎",
            )

        role = intent.scope.role if intent.scope else "ops"
        seller_id = intent.scope.seller_id if intent.scope else None
        # generate_retries and repair_retries are separate budgets (each max 2).
        # A failed sql_generate attempt must not consume later validate/execute repairs.
        generate_retries = 0
        repair_retries = 0
        last_sql = ""
        last_errors: list[str] = []
        fail_stage = "sql_generate"

        sql = ""
        while True:
            try:
                sql, _notes = generate_sql(intent, self.catalog, self.llm)
                break
            except LLMError as e:
                err = str(e)
                last_errors = [err]
                if generate_retries >= 2:
                    self._save(
                        trace_id,
                        question,
                        intent,
                        None,
                        {
                            "ok": False,
                            "errors": last_errors,
                            "error_kind": _classify_llm_error(err),
                            "stage": "sql_generate",
                            "generate_retries": generate_retries,
                            "repair_retries": repair_retries,
                        },
                        generate_retries,
                        "failed",
                        "sql_generate",
                        t0,
                        None,
                    )
                    return QueryResult(
                        status="failed",
                        trace_id=trace_id,
                        answer=f"无法可靠回答：SQL 生成失败（{err}）。未返回猜测数字。",
                        fail_stage="sql_generate",
                        retries=generate_retries,
                        assumptions=list(intent.assumptions),
                        validation_errors=last_errors,
                    )
                generate_retries += 1

        while True:
            last_sql = sql
            fail_stage = "sql_validate"
            v = validate_sql(
                sql,
                role=role,
                seller_id=seller_id,
                default_limit=self.settings.sql_default_limit,
            )
            if not v.ok:
                last_errors = v.errors
                if repair_retries >= 2:
                    break
                repair_retries += 1
                try:
                    sql, _ = repair_sql(
                        intent,
                        self.catalog,
                        self.llm,
                        previous_sql=sql,
                        error="; ".join(v.errors),
                    )
                    continue
                except LLMError as e:
                    last_errors = [str(e)]
                    break

            assert v.normalized_sql is not None
            run_sql = ensure_merchant_seller_column(
                v.normalized_sql, role=role, seller_id=seller_id
            )
            fail_stage = "execute"
            exe = execute_readonly(run_sql, self.settings)
            # Single-value only when exactly one metric and no breakdown.
            # Multi-metric one-row comparisons (e.g. gmv vs gmv_with_freight) must pass.
            expect_single = (
                len(intent.metrics) == 1 and not intent.dimensions and not intent.order_by
            )
            result_errors = validate_result(
                exe,
                expect_single_value=expect_single,
                role=role,
                seller_id=seller_id,
            )
            if result_errors:
                last_errors = result_errors
                if repair_retries >= 2:
                    fail_stage = "result_validate" if exe.ok else "execute"
                    break
                repair_retries += 1
                try:
                    sql, _ = repair_sql(
                        intent,
                        self.catalog,
                        self.llm,
                        previous_sql=v.normalized_sql,
                        error="; ".join(result_errors),
                    )
                    continue
                except LLMError as e:
                    last_errors = [str(e)]
                    break

            answer = explain_result(
                intent,
                self.catalog,
                columns=exe.columns,
                rows=exe.rows,
                sql=run_sql,
                result_limit=self.settings.sql_default_limit,
            )
            preview = {"columns": exe.columns, "rows": exe.rows[:20]}
            self._save(
                trace_id,
                question,
                intent,
                run_sql,
                {
                    "ok": True,
                    "tables": v.tables,
                    "generate_retries": generate_retries,
                    "repair_retries": repair_retries,
                },
                repair_retries,
                "ok",
                None,
                t0,
                preview,
            )
            return QueryResult(
                status="ok",
                trace_id=trace_id,
                answer=answer,
                sql=run_sql,
                columns=exe.columns,
                rows=exe.rows,
                retries=repair_retries,
                assumptions=list(intent.assumptions),
            )

        self._save(
            trace_id,
            question,
            intent,
            last_sql,
            {
                "ok": False,
                "errors": last_errors,
                "generate_retries": generate_retries,
                "repair_retries": repair_retries,
            },
            repair_retries,
            "failed",
            fail_stage,
            t0,
            None,
        )
        return QueryResult(
            status="failed",
            trace_id=trace_id,
            answer=(
                f"无法可靠回答。失败阶段：{fail_stage}；"
                f"错误：{'; '.join(last_errors) or 'unknown'}。未返回猜测数字。"
            ),
            sql=last_sql or None,
            fail_stage=fail_stage,
            retries=repair_retries,
            assumptions=list(intent.assumptions),
            validation_errors=last_errors,
        )

    def _save(
        self,
        trace_id: str,
        question: str | None,
        intent: Intent,
        sql: str | None,
        validation: dict[str, Any] | None,
        retries: int,
        status: str,
        fail_stage: str | None,
        t0: float,
        preview: dict[str, Any] | None,
    ) -> None:
        latency = int((time.perf_counter() - t0) * 1000)
        save_query_trace(
            QueryTrace(
                trace_id=trace_id,
                question=question,
                role=intent.scope.role if intent.scope else None,
                seller_id=intent.scope.seller_id if intent.scope else None,
                intent=intent.model_dump(mode="json"),
                sql=sql,
                validation=validation,
                retries=retries,
                status=status,
                fail_stage=fail_stage,
                latency_ms=latency,
                result_preview=preview,
            ),
            self.settings,
        )
