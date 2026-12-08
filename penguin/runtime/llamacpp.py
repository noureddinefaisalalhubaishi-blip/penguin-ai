"""The optional llama.cpp backend. Nothing here ships llama.cpp itself.

D-011 says the runner will be vendored under ``vendor/llama.cpp/`` with its own
licence intact. That vendoring is a network transfer, and the owner has not
authorised it yet — so this file contains **only the adapter**: it looks for an
already-available llama.cpp Python binding and a model file the owner put on
disk, and refuses clearly when either is missing.

Three rules it keeps:

- it imports ``llama_cpp`` lazily, inside the call, so PENGUIN starts and its
  entire test suite runs on a machine that has never seen llama.cpp;
- it never downloads anything — a missing model is a refusal, not a fetch;
- the generation runs in a thread, so the event loop keeps serving while a
  phone-sized model thinks.
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import AsyncIterator

from .base import Completion, CompletionRequest, RuntimeUnavailable

DEFAULT_MODEL_ENV = "PENGUIN_MODEL_PATH"


class LlamaCppBackend:
    """Runs a GGUF model in-process through the llama.cpp binding, if present."""

    name = "llama.cpp"

    def __init__(
        self,
        model_path: str | None = None,
        *,
        n_ctx: int = 2048,
        n_threads: int | None = None,
    ) -> None:
        self.model_path = model_path or os.environ.get(DEFAULT_MODEL_ENV) or ""
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self._llm = None

    # -- availability -----------------------------------------------------
    def model(self) -> str:  # pragma: no cover - trivial
        return Path(self.model_path).name if self.model_path else "not-configured"

    @property
    def model_name(self) -> str:
        return self.model()

    def binding_present(self) -> bool:
        try:
            import llama_cpp  # noqa: F401
        except Exception:
            return False
        return True

    def available(self) -> bool:
        if not self.model_path:
            return False
        if not Path(self.model_path).is_file():
            return False
        return self.binding_present()

    def _refusal(self) -> str:
        if not self.model_path:
            return (
                "llama.cpp backend is not configured: set PENGUIN_MODEL_PATH to a .gguf file. "
                "Nothing was downloaded."
            )
        if not Path(self.model_path).is_file():
            return f"llama.cpp backend: no model file at '{self.model_path}'. Nothing was downloaded."
        return (
            "llama.cpp backend: the 'llama-cpp-python' binding is not installed in this "
            "environment. PENGUIN keeps working on the null backend."
        )

    # -- generation -------------------------------------------------------
    def _load(self):
        if self._llm is not None:
            return self._llm
        from llama_cpp import Llama  # imported only here, only when asked

        kwargs: dict[str, object] = {"model_path": self.model_path, "n_ctx": self.n_ctx}
        if self.n_threads:
            kwargs["n_threads"] = self.n_threads
        self._llm = Llama(**kwargs)
        return self._llm

    def _generate(self, request: CompletionRequest) -> str:
        llm = self._load()
        messages = [{"role": t.role, "content": t.content} for t in request.messages]
        stop = list(request.stop) or None
        result = llm.create_chat_completion(
            messages=messages,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            stop=stop,
        )
        return str(result["choices"][0]["message"]["content"])

    async def complete(self, request: CompletionRequest) -> Completion:
        if not self.available():
            raise RuntimeUnavailable(self._refusal())
        started = time.perf_counter()
        try:
            text = await asyncio.to_thread(self._generate, request)
        except RuntimeUnavailable:
            raise
        except Exception as error:  # a failed load or run is a refusal, not a crash
            raise RuntimeUnavailable(
                f"llama.cpp backend failed while generating: {error}"
            ) from error
        return Completion(
            text=text,
            backend=self.name,
            model=self.model_name,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    async def astream(self, request: CompletionRequest) -> AsyncIterator[str]:
        # The binding streams too; this keeps the interface identical while the
        # vendored build lands, and stays honest: one piece, the whole answer.
        result = await self.complete(request)
        yield result.text

    def stream(self, request: CompletionRequest) -> AsyncIterator[str]:
        return self.astream(request)


def llamacpp_available(model_path: str | None = None) -> bool:
    """A one-line probe for reports: is a real local model runnable here?"""
    return LlamaCppBackend(model_path).available()


__all__ = ["LlamaCppBackend", "llamacpp_available", "DEFAULT_MODEL_ENV"]
