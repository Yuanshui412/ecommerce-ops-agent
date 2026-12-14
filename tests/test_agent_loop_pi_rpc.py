"""Non-LLM: Python really starts Pi over RPC and verifies business-tool whitelist."""

from __future__ import annotations

import pytest

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS, BUILTIN_PI_TOOLS
from ecommerce_ops_agent.agent_loop.pi_cmd import build_pi_rpc_command, resolve_pi_bin
from ecommerce_ops_agent.agent_loop.pi_rpc import assert_business_tools_only, start_pi_rpc
from ecommerce_ops_agent.agent_loop.runner import run_agent_loop, run_stub_loop
from ecommerce_ops_agent.agent_loop.turn import bind_turn, clear_turn
from ecommerce_ops_agent.config import REPO_ROOT, get_settings
from ecommerce_ops_agent.intent.models import Intent, Route, Scope


pytestmark = pytest.mark.skipif(resolve_pi_bin() is None, reason="Pi not installed under tools/")


def test_build_pi_rpc_command_includes_whitelist_flags():
    cmd = build_pi_rpc_command()
    assert "--mode" in cmd and "rpc" in cmd
    assert "--no-builtin-tools" in cmd
    assert "--no-session" in cmd
    assert "--no-mcp" in cmd
    joined = " ".join(cmd)
    for name in BUSINESS_TOOLS:
        assert name in joined
    for b in ("read", "bash", "edit", "write"):
        assert b in joined  # exclude-tools list


def test_start_pi_rpc_handshake_and_tool_whitelist():
    session = start_pi_rpc(turn_id="testturn", cwd=REPO_ROOT)
    try:
        state = session.get_state()
        assert isinstance(state, dict)
        snap = session.wait_tool_snapshot(timeout_s=25.0)
        assert_business_tools_only(snap)
        for b in BUILTIN_PI_TOOLS:
            assert b not in snap.active
        assert set(snap.active) == set(BUSINESS_TOOLS)
    finally:
        session.close()


def test_run_agent_loop_pi_sets_pi_started_true_without_model_prompt(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("AGENT_LOOP_PROMPT_MODEL", "false")
    get_settings.cache_clear()
    turn = bind_turn(role="ops", seller_id=None, question="销售额")
    intent = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="ops", seller_id=None))
    try:
        state = run_agent_loop(turn, intent, backend="pi")
        assert state.pi_started is True
        assert state.pi_command is not None
        assert "--no-builtin-tools" in state.pi_command
        assert state.pi_active_tools is not None
        assert set(state.pi_active_tools) == set(BUSINESS_TOOLS)
        assert state.result.get("status") != "pi_ready"
        assert state.result.get("tool_selection") == "python_route_not_pi_model"
        assert state.stop_reason and (
            "7.3" in state.stop_reason
            or "python" in state.stop_reason.lower()
            or "not pi_ready" in state.stop_reason
        )
        assert "status" in state.result
        assert state.outer_tool_calls >= 1
    finally:
        clear_turn(turn.turn_id)


def test_default_pi_backend_query_returns_business_result_not_pi_ready(monkeypatch):
    """Default backend is pi: query must not stop at pi_ready."""
    monkeypatch.delenv("AGENT_LOOP_BACKEND", raising=False)
    monkeypatch.setenv("AGENT_LOOP_BACKEND", "pi")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("AGENT_LOOP_PROMPT_MODEL", "false")
    get_settings.cache_clear()
    assert get_settings().agent_loop_backend == "pi"

    turn = bind_turn(role="ops", seller_id=None, question="2018年商品销售额")
    intent = Intent(
        route=Route.query,
        metrics=["gmv"],
        scope=Scope(role="ops", seller_id=None),
    )
    try:
        state = run_agent_loop(turn, intent)  # uses settings default = pi
        assert state.pi_started is True
        assert state.result.get("status") != "pi_ready"
        assert state.result.get("tool_selection") == "python_route_not_pi_model"
        # Either ok with columns/rows, or failed with tool/engine status — not handshake-only.
        if state.result.get("status") == "ok":
            assert "columns" in state.result or "rows" in state.result or state.result.get("answer")
        else:
            assert state.result.get("fail_stage") in {"agent_tool", "generate", "validate", "execute", "repair", None} or state.result.get("status") == "failed"
        assert any(c.get("tool_name") == "query_metrics" for c in state.tool_calls)
    finally:
        clear_turn(turn.turn_id)


def test_stub_never_sets_pi_started_true():
    turn = bind_turn(role="ops", seller_id=None, question="口径")
    intent = Intent(route=Route.query, metrics=["gmv"], scope=Scope(role="ops", seller_id=None))
    state = run_stub_loop(turn, intent, extra_tool_calls=[("lookup_metric_catalog", {})])
    assert state.pi_started is False
