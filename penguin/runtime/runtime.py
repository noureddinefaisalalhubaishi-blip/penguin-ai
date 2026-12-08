"""The runtime: one object the rest of PENGUIN asks for text.

It holds a backend, refuses to guess when that backend cannot answer, and keeps
the selection in one place so no module above it has to know whether the model
is a null echo, a vendored llama.cpp, or a server reached over HTTP.
"""

from __future__ import annotations

import os
from typing import AsyncIterator

from .base import Completion, CompletionRequest, ModelBackend, RuntimeUnavailable
from .llamacpp import LlamaCppBackend
from .null import NullBackend

RUNTIME_ENV = "PENGUIN_RUNTIME"
DEFAULT_BACKEND = "null"


def _choose(name: str) -> ModelBackend:
    if name == "null":
        return NullBackend()
    if name in {"llamacpp", "llama.cpp"}:
        return LlamaCppBackend()
    raise RuntimeUnavailable(
        f"'{name}' is not a runtime PENGUIN knows; use 'null' or 'llamacpp'"
    )


class LocalModelRuntime:
    """``complete()`` and ``stream()`` over exactly one backend."""

    def __init__(self, backend: ModelBackend | None = None) -> None:
        self.backend: ModelBackend = backend or NullBackend()

    @property
    def name(self) -> str:
        return self.backend.name

    def available(self) -> bool:
        try:
            return bool(self.backend.available())
        except Exception:  # a broken backend reports unavailable, never crashes
            return False

    async def complete(self, request: CompletionRequest) -> Completion:
        if not self.available():
            raise RuntimeUnavailable(
                f"backend '{self.backend.name}' cannot answer right now; "
                "set PENGUIN_RUNTIME=null to keep working offline"
            )
        try:
            return await self.backend.complete(request)
        except RuntimeUnavailable:
            raise
        except Exception as error:  # a failed run is a refusal, not a crash
            raise RuntimeUnavailable(
                f"backend '{self.backend.name}' failed while generating: {error}"
            ) from error

    async def astream(self, request: CompletionRequest) -> AsyncIterator[str]:
        if not self.available():
            raise RuntimeUnavailable(
                f"backend '{self.backend.name}' cannot answer right now; "
                "set PENGUIN_RUNTIME=null to keep working offline"
            )
        try:
            async for piece in self.backend.stream(request):
                yield piece
        except RuntimeUnavailable:
            raise
        except Exception as error:
            raise RuntimeUnavailable(
                f"backend '{self.backend.name}' failed while streaming: {error}"
            ) from error

    def stream(self, request: CompletionRequest) -> AsyncIterator[str]:
        return self.astream(request)

    def health(self) -> dict[str, object]:
        return {
            "runtime": self.backend.name,
            "model": getattr(self.backend, "model_name", None) or getattr(self.backend, "model", "?"),
            "available": self.backend.available(),
        }


def build_runtime() -> LocalModelRuntime:
    """Read ``PENGUIN_RUNTIME`` (default ``null``) and build the runtime.

    An unknown or unavailable choice never falls back silently to something
    else: the runtime is built with the backend that was asked for, and says it
    cannot answer. The fallback the owner asked for is explicit — ``null``.
    """
    choice = os.environ.get(RUNTIME_ENV, DEFAULT_BACKEND).strip().lower()
    return LocalModelRuntime(_choose(choice))


__all__ = ["LocalModelRuntime", "build_runtime", "RUNTIME_ENV", "DEFAULT_BACKEND"]
