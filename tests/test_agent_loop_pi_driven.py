"""Non-LLM tests for Pi-driven outer loop (no real model prompts)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from ecommerce_ops_agent.agent_loop.constants import OUTER_TOOL_CALL_LIMIT, TOOL_QUERY_METRICS
from ecommerce_ops_agent.agent_loop.loop_recorder import (
    LoopRecorder,
    build_pi_user_prompt,
    prefer_structured_result,
)
from ecommerce_ops_agent.agent_loop.pi_driver import (
    FakePiDriver,
    ScriptedPiDriver,
    run_scripted_pi_selection,
)
from ecommerce_ops_agent.agent_loop.pi_rpc import PiToolSnapshot
from ecommerce_ops_agent.agent_loop.runner import (
    LoopState,
    invoke_business_tool,
    run_pi_loop,
)
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError, dispatch_tool
from ecommerce_ops_agent.agent_loop.turn import bind_turn, clear_turn
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope


def _intent(route: Route = Route.query, *, seller_id: str | None = "seller_a") -> Intent:
    return Intent(
        route=route,
        scope=Scope(role="merchant" if seller_id else "ops", seller_id=seller_id),
        metrics=["gmv"],
    )


def _fake_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "status": "ok",
        "answer": "结构化答案：销售额 12345",
        "columns": ["gmv"],
        "rows": [[12345]],
        "trace_id": "tr_test_1",
    }
    base.update(overrides)
    return base


def _whitelist_snap() -> PiToolSnapshot:
    return PiToolSnapshot(
        active=[
            "lookup_metric_catalog",
            "query_metrics",
            "analyze_ops",
            "generate_ops_report",
        ],
        all_names=[
            "lookup_metric_catalog",
            "query_metrics",
            "analyze_ops",
            "generate_ops_report",
        ],
        source="test",
    )


@pytest.fixture(autouse=True)
def _no_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()


def test_prefer_structured_result_ignores_pi_prose_numbers() -> None:
    structured = _fake_payload()
    prose = "（Pi 散文）销售额是 999999，请以此为准。"
    out = prefer_structured_result(structured, pi_prose=prose)
    assert out["answer"] == "结构化答案：销售额 12345"
    assert out["rows"] == [[12345]]
    assert "999999" not in str(out["answer"])
    assert out["pi_prose_ignored_for_truth"] is True


def test_fake_pi_driver_structured_wins_over_prose(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额")
    intent = _intent()
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=False)

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        lambda *a, **k: _fake_payload(),
    )
    driver = FakePiDriver(conflicting_prose="Pi 说答案是 999999")
    driver.run(state)
    assert state.result["tool_selection"] == "fake_pi_driver"
    assert state.result["rows"] == [[12345]]
    assert "999999" not in state.result["answer"]
    assert state.outer_tool_calls == 1
    clear_turn(turn.turn_id)


def test_scripted_rpc_prompt_received_and_settled(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额")
    intent = _intent()
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=False)

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        lambda *a, **k: _fake_payload(),
    )
    session = run_scripted_pi_selection(state)
    assert session.prompts, "Pi double must receive user prompt"
    assert "本月销售额" in session.prompts[0]
    assert state.result["pi_received_prompt"] is True
    assert state.result["rows"] == [[12345]]
    clear_turn(turn.turn_id)


def test_outer_limit_stops_fake_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="q")
    intent = _intent()
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=False)
    calls = {"n": 0}

    def fake_dispatch(tool_name, turn_id, params=None, *, intent=None, settings=None):
        calls["n"] += 1
        return _fake_payload(trace_id=f"t{calls['n']}")

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        fake_dispatch,
    )
    names = [TOOL_QUERY_METRICS] * (OUTER_TOOL_CALL_LIMIT + 1)
    driver = FakePiDriver(tool_names=names, conflicting_prose=None)
    driver.run(state)
    assert state.outer_tool_calls == OUTER_TOOL_CALL_LIMIT
    assert state.stop_reason is not None
    assert f"{OUTER_TOOL_CALL_LIMIT}" in state.stop_reason
    assert calls["n"] == OUTER_TOOL_CALL_LIMIT
    clear_turn(turn.turn_id)


def test_internal_retries_do_not_each_count_as_outer(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="q")
    intent = _intent()
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=False)
    attempts = {"n": 0}

    def flaky(tool_name, turn_id, params=None, *, intent=None, settings=None):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ToolExecutionError("transient", error_kind="timeout")
        return _fake_payload()

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        flaky,
    )
    payload = invoke_business_tool(state, TOOL_QUERY_METRICS, {})
    assert payload["rows"] == [[12345]]
    assert state.outer_tool_calls == 1
    assert state.tool_calls[0]["retry_count"] == 2
    clear_turn(turn.turn_id)


def test_run_pi_loop_with_fake_driver_no_model_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额是多少")
    intent = _intent()
    prompts_sent: list[str] = []

    class FakeSession:
        command = ["node", "pi", "--mode", "rpc"]

        def wait_tool_snapshot(self, *, timeout_s: float = 20.0):
            return _whitelist_snap()

        def prompt_and_wait_settled(self, message, **kwargs):
            prompts_sent.append(message)
            raise AssertionError("FakePiDriver path must not call real prompt")

        def close(self):
            pass

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: FakeSession(),
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        lambda *a, **k: _fake_payload(),
    )
    state = run_pi_loop(turn, intent, settings=get_settings(), tool_driver=FakePiDriver())
    assert state.pi_started is True
    assert state.result["tool_selection"] == "fake_pi_driver"
    assert prompts_sent == []


def test_default_path_hands_prompt_to_pi(monkeypatch: pytest.MonkeyPatch) -> None:
    """Product default: prompt goes to Pi for tool selection (scripted session, no real model)."""
    monkeypatch.delenv("AGENT_LOOP_PROMPT_MODEL", raising=False)
    get_settings.cache_clear()
    assert get_settings().agent_loop_prompt_model is True

    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额是多少")
    intent = _intent()
    prompts: list[str] = []

    class ScriptedLiveSession:
        command = ["node", "pi", "--mode", "rpc"]

        def wait_tool_snapshot(self, *, timeout_s: float = 20.0):
            return _whitelist_snap()

        def prompt_and_wait_settled(self, message, *, on_event=None, timeout_s=180.0):
            prompts.append(message)
            recorder = turn.meta.get("loop_recorder")
            assert recorder is not None
            recorder.begin_outer_call("query_metrics")
            payload = _fake_payload()
            recorder.finish_ok("query_metrics", payload)
            if on_event:
                on_event(
                    {
                        "type": "message_update",
                        "assistantMessageEvent": {
                            "type": "text_delta",
                            "delta": "Pi 散文：销售额是 999999",
                        },
                    }
                )
                on_event({"type": "agent_settled", "aborted": False})
            return {"disposition": "started", "settled": True}

        def close(self):
            pass

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: ScriptedLiveSession(),
    )
    state = run_pi_loop(turn, intent, settings=get_settings())
    assert prompts and "本月销售额是多少" in prompts[0]
    assert state.result["tool_selection"] == "pi_model"
    assert state.result["pi_received_prompt"] is True
    assert state.result["rows"] == [[12345]]
    assert "999999" not in state.result["answer"]
    assert state.result.get("tool_selection") != "python_route_not_pi_model"


def test_explicit_python_route_fallback_when_prompt_model_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENT_LOOP_PROMPT_MODEL", "false")
    get_settings.cache_clear()
    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额")
    intent = _intent()

    class FakeSession:
        command = ["node", "pi", "--mode", "rpc"]

        def wait_tool_snapshot(self, *, timeout_s: float = 20.0):
            return _whitelist_snap()

        def prompt_and_wait_settled(self, *a, **k):
            raise AssertionError("prompt_model=false must not prompt")

        def close(self):
            pass

    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.pi_rpc.start_pi_rpc",
        lambda **kwargs: FakeSession(),
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        lambda *a, **k: _fake_payload(),
    )
    state = run_pi_loop(turn, intent, settings=get_settings())
    assert state.result["tool_selection"] == "python_route_not_pi_model"


def test_http_dispatch_uses_bound_intent_role_seller(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_bound", question="q")
    intent = _intent(seller_id="seller_bound")
    turn.meta["intent"] = intent
    seen: dict[str, Any] = {}

    class FakeQE:
        def __init__(self, **kwargs):
            pass

        def run(self, intent_arg, question=None):
            seen["role"] = intent_arg.scope.role
            seen["seller_id"] = intent_arg.scope.seller_id
            from types import SimpleNamespace

            return SimpleNamespace(
                status="ok",
                answer="ok",
                sql="select 1",
                columns=["gmv"],
                rows=[[1]],
                trace_id="t",
                fail_stage=None,
                retries=0,
                assumptions=None,
            )

    monkeypatch.setattr("ecommerce_ops_agent.agent_loop.tools.QueryEngine", FakeQE)
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.tools.LLMClient",
        lambda settings: MagicMock(),
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.tools.load_metric_catalog",
        lambda: MagicMock(metrics={}),
    )
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.tools.attach_result_shape",
        lambda payload, intent=None: payload,
    )
    out = dispatch_tool(TOOL_QUERY_METRICS, turn.turn_id, {})
    assert out["status"] == "ok"
    assert seen["seller_id"] == "seller_bound"
    clear_turn(turn.turn_id)


def test_loop_recorder_enforces_outer_limit_on_http_path() -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="q")
    recorder = LoopRecorder(role="merchant", seller_id="seller_a")
    turn.meta["loop_recorder"] = recorder
    for i in range(OUTER_TOOL_CALL_LIMIT):
        recorder.begin_outer_call("query_metrics")
        recorder.finish_ok("query_metrics", _fake_payload(trace_id=f"t{i}"))
    with pytest.raises(ToolExecutionError) as ei:
        recorder.begin_outer_call("query_metrics")
    assert ei.value.error_kind == "tool_limit"
    clear_turn(turn.turn_id)


def test_build_pi_user_prompt_includes_question_and_route() -> None:
    intent = _intent()
    text = build_pi_user_prompt("本月销售额是多少", intent)
    assert "本月销售额是多少" in text
    assert "query" in text


def test_scripted_pi_driver_protocol(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = bind_turn(role="merchant", seller_id="seller_a", question="本月销售额")
    intent = _intent()
    turn.meta["intent"] = intent
    state = LoopState(turn=turn, intent=intent, pi_started=True)
    monkeypatch.setattr(
        "ecommerce_ops_agent.agent_loop.runner.dispatch_tool",
        lambda *a, **k: _fake_payload(),
    )
    driver = ScriptedPiDriver()
    driver.run(state)
    assert driver.last_session is not None
    assert driver.last_session.prompts
    clear_turn(turn.turn_id)


def test_prompt_model_flag_default_true() -> None:
    get_settings.cache_clear()
    assert get_settings().agent_loop_prompt_model is True
