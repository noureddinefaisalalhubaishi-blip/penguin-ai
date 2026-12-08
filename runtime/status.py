"""Three questions about the runtime, kept separate on purpose.

"Which backend did the owner ask for?", "can it answer right now?", and "why
not?" are different things, and collapsing them is how a broken install starts
looking healthy. So this module reports all three, and never calls a backend in
order to look busy:

- ``configured`` — the name from ``PENGUIN_RUNTIME`` (default ``null``);
- ``available`` — what the backend says about itself, guarded, so a backend that
  raises while answering ``available()`` cannot take ``/health`` down with it;
- ``state`` — one word an operator can act on:
  ``available`` | ``unavailable`` | ``misconfigured``.

No model is loaded to produce this. Reading it is free and safe.
"""

from __future__ import annotations

import os
from typing import Any

from .base import RuntimeUnavailable
from .llamacpp import LlamaCppBackend
from .null import NullBackend
from .runtime import DEFAULT_BACKEND, RUNTIME_ENV

KNOWN = {"null", "llamacpp", "llama.cpp"}


def _backend_for(name: str):
    if name == "null":
        return NullBackend()
    return LlamaCppBackend()


def runtime_status() -> dict[str, Any]:
    """What the runtime is configured to be, and whether it can answer."""
    configured = os.environ.get(RUNTIME_ENV, DEFAULT_BACKEND).strip().lower() or DEFAULT_BACKEND
    if configured not in KNOWN:
        return {
            "configured": configured,
            "available": False,
            "state": "misconfigured",
            "reason": f"'{configured}' is not a runtime PENGUIN knows; use 'null' or 'llamacpp'",
            "model": None,
            "offline_ok": True,
        }

    backend = _backend_for(configured)
    reason: str | None = None
    try:
        available = bool(backend.available())
    except Exception as error:  # a backend may not even be able to answer this
        available = False
        reason = f"the backend failed while checking availability: {error}"
    if not available and reason is None:
        reason = getattr(backend, "_refusal", lambda: "")() or "the backend cannot answer right now"

    return {
        "configured": configured,
        "available": available,
        "state": "available" if available else "unavailable",
        "reason": reason,
        "model": getattr(backend, "model_name", None) or getattr(backend, "model", None),
        # PENGUIN keeps answering on the null backend whatever this says.
        "offline_ok": True,
    }


def describe_unavailable(error: Exception) -> dict[str, Any]:
    """The refusal, in the shape the API already returns for failures."""
    if not isinstance(error, RuntimeUnavailable):
        return {"state": "failed", "reason": str(error)}
    return {"state": "unavailable", "reason": str(error)}


__all__ = ["runtime_status", "describe_unavailable", "KNOWN"]
