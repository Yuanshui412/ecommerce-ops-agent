"""Per-turn outer-loop tool call accounting (shared by in-process and HTTP paths)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ecommerce_ops_agent.agent_loop.constants import OUTER_TOOL_CALL_LIMIT, TOOL_LABELS
from ecommerce_ops_agent.agent_loop.tool_calls import make_tool_call_record
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError


@dataclass
class LoopRecorder:
    role: str | None
    seller_id: str | None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    outer_tool_calls: int = 0
    stop_reason: str | None = None
    last_structured: dict[str, Any] | None = None
    structured_by_tool: list[dict[str, Any]] = field(default_factory=list)
    tool_selection: str | None = None  # "pi_model" | "python_route_not_pi_model" | "fake_pi_driver"
    preserve_final_result: bool = False  # sticky failure (e.g. report tool) must not be overwritten
    failed_tool_name: str | None = None

    def at_limit(self) -> bool:
        return self.outer_tool_calls >= OUTER_TOOL_CALL_LIMIT

    def begin_outer_call(self, tool_name: str) -> int:
        if self.at_limit():
            self.stop_reason = (
                f"outer tool call limit {OUTER_TOOL_CALL_LIMIT} reached before {tool_name}"
            )
            self.tool_calls.append(
                make_tool_call_record(
                    seq=self.outer_tool_calls + 1,
                    tool_name=tool_name,
                    status="stopped",
                    role=self.role,
                    seller_id=self.seller_id,
                    error_kind="tool_limit",
                )
            )
            raise ToolExecutionError(self.stop_reason, error_kind="tool_limit", http_status=429)
        return self.outer_tool_calls + 1

    def finish_ok(
        self,
        tool_name: str,
        payload: dict[str, Any],
        *,
        retry_count: int = 0,
    ) -> None:
        self.outer_tool_calls += 1
        self.tool_calls.append(
            make_tool_call_record(
                seq=self.outer_tool_calls,
                tool_name=tool_name,
                status="ok",
                role=self.role,
                seller_id=self.seller_id,
                retry_count=retry_count,
                related_trace_id=payload.get("trace_id"),
                related_analysis_id=payload.get("analysis_id"),
                related_ticket_ids=[
                    t.get("id") for t in (payload.get("tickets") or []) if isinstance(t, dict)
                ],
            )
        )
        # Later tools (e.g. query_metrics after a failed report) must not replace the
        # terminal failed structured result for the turn.
        if self.preserve_final_result and self.failed_tool_name and tool_name != self.failed_tool_name:
            self.structured_by_tool.append({"tool_name": tool_name, "payload": dict(payload), "ignored_for_final": True})
            return
        self.last_structured = dict(payload)
        self.structured_by_tool.append({"tool_name": tool_name, "payload": dict(payload)})

    def finish_error(
        self,
        tool_name: str,
        *,
        status: str,
        error_kind: str | None,
        retry_count: int = 0,
        message: str | None = None,
    ) -> None:
        self.outer_tool_calls += 1
        self.tool_calls.append(
            make_tool_call_record(
                seq=self.outer_tool_calls,
                tool_name=tool_name,
                status=status,  # type: ignore[arg-type]
                role=self.role,
                seller_id=self.seller_id,
                retry_count=retry_count,
                error_kind=error_kind,
            )
        )
        failed_payload = {
            "status": "failed",
            "answer": message or error_kind or "tool failed",
            "fail_stage": "agent_tool",
            "error_kind": error_kind,
            "failed_tool": tool_name,
        }
        # Report tool failure is terminal for the turn's authoritative result.
        if tool_name == "generate_ops_report":
            self.preserve_final_result = True
            self.failed_tool_name = tool_name
            failed_payload["route"] = "report"
        if self.preserve_final_result and self.failed_tool_name and tool_name != self.failed_tool_name:
            # Keep the sticky failed report result; still recorded above in tool_calls.
            return
        self.last_structured = failed_payload


def prefer_structured_result(
    structured: dict[str, Any] | None,
    *,
    pi_prose: str | None = None,
) -> dict[str, Any]:
    """Python structured tool output wins over Pi natural language."""
    if not structured:
        return {
            "status": "failed",
            "answer": pi_prose or "no structured tool result",
            "fail_stage": "agent_loop",
            "pi_prose_ignored_for_truth": False,
        }
    out = dict(structured)
    # Never let Pi prose replace structured answer / numbers / tickets.
    if pi_prose:
        out["pi_prose_ignored_for_truth"] = True
        out["pi_prose_excerpt"] = pi_prose[:200]
        if not out.get("answer") and not out.get("rows") and not out.get("findings"):
            out["answer"] = pi_prose
    else:
        out["pi_prose_ignored_for_truth"] = False
    return out

def build_pi_user_prompt(question: str, intent: Any) -> str:
    """Prompt text handed to Pi: user question + already-routed intent (no secrets)."""
    route = getattr(getattr(intent, "route", None), "value", None) or getattr(intent, "route", "")
    metrics = getattr(intent, "metrics", None) or []
    focus = getattr(intent, "analysis_focus", None) or []
    return (
        "你是电商经营领域 Agent 的外层工具循环。只能调用已注册的业务工具："
        "lookup_metric_catalog、query_metrics、analyze_ops、generate_ops_report。"
        "不要尝试读写文件或执行命令。不要填写 role 或 seller_id。\n"
        f"已识别路由 route={route}。\n"
        f"metrics={list(metrics)}。\n"
        f"analysis_focus={list(focus)}。\n"
        f"用户问题：{question}\n"
        "请选择必要的业务工具完成任务；数字与待审批内容以工具返回为准。"
    )
