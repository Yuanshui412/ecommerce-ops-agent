"""Outer agent loop.

- stub: deterministic tool calls for unit tests. pi_started is always False.
- pi: Python starts Pi via JSONL RPC, verifies the business-tool whitelist.
  When AGENT_LOOP_PROMPT_MODEL is true, sends the user question via RPC prompt
  and waits for agent_settled; Pi selects tools over localhost HTTP.
  Default (no model prompt): Python executes the route tool and labels
  Default AGENT_LOOP_PROMPT_MODEL=true: RPC prompt to Pi for tool selection. Set false for Python route fallback (labeled python_route_not_pi_model). Never returns a bare pi_ready.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from ecommerce_ops_agent.agent_loop.constants import (
    BUSINESS_TOOLS,
    BUILTIN_PI_TOOLS,
    OUTER_TOOL_CALL_LIMIT,
    OTHER_TOOL_MAX_RETRIES,
    RECOVERABLE_ERROR_KINDS,
    TOOL_ANALYZE_OPS,
    TOOL_GENERATE_OPS_REPORT,
    TOOL_LOOKUP_METRIC_CATALOG,
    TOOL_QUERY_METRICS,
)
from ecommerce_ops_agent.agent_loop.tool_calls import make_tool_call_record
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError, assert_whitelisted, dispatch_tool
from ecommerce_ops_agent.agent_loop.turn import TurnBinding, end_turn
from ecommerce_ops_agent.config import Settings, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route


@dataclass
class LoopState:
    turn: TurnBinding
    intent: Intent
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    outer_tool_calls: int = 0
    stop_reason: str | None = None
    pi_started: bool = False
    result: dict[str, Any] = field(default_factory=dict)
    pi_command: list[str] | None = None
    pi_active_tools: list[str] | None = None


def exposed_tools_for_model() -> list[str]:
    return list(BUSINESS_TOOLS)


def builtins_blocked() -> list[str]:
    return list(BUILTIN_PI_TOOLS)


def _route_default_tool(route: Route) -> str:
    if route == Route.query:
        return TOOL_QUERY_METRICS
    if route == Route.analyze:
        return TOOL_ANALYZE_OPS
    if route == Route.report:
        return TOOL_GENERATE_OPS_REPORT
    raise ToolExecutionError(f"route {route} must not start agent loop", error_kind="bad_parameters")


def _should_retry(error_kind: str | None, retries_so_far: int) -> bool:
    if error_kind in RECOVERABLE_ERROR_KINDS and retries_so_far < OTHER_TOOL_MAX_RETRIES:
        return True
    return False


def invoke_business_tool(
    state: LoopState,
    tool_name: str,
    params: dict[str, Any] | None = None,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if tool_name in BUILTIN_PI_TOOLS:
        rec = make_tool_call_record(
            seq=state.outer_tool_calls + 1,
            tool_name=tool_name,
            status="rejected",
            role=state.turn.role,
            seller_id=state.turn.seller_id,
            error_kind="privilege_violation",
        )
        state.tool_calls.append(rec)
        state.outer_tool_calls += 1
        raise ToolExecutionError("builtin tools are not callable", error_kind="privilege_violation")

    assert_whitelisted(tool_name)

    if state.outer_tool_calls >= OUTER_TOOL_CALL_LIMIT:
        state.stop_reason = f"outer tool call limit {OUTER_TOOL_CALL_LIMIT} reached before {tool_name}"
        rec = make_tool_call_record(
            seq=state.outer_tool_calls + 1,
            tool_name=tool_name,
            status="stopped",
            role=state.turn.role,
            seller_id=state.turn.seller_id,
            error_kind="tool_limit",
        )
        state.tool_calls.append(rec)
        raise ToolExecutionError(state.stop_reason, error_kind="tool_limit")

    retry_count = 0
    last_err: ToolExecutionError | None = None
    while True:
        try:
            payload = dispatch_tool(
                tool_name,
                state.turn.turn_id,
                params,
                intent=state.intent,
                settings=settings,
            )
            state.outer_tool_calls += 1
            rec = make_tool_call_record(
                seq=state.outer_tool_calls,
                tool_name=tool_name,
                status="ok",
                role=state.turn.role,
                seller_id=state.turn.seller_id,
                retry_count=retry_count,
                related_trace_id=payload.get("trace_id"),
                related_analysis_id=payload.get("analysis_id"),
                related_ticket_ids=[
                    t.get("id") for t in (payload.get("tickets") or []) if isinstance(t, dict)
                ],
            )
            state.tool_calls.append(rec)
            return payload
        except ToolExecutionError as exc:
            last_err = exc
            if _should_retry(exc.error_kind, retry_count):
                retry_count += 1
                continue
            state.outer_tool_calls += 1
            status = "rejected" if exc.error_kind in {"privilege_violation", "bad_parameters"} else "failed"
            rec = make_tool_call_record(
                seq=state.outer_tool_calls,
                tool_name=tool_name,
                status=status,  # type: ignore[arg-type]
                role=state.turn.role,
                seller_id=state.turn.seller_id,
                retry_count=retry_count,
                error_kind=exc.error_kind,
            )
            state.tool_calls.append(rec)
            raise
    raise last_err or ToolExecutionError("tool failed", error_kind="other")


def run_stub_loop(
    turn: TurnBinding,
    intent: Intent,
    *,
    settings: Settings | None = None,
    extra_tool_calls: list[tuple[str, dict[str, Any] | None]] | None = None,
) -> LoopState:
    """Test/dev deterministic loop. Never claims Pi was started."""
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=False)
    planned: list[tuple[str, dict[str, Any] | None]] = list(extra_tool_calls or [])
    if not planned:
        planned.append((_route_default_tool(intent.route), {}))
    try:
        for name, params in planned:
            if state.outer_tool_calls >= OUTER_TOOL_CALL_LIMIT:
                state.stop_reason = (
                    f"outer tool call limit {OUTER_TOOL_CALL_LIMIT} reached; stopped before {name}"
                )
                break
            state.result = invoke_business_tool(state, name, params, settings=settings)
    except ToolExecutionError as exc:
        state.result = {
            "status": "failed",
            "answer": str(exc),
            "fail_stage": "agent_loop",
            "error_kind": exc.error_kind,
        }
        if exc.error_kind == "tool_limit" and not state.stop_reason:
            state.stop_reason = str(exc)
    finally:
        end_turn(turn.turn_id)
    return state


def run_pi_loop(
    turn: TurnBinding,
    intent: Intent,
    *,
    settings: Settings | None = None,
    tools_base: str | None = None,
    tool_driver: object | None = None,
) -> LoopState:
    """Start Pi over RPC, verify whitelist, then run the outer tool loop.

    Paths:
    - tool_driver provided (tests): non-LLM fake/scripted Pi selection (no RPC prompt).
    - default / agent_loop_prompt_model True: send RPC prompt with user question +
      routed intent; wait for agent_settled. Pi calls business tools over localhost
      HTTP. Requires FastAPI listening at agent_tools_base_url when using a live Pi
      process. Unit tests must replace the Pi session with a scripted double so no
      real model is called.
    - agent_loop_prompt_model False: after Pi is up, Python executes the route tool
      and labels tool_selection=python_route_not_pi_model (not Pi model choice).
    """
    from ecommerce_ops_agent.agent_loop.loop_recorder import (
        LoopRecorder,
        prefer_structured_result,
    )
    from ecommerce_ops_agent.agent_loop.pi_rpc import (
        assert_business_tools_only,
        start_pi_rpc,
    )
    from ecommerce_ops_agent.config import REPO_ROOT

    settings = settings or get_settings()
    turn.meta["intent"] = intent
    recorder = LoopRecorder(role=turn.role, seller_id=turn.seller_id)
    turn.meta["loop_recorder"] = recorder
    state = LoopState(turn=turn, intent=intent, pi_started=False)
    turn.meta["loop_state"] = state
    base = tools_base or getattr(settings, "agent_tools_base_url", None) or "http://127.0.0.1:8000"
    session = None
    try:
        session = start_pi_rpc(
            turn_id=turn.turn_id,
            tools_base=base,
            cwd=REPO_ROOT,
        )
        state.pi_started = True
        state.pi_command = list(session.command)
        snap = session.wait_tool_snapshot(timeout_s=20.0)
        assert_business_tools_only(snap)
        state.pi_active_tools = list(snap.active)

        prompt_model = bool(getattr(settings, "agent_loop_prompt_model", False))

        if tool_driver is not None:
            run = getattr(tool_driver, "run", None)
            if not callable(run):
                raise TypeError("tool_driver must provide run(state, settings=...)")
            run(state, settings=settings)
            if state.result is not None:
                state.result["pi_active_tools"] = list(snap.active)
                state.result.setdefault("pi_process_started", True)
                # Sync recorder from in-process invoke counts when driver used invoke_business_tool
                recorder.outer_tool_calls = state.outer_tool_calls
                recorder.tool_calls = list(state.tool_calls)
                if isinstance(state.result, dict) and state.result.get("status") != "failed":
                    recorder.last_structured = dict(state.result)
        elif prompt_model:
            from ecommerce_ops_agent.agent_loop.pi_driver import prompt_real_pi_and_collect

            # Runtime: extension HTTP needs FastAPI listening at tools_base.
            # Do not enable in unit tests (would call a real model).
            prompt_real_pi_and_collect(session, state, timeout_s=180.0)
            if state.result is not None:
                state.result["pi_active_tools"] = list(snap.active)
                state.result["tools_base_url"] = base
                state.result["requires_fastapi_listener"] = True
        else:
            tool_name = _route_default_tool(intent.route)
            tool_params: dict[str, Any] = {}
            if intent.route == Route.report:
                tool_params = {
                    "question": turn.question,
                    "period": intent.time_expression
                    or (intent.time_range.expression if intent.time_range else None),
                }
            try:
                payload = invoke_business_tool(
                    state, tool_name, tool_params, settings=settings
                )
                state.result = prefer_structured_result(payload, pi_prose=None)
                state.result["tool_selection"] = "python_route_not_pi_model"
                state.result["pi_active_tools"] = list(snap.active)
                recorder.tool_selection = "python_route_not_pi_model"
                recorder.last_structured = dict(payload)
                recorder.outer_tool_calls = state.outer_tool_calls
                recorder.tool_calls = list(state.tool_calls)
                state.stop_reason = (
                    "pi_rpc_started_tools_verified; business tool executed by Python "
                    f"from route={intent.route.value} (not selected by a real Pi model; "
                    "enable AGENT_LOOP_PROMPT_MODEL for Pi-chosen tools)"
                )
            except ToolExecutionError as exc:
                state.result = {
                    "status": "failed",
                    "answer": str(exc),
                    "fail_stage": "agent_tool",
                    "error_kind": exc.error_kind,
                    "tool_selection": "python_route_not_pi_model",
                    "pi_active_tools": list(snap.active),
                }
                state.stop_reason = (
                    "pi_rpc_started_tools_verified; business tool failed under Python "
                    f"route dispatch ({exc.error_kind}); not pi_ready"
                )
            except Exception as exc:  # noqa: BLE001
                state.result = {
                    "status": "failed",
                    "answer": str(exc),
                    "fail_stage": "agent_tool",
                    "error_kind": "other",
                    "tool_selection": "python_route_not_pi_model",
                    "pi_active_tools": list(snap.active),
                }
                state.stop_reason = (
                    "pi_rpc_started_tools_verified; business tool raised under Python "
                    f"route dispatch; not pi_ready ({exc})"
                )
    except Exception as exc:  # noqa: BLE001
        state.stop_reason = f"pi_rpc_failed: {exc}"
        state.result = {
            "status": "failed",
            "answer": f"Pi RPC 启动或白名单校验失败：{exc}",
            "fail_stage": "pi_rpc",
        }
    finally:
        if session is not None:
            session.close()
        end_turn(turn.turn_id)
    return state


def run_agent_loop(
    turn: TurnBinding,
    intent: Intent,
    *,
    settings: Settings | None = None,
    backend: Literal["stub", "pi"] | None = None,
    tool_driver: object | None = None,
) -> LoopState:
    settings = settings or get_settings()
    mode = backend or getattr(settings, "agent_loop_backend", None) or "stub"
    if intent.route not in (Route.query, Route.analyze, Route.report):
        return LoopState(
            turn=turn,
            intent=intent,
            pi_started=False,
            result={"status": "failed", "answer": f"route {intent.route.value} must not start Pi"},
            stop_reason="route_forbids_pi",
        )
    if mode == "pi":
        return run_pi_loop(turn, intent, settings=settings, tool_driver=tool_driver)
    return run_stub_loop(turn, intent, settings=settings)


def loop_trace_fields(state: LoopState) -> dict[str, Any]:
    return {
        "turn_id": state.turn.turn_id,
        "pi_started": state.pi_started,
        "outer_tool_calls": state.outer_tool_calls,
        "stop_reason": state.stop_reason,
        "tool_calls": list(state.tool_calls),
    }
