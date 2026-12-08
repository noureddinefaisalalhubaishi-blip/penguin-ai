"""Choosing the model: the one place that decides, and the only two answers.

Before this, ``build_adapter()`` was the factory, and it still is for everything
it always handled. This adds a second, explicit choice — ``PENGUIN_RUNTIME`` —
and a rule that is easy to state and easy to test:

- ``PENGUIN_RUNTIME`` unset or ``null`` → the existing ``build_adapter()``,
  unchanged, so ``PENGUIN_MODEL``/``PENGUIN_MODEL_URL`` behave exactly as before;
- ``PENGUIN_RUNTIME=llamacpp`` → the in-process runtime, presented through the
  same ``ModelAdapter`` contract by ``RuntimeAdapter``;
- anything else → the existing adapter, and the reason is kept for ``/health``
  rather than raising inside a request.

Nothing here downloads, starts a server or loads a model: it returns an object.
"""

from __future__ import annotations

import os
from typing import Any, Callable

from ..model.adapter import ModelAdapter, build_adapter
from .bridge import RuntimeAdapter
from .runtime import RUNTIME_ENV, LocalModelRuntime, build_runtime
from .status import KNOWN, runtime_status

SELECTION_ENVS = ("PENGUIN_MODEL", "PENGUIN_MODEL_URL", RUNTIME_ENV)

# Why the runtime was chosen and then not used, if that happened. Reported by
# /health so a fallback is visible instead of being mistaken for success.
LAST_FALLBACK: str | None = None


def wants_runtime() -> bool:
    """True only when the owner asked for a runtime other than the default."""
    choice = os.environ.get(RUNTIME_ENV, "null").strip().lower()
    return choice in {"llamacpp", "llama.cpp"}


def build_model(
    *,
    runtime_factory: Callable[[], LocalModelRuntime] | None = None,
    adapter_factory: Callable[[], ModelAdapter] = build_adapter,
) -> ModelAdapter:
    """The adapter the rest of PENGUIN should use, chosen explicitly."""
    global LAST_FALLBACK
    LAST_FALLBACK = None
    if not wants_runtime():
        return adapter_factory()

    runtime_factory = runtime_factory or build_runtime
    runtime = runtime_factory()
    if not runtime.available():
        # The owner asked for the runtime, but it cannot answer here. Falling
        # back keeps PENGUIN usable, and LAST_FALLBACK makes it visible.
        LAST_FALLBACK = (
            f"PENGUIN_RUNTIME={os.environ.get(RUNTIME_ENV, 'null')} was requested but "
            f"'{runtime.name}' cannot answer; serving through the transport instead"
        )
        return adapter_factory()
    return RuntimeAdapter(runtime)


def selection_report() -> dict[str, Any]:
    """One dict for ``/health``: what was chosen, and why it cannot answer."""
    report = runtime_status()
    serving = "runtime" if wants_runtime() and LAST_FALLBACK is None else "transport"
    report["mode"] = "runtime" if wants_runtime() else "transport"
    report["serving"] = serving
    report["fallback_reason"] = LAST_FALLBACK
    return report


__all__ = ["build_model", "wants_runtime", "selection_report", "KNOWN"]
