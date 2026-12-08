"""The backend that is always there: deterministic, offline, no model file.

PENGUIN must work on a fresh install with no model, no download and no network.
This backend is what makes that true after B-005: the runtime always has
something that answers, and its answers are predictable enough to test against.
It is not a language model, and it never pretends to be one — the reply is
labelled ``[null]`` and the model name says so.
"""

from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from .base import ChatTurn, Completion, CompletionRequest


class NullBackend:
    """Echoes the last user turn. Deterministic, so tests can rely on it."""

    name = "null"
    model = "none"

    def __init__(self, prefix: str = "[null]") -> None:
        self.prefix = prefix

    def available(self) -> bool:
        return True

    def _text(self, request: CompletionRequest) -> str:
        last_user = next(
            (turn.content for turn in reversed(list(request.messages)) if turn.role == "user"),
            "",
        )
        return f"{self.prefix} {last_user}".strip()

    async def complete(self, request: CompletionRequest) -> Completion:
        started = time.perf_counter()
        text = self._text(request)
        return Completion(
            text=text,
            backend=self.name,
            model=self.model,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    async def astream(self, request: CompletionRequest) -> AsyncIterator[str]:
        for word in self._text(request).split(" "):
            await asyncio.sleep(0)
            yield word + " "

    def stream(self, request: CompletionRequest) -> AsyncIterator[str]:
        return self.astream(request)


__all__ = ["NullBackend", "ChatTurn"]
