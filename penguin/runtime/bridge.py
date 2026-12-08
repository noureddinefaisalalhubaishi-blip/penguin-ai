"""Present the runtime as the adapter PENGUIN already speaks.

``penguin/model/adapter.py`` defines ``ModelAdapter``: ``name``, ``stream()``,
``health()``. Everything above it — chat, planner, the API routes — was written
against that shape. This bridge implements that shape *over the runtime*, so a
local in-process model can be swapped in without touching a line of callers, and
the existing HTTP adapter keeps working untouched beside it.

Compatibility is not a claim here: ``tests/test_runtime.py`` runs the same
conversation through ``StubModelAdapter`` and through the bridge and checks the
streamed words match.
"""

from __future__ import annotations

from typing import AsyncIterator, Sequence

from ..model.adapter import ChatMessage
from .base import ChatTurn, CompletionRequest
from .runtime import LocalModelRuntime


class RuntimeAdapter:
    """An adapter (in the old sense) backed by a runtime (in the new sense)."""

    def __init__(self, runtime: LocalModelRuntime | None = None, *, prefix: str = "runtime") -> None:
        self.runtime = runtime or LocalModelRuntime()
        self.name = f"{prefix}:{self.runtime.name}"

    @staticmethod
    def to_request(messages: Sequence[ChatMessage]) -> CompletionRequest:
        return CompletionRequest(messages=[ChatTurn(role=m.role, content=m.content) for m in messages])

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]:
        async for piece in self.runtime.astream(self.to_request(messages)):
            yield piece

    async def health(self) -> dict[str, object]:
        reported = self.runtime.health()
        return {
            "adapter": self.name,
            "available": reported["available"],
            "model": reported["model"],
            "runtime": reported["runtime"],
        }


__all__ = ["RuntimeAdapter"]
