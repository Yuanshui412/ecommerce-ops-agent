"""Per-turn server-side scope binding. Model cannot set role/seller_id."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class TurnBinding:
    turn_id: str
    role: Literal["merchant", "ops"]
    seller_id: str | None
    question: str
    as_of_date: str | None = None
    session_id: str | None = None
    active: bool = True
    meta: dict[str, Any] = field(default_factory=dict)


_LOCK = threading.Lock()
_TURNS: dict[str, TurnBinding] = {}


def new_turn_id() -> str:
    return uuid.uuid4().hex


def bind_turn(
    *,
    role: Literal["merchant", "ops"],
    seller_id: str | None,
    question: str,
    as_of_date: str | None = None,
    session_id: str | None = None,
    turn_id: str | None = None,
) -> TurnBinding:
    tid = turn_id or new_turn_id()
    binding = TurnBinding(
        turn_id=tid,
        role=role,
        seller_id=seller_id,
        question=question,
        as_of_date=as_of_date,
        session_id=session_id,
        active=True,
    )
    with _LOCK:
        _TURNS[tid] = binding
    return binding


def get_turn(turn_id: str) -> TurnBinding | None:
    with _LOCK:
        return _TURNS.get(turn_id)


def end_turn(turn_id: str) -> None:
    with _LOCK:
        t = _TURNS.get(turn_id)
        if t:
            t.active = False


def clear_turn(turn_id: str) -> None:
    with _LOCK:
        _TURNS.pop(turn_id, None)


def require_active_turn(turn_id: str) -> TurnBinding:
    binding = get_turn(turn_id)
    if binding is None or not binding.active:
        raise TurnRejected("turn_id invalid or ended")
    return binding


class TurnRejected(ValueError):
    """Invalid or ended turn_id, or model attempted to override scope."""


def reject_model_scope(params: dict[str, Any] | None) -> None:
    if not params:
        return
    if "role" in params or "seller_id" in params:
        raise TurnRejected("model must not supply role or seller_id in tool parameters")
