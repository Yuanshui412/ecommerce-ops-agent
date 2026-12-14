"""JSONL RPC client for Pi (--mode rpc). Framing: one JSON object per LF line."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ecommerce_ops_agent.agent_loop.constants import BUSINESS_TOOLS, BUILTIN_PI_TOOLS
from ecommerce_ops_agent.agent_loop.pi_cmd import build_pi_rpc_command, resolve_pi_bin


class PiRpcError(RuntimeError):
    pass


@dataclass
class PiToolSnapshot:
    active: list[str]
    all_names: list[str]
    source: str


@dataclass
class PiRpcSession:
    """Owns a Pi subprocess. Use prompt_and_wait_settled() to send a user prompt; unit tests must not enable a real model."""

    proc: subprocess.Popen[bytes]
    command: list[str]
    snapshot_path: Path
    _stdout_buf: list[dict[str, Any]] = field(default_factory=list)
    _raw_lines: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _reader_stop: threading.Event = field(default_factory=threading.Event)
    _reader: threading.Thread | None = None
    stderr_tail: str = ""

    def _start_reader(self) -> None:
        assert self.proc.stdout is not None

        def _run() -> None:
            assert self.proc.stdout is not None
            while not self._reader_stop.is_set():
                line = self.proc.stdout.readline()
                if not line:
                    if self.proc.poll() is not None:
                        break
                    time.sleep(0.01)
                    continue
                text = line.decode("utf-8", errors="replace").rstrip("\r\n")
                with self._lock:
                    self._raw_lines.append(text)
                    try:
                        obj = json.loads(text)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict):
                        self._stdout_buf.append(obj)

        self._reader = threading.Thread(target=_run, name="pi-rpc-stdout", daemon=True)
        self._reader.start()

    def send(self, payload: dict[str, Any]) -> None:
        if self.proc.stdin is None:
            raise PiRpcError("Pi stdin closed")
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def request(self, payload: dict[str, Any], *, timeout_s: float = 20.0) -> dict[str, Any]:
        req_id = payload.get("id") or uuid.uuid4().hex
        payload = {**payload, "id": req_id}
        self.send(payload)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            with self._lock:
                for i, obj in enumerate(self._stdout_buf):
                    if obj.get("id") == req_id and obj.get("type") == "response":
                        self._stdout_buf.pop(i)
                        return obj
            if self.proc.poll() is not None:
                raise PiRpcError(f"Pi exited early code={self.proc.returncode}")
            time.sleep(0.02)
        raise PiRpcError(f"timeout waiting for response id={req_id}")

    def get_state(self, *, timeout_s: float = 20.0) -> dict[str, Any]:
        resp = self.request({"type": "get_state"}, timeout_s=timeout_s)
        if not resp.get("success"):
            raise PiRpcError(f"get_state failed: {resp}")
        data = resp.get("data")
        return data if isinstance(data, dict) else {}

    def wait_tool_snapshot(self, *, timeout_s: float = 15.0) -> PiToolSnapshot:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self.snapshot_path.exists():
                raw = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
                active = [str(x) for x in (raw.get("active") or [])]
                all_names = [str(x) for x in (raw.get("all") or raw.get("all_names") or [])]
                return PiToolSnapshot(active=active, all_names=all_names, source=str(self.snapshot_path))
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        raise PiRpcError(f"tool snapshot not written at {self.snapshot_path}")


    def wait_event(
        self,
        *,
        predicate: Callable[[dict[str, Any]], bool] | None = None,
        timeout_s: float = 60.0,
    ) -> dict[str, Any]:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            with self._lock:
                for i, obj in enumerate(self._stdout_buf):
                    if obj.get("type") == "response":
                        continue
                    if predicate is None or predicate(obj):
                        self._stdout_buf.pop(i)
                        return obj
            if self.proc.poll() is not None:
                raise PiRpcError(f"Pi exited while waiting for event code={self.proc.returncode}")
            time.sleep(0.02)
        raise PiRpcError("timeout waiting for Pi event")

    def prompt_and_wait_settled(
        self,
        message: str,
        *,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        timeout_s: float = 180.0,
    ) -> dict[str, Any]:
        """Send prompt; wait until agent_settled (prompt accept != finished)."""
        req_id = uuid.uuid4().hex
        self.send({"id": req_id, "type": "prompt", "message": message})
        # Wait for command response
        deadline = time.time() + min(30.0, timeout_s)
        accepted: dict[str, Any] | None = None
        while time.time() < deadline:
            with self._lock:
                for i, obj in enumerate(self._stdout_buf):
                    if obj.get("id") == req_id and obj.get("type") == "response":
                        accepted = self._stdout_buf.pop(i)
                        break
            if accepted is not None:
                break
            if self.proc.poll() is not None:
                raise PiRpcError("Pi exited before prompt response")
            time.sleep(0.02)
        if accepted is None:
            raise PiRpcError("timeout waiting for prompt response")
        if not accepted.get("success"):
            raise PiRpcError(f"prompt rejected: {accepted}")
        data = accepted.get("data") if isinstance(accepted.get("data"), dict) else {}
        if data.get("disposition") == "handled":
            return {"accepted": accepted, "settled": True, "disposition": "handled"}

        settle_deadline = time.time() + timeout_s
        while time.time() < settle_deadline:
            with self._lock:
                pending = list(self._stdout_buf)
                self._stdout_buf.clear()
            for obj in pending:
                if obj.get("type") == "response":
                    # unrelated
                    with self._lock:
                        self._stdout_buf.append(obj)
                    continue
                if on_event:
                    on_event(obj)
                if obj.get("type") == "agent_settled":
                    return {
                        "accepted": accepted,
                        "settled": True,
                        "disposition": data.get("disposition"),
                        "aborted": bool(obj.get("aborted")),
                    }
            if self.proc.poll() is not None:
                raise PiRpcError(f"Pi exited before agent_settled code={self.proc.returncode}")
            time.sleep(0.02)
        raise PiRpcError("timeout waiting for agent_settled")

    def close(self, *, wait_s: float = 5.0) -> None:
        self._reader_stop.set()
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=wait_s)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=3)
        if self._reader and self._reader.is_alive():
            self._reader.join(timeout=1)
        if self.proc.stderr:
            try:
                self.stderr_tail = self.proc.stderr.read().decode("utf-8", errors="replace")[-4000:]
            except Exception:
                pass


def start_pi_rpc(
    *,
    turn_id: str | None = None,
    tools_base: str = "http://127.0.0.1:8000",
    snapshot_path: Path | None = None,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    extension_path: Path | None = None,
) -> PiRpcSession:
    """Start Pi with business-tool-only flags. Does not call a model."""
    if resolve_pi_bin() is None:
        raise PiRpcError("Pi binary not found")
    cmd = build_pi_rpc_command(extension_path=extension_path)
    snap = snapshot_path or Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / f"ecom_ops_pi_tools_{uuid.uuid4().hex}.json"
    if snap.exists():
        snap.unlink()
    merged = os.environ.copy()
    if env:
        merged.update(env)
    merged["PI_OFFLINE"] = merged.get("PI_OFFLINE") or "1"
    merged["ECOM_OPS_TOOLS_BASE"] = tools_base
    if turn_id:
        merged["ECOM_OPS_TURN_ID"] = turn_id
    merged["ECOM_OPS_TOOL_SNAPSHOT_PATH"] = str(snap)

    # On Windows, prefer list args with pi.cmd via shell=False
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(cwd) if cwd else None,
        env=merged,
    )
    session = PiRpcSession(proc=proc, command=cmd, snapshot_path=snap)
    session._start_reader()
    # Handshake: get_state proves RPC JSONL is alive.
    session.get_state(timeout_s=25.0)
    return session


def assert_business_tools_only(snapshot: PiToolSnapshot) -> None:
    active = set(snapshot.active)
    expected = set(BUSINESS_TOOLS)
    missing = expected - active
    extras_builtin = active & set(BUILTIN_PI_TOOLS)
    if missing:
        raise PiRpcError(f"business tools missing from Pi active set: {sorted(missing)}; active={sorted(active)}")
    if extras_builtin:
        raise PiRpcError(f"builtin tools still active in Pi: {sorted(extras_builtin)}")
    # Active set should be exactly the four business tools (no approve/write_db etc.)
    unexpected = active - expected
    if unexpected:
        raise PiRpcError(f"unexpected active tools: {sorted(unexpected)}")
