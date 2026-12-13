"""In-process session store for FR-15 multi-turn intent reuse.

Process restart clears all sessions. Only the latest reusable intent is kept
(not a full chat history product).
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import Any

from ecommerce_ops_agent.intent.models import Intent, Scope


def scopes_equal(a: Scope | None, b: Scope | None) -> bool:
    if a is None or b is None:
        return False
    return a.role == b.role and a.seller_id == b.seller_id


@dataclass
class SessionState:
    """bound_scope is set on first successful write; last_intent is serializable."""

    bound_scope: Scope
    last_intent: dict[str, Any]


class SessionStore:
    """Process-local dict keyed by session_id. Restart loses state."""

    def __init__(self) -> None:
        self._data: dict[str, SessionState] = {}
        self._lock = Lock()

    def get(self, session_id: str) -> SessionState | None:
        if not session_id:
            return None
        with self._lock:
            return self._data.get(session_id)

    def put(
        self,
        session_id: str,
        *,
        bound_scope: Scope,
        last_intent: Intent | dict[str, Any],
    ) -> SessionState:
        if not session_id:
            raise ValueError("session_id is required")
        payload = (
            last_intent.model_dump(mode="json")
            if isinstance(last_intent, Intent)
            else dict(last_intent)
        )
        payload.pop("scope", None)
        state = SessionState(bound_scope=bound_scope.model_copy(deep=True), last_intent=payload)
        with self._lock:
            self._data[session_id] = state
        return state

    def clear(self, session_id: str) -> None:
        if not session_id:
            return
        with self._lock:
            self._data.pop(session_id, None)

    def clear_all(self) -> None:
        with self._lock:
            self._data.clear()

    def get_reusable_intent(
        self,
        session_id: str | None,
        current_scope: Scope,
    ) -> Intent | None:
        """Return last_intent only when session exists and bound_scope matches.

        On scope mismatch: discard old intent so a later put with the new scope
        starts fresh. Caller treats this as single-turn (no merge).
        """
        if not session_id:
            return None
        state = self.get(session_id)
        if state is None:
            return None
        if not scopes_equal(state.bound_scope, current_scope):
            self.clear(session_id)
            return None
        try:
            data = dict(state.last_intent)
            data.pop("scope", None)
            intent = Intent.model_validate(data)
            intent.scope = current_scope.model_copy(deep=True)
            return intent
        except Exception:
            self.clear(session_id)
            return None


_DEFAULT_STORE = SessionStore()


def get_session_store() -> SessionStore:
    return _DEFAULT_STORE


def reset_session_store_for_tests() -> SessionStore:
    """Clear and return the default store (tests only)."""
    _DEFAULT_STORE.clear_all()
    return _DEFAULT_STORE
