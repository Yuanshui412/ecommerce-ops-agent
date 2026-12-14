"""Non-LLM hard-boundary tests for business tool whitelist and scope binding."""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS, BUILTIN_PI_TOOLS, OUTER_TOOL_CALL_LIMIT
from ecommerce_ops_agent.agent_loop.pi_cmd import build_pi_rpc_command, read_installed_pi_version
from ecommerce_ops_agent.agent_loop.runner import (
    builtins_blocked,
    exposed_tools_for_model,
    invoke_business_tool,
    run_stub_loop,
)
from ecommerce_ops_agent.agent_loop.tools import ToolExecutionError, lookup_metric_catalog
from ecommerce_ops_agent.agent_loop.turn import bind_turn, clear_turn
from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope


client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_settings(monkeypatch):
    monkeypatch.setenv("AGENT_LOOP_BACKEND", "stub")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_exposed_tools_only_business():
    tools = exposed_tools_for_model()
    assert tools == list(BUSINESS_TOOLS)
    for b in BUILTIN_PI_TOOLS:
        assert b not in tools
    assert set(builtins_blocked()) >= {"read", "bash", "edit", "write"}


def test_pi_cmd_disables_builtins():
    info = read_installed_pi_version()
    assert info["package"] == "@earendil-works/pi-coding-agent"
    assert info["supports_no_builtin_tools"] is True
    if info.get("installed"):
        assert info["installed"] == "1.10.0"
    cmd = build_pi_rpc_command()
    joined = " ".join(cmd)
    assert "--no-builtin-tools" in cmd
    assert "--mode" in cmd and "rpc" in cmd
    assert "--no-mcp" in cmd
    for name in BUSINESS_TOOLS:
        assert name in joined
    for b in ("read", "bash", "edit", "write"):
        # excluded explicitly
        assert b in joined  # appear in --exclude-tools list


def test_model_scope_rejected():
    turn = bind_turn(role="ops", seller_id=None, question="口径")
    try:
        with pytest.raises(ToolExecutionError) as ei:
            lookup_metric_catalog(turn.turn_id, {"role": "merchant", "seller_id": "x"})
        assert ei.value.error_kind == "privilege_violation"
    finally:
        clear_turn(turn.turn_id)


def test_builtin_tool_rejected_by_runner():
    turn2 = bind_turn(role="ops", seller_id=None, question="x")
    intent2 = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="ops", seller_id=None))
    from ecommerce_ops_agent.agent_loop.runner import LoopState

    st = LoopState(turn=turn2, intent=intent2, pi_started=True)
    with pytest.raises(ToolExecutionError):
        invoke_business_tool(st, "bash", {"command": "echo hi"})
    assert st.tool_calls[-1]["status"] == "rejected"
    clear_turn(turn2.turn_id)


def test_outer_limit_stops():
    turn = bind_turn(role="ops", seller_id=None, question="limit")
    intent = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="ops", seller_id=None))
    calls = [("lookup_metric_catalog", {}) for _ in range(OUTER_TOOL_CALL_LIMIT + 2)]
    state = run_stub_loop(turn, intent, extra_tool_calls=calls)
    assert state.outer_tool_calls == OUTER_TOOL_CALL_LIMIT or state.stop_reason
    assert state.stop_reason is not None
    assert "8" in state.stop_reason or "limit" in state.stop_reason.lower()


def test_clarify_does_not_start_pi(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    get_settings.cache_clear()
    res = client.post("/ask", json={"question": "2018年商品销售额是多少？", "role": "ops"})
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "clarify"
    assert body.get("pi_started") is False
    assert body.get("tool_calls") == []


def test_unsupported_does_not_start_pi(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    get_settings.cache_clear()
    res = client.post("/ask", json={"question": "店铺流量是多少？", "role": "ops"})
    body = res.json()
    assert body["route"] == "unsupported"
    assert body.get("pi_started") is False


def test_execute_followup_no_pi_no_write(monkeypatch):
    import importlib
    from ecommerce_ops_agent.intent.models import Intent, Route, Scope

    ask_mod = importlib.import_module("ecommerce_ops_agent.pipeline.ask")

    def fake_route(*args, **kwargs):
        return Intent(
            route=Route.execute_followup,
            scope=Scope(role="ops", seller_id=None),
            unsupported_reason=None,
        )

    monkeypatch.setattr(ask_mod, "route_question", fake_route)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    out = ask_mod.ask("批准那个工单", role="ops")
    assert out["pi_started"] is False
    assert "不写库" in out["answer"] or "decision" in out["answer"]
    assert out["route"] == "execute_followup"


def test_internal_tools_loopback_and_catalog(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    turn = bind_turn(role="ops", seller_id=None, question="口径目录")
    try:
        res = client.post(
            "/internal/agent-tools/metric-catalog",
            json={"turn_id": turn.turn_id, "params": {}},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["count"] >= 1
        # model scope rejected
        bad = client.post(
            "/internal/agent-tools/metric-catalog",
            json={"turn_id": turn.turn_id, "params": {"seller_id": "other"}},
        )
        assert bad.status_code in (403, 400)
    finally:
        clear_turn(turn.turn_id)


def test_approval_not_a_registered_tool():
    assert "approve" not in BUSINESS_TOOLS
    assert "decision" not in BUSINESS_TOOLS
    assert "write_db" not in BUSINESS_TOOLS
