"""The lifecycle state of a server.

Four states, and a fixed set of moves between them. An operation that the
current state does not allow raises :class:`StateError` with the state and the
operation in the message, so a caller can tell "not started yet" from "already
stopped".
"""

from __future__ import annotations

import threading
from enum import Enum


class ServerState(str, Enum):
    """Where a server is in its life."""

    CREATED = "created"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"


ALLOWED_TRANSITIONS: dict[ServerState, tuple[ServerState, ...]] = {
    ServerState.CREATED: (ServerState.RUNNING, ServerState.STOPPED),
    ServerState.RUNNING: (ServerState.STOPPING,),
    ServerState.STOPPING: (ServerState.STOPPED,),
    ServerState.STOPPED: (),
}


class StateError(RuntimeError):
    """An operation is not allowed in the current state."""

    def __init__(self, state: ServerState, operation: str, message: str | None = None):
        self.state = state
        self.operation = operation
        super().__init__(
            message
            or f"cannot {operation} while the server is {state.value}"
        )


class Lifecycle:
    """A guarded state value with the transitions written down."""

    def __init__(self) -> None:
        self._state = ServerState.CREATED
        self._lock = threading.Lock()

    @property
    def state(self) -> ServerState:
        return self._state

    def can(self, target: ServerState) -> bool:
        """True when the move is allowed from the current state."""
        return target in ALLOWED_TRANSITIONS[self._state]

    def transition(self, target: ServerState) -> ServerState:
        """Move to ``target`` or raise :class:`StateError`."""
        if not isinstance(target, ServerState):
            raise TypeError("target must be a ServerState")
        with self._lock:
            if target not in ALLOWED_TRANSITIONS[self._state]:
                raise StateError(
                    self._state,
                    f"move to {target.value}",
                )
            self._state = target
            return self._state

    def require(self, expected: ServerState, operation: str) -> None:
        """Raise :class:`StateError` unless the state is ``expected``."""
        with self._lock:
            if self._state is not expected:
                raise StateError(self._state, operation)
