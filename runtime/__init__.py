"""PENGUIN's own model runtime (B-005).

The repository keeps three layers apart on purpose:

- ``penguin/runtime/`` — original PENGUIN code: the contract, the runtime, the
  bridge, and the *adapter* for llama.cpp (never llama.cpp itself).
- ``vendor/llama.cpp/`` — upstream code, not created yet, to be copied with its
  licence intact once the owner authorises the transfer (D-011).
- ``penguin/model/`` — the existing HTTP transport, unchanged.

The default backend is ``null``: deterministic, offline, always available. A
missing llama.cpp is therefore a smaller capability, never a broken install.
"""

from .base import (
    ChatTurn,
    Completion,
    CompletionRequest,
    ModelBackend,
    RuntimeUnavailable,
)
from .bridge import RuntimeAdapter
from .factory import build_model, selection_report, wants_runtime
from .llamacpp import LlamaCppBackend, llamacpp_available
from .null import NullBackend
from .runtime import DEFAULT_BACKEND, RUNTIME_ENV, LocalModelRuntime, build_runtime
from .status import describe_unavailable, runtime_status

__all__ = [
    "ChatTurn",
    "Completion",
    "CompletionRequest",
    "DEFAULT_BACKEND",
    "LlamaCppBackend",
    "LocalModelRuntime",
    "ModelBackend",
    "NullBackend",
    "RUNTIME_ENV",
    "RuntimeAdapter",
    "RuntimeUnavailable",
    "build_model",
    "build_runtime",
    "describe_unavailable",
    "llamacpp_available",
    "runtime_status",
    "selection_report",
    "wants_runtime",
]
