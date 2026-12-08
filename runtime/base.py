"""The completion contract for PENGUIN's own model layer (B-005).

Why a second contract: ``penguin/model/adapter.py`` describes *how a server is
talked to over HTTP* (``stream()``, an OpenAI-compatible dialect). That is a
transport, and it is right for a server. It is the wrong shape for a runtime
that holds a model in this process: there is no URL, no token, and a call
returns text rather than a stream of HTTP chunks.

So this module owns the small vocabulary the rest of the runtime shares, and
nothing else: one request type, one result type, one backend interface with a
single ``complete()`` method. Implementations live beside it, and the HTTP
transport keeps its own contract untouched — the bridge in ``bridge.py``
presents a runtime *as* the old adapter, so nothing above it has to change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import AsyncIterator, Protocol, Sequence

ROLES = frozenset({"system", "user", "assistant", "tool"})


class RuntimeUnavailable(RuntimeError):
    """No backend can answer. The message is safe to show the owner."""


@dataclass(frozen=True)
class ChatTurn:
    """One message in the conversation, in the runtime's own vocabulary."""

    role: str
    content: str

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise ValueError(f"'{self.role}' is not a role; use one of {sorted(ROLES)}")


@dataclass(frozen=True)
class CompletionRequest:
    """What to ask for. Defaults are deliberately small and boring."""

    messages: Sequence[ChatTurn]
    max_tokens: int = 512
    temperature: float = 0.2
    stop: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.messages:
            raise ValueError("a completion needs at least one message")
        if self.max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")
        if not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")

    def prompt_turns(self) -> tuple[ChatTurn, ...]:
        return tuple(self.messages)


@dataclass(frozen=True)
class Completion:
    """What came back, and from which backend, so a report can name it."""

    text: str
    backend: str
    model: str
    duration_ms: int = 0

    def as_dict(self) -> dict[str, object]:
        return {
            "text": self.text,
            "backend": self.backend,
            "model": self.model,
            "duration_ms": self.duration_ms,
        }


class ModelBackend(Protocol):
    """A thing that can answer a completion. One method that matters."""

    name: str
    model: str

    def available(self) -> bool:
        """True only when this backend could answer right now."""

    async def complete(self, request: CompletionRequest) -> Completion:
        """Answer once, in full."""

    def stream(self, request: CompletionRequest) -> AsyncIterator[str]:
        """Answer in pieces. The default backend splits its own text."""
