"""Model adapters: the only way the system reaches a language model.

Every adapter streams text and nothing else. The rest of PENGUIN AI never sees
an HTTP client, an API key or a provider's error format, which is what makes the
model replaceable without touching the core.

Three adapters exist:

- ``StubModelAdapter``: deterministic text, no model, no network. Tests and a
  fresh install use it, so the whole request path is provable on a machine that
  cannot host a model.
- ``OpenAICompatibleAdapter``: any server speaking the local chat-completions
  dialect over SSE — llama.cpp's server, Ollama, LM Studio. No account needed.
- ``build_adapter``: picks one from configuration, never silently falling back
  to a remote commercial API; a non-loopback URL is refused unless the owner
  allows it explicitly.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import AsyncIterator, Protocol, Sequence

from penguin.model.endpoint import EndpointRefused, classify, check

DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"

# The last endpoint that was refused, so the API can say why it fell back to the
# stub instead of quietly using something else.
LAST_REFUSAL: str | None = None


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str


class ModelAdapter(Protocol):
    """The contract. Implementations stream assistant text."""

    name: str

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]:
        ...

    async def health(self) -> dict[str, object]:
        ...


class StubModelAdapter:
    """A model that never loads one: deterministic, offline, for tests."""

    name = "stub"

    def __init__(self, prefix: str = "[stub]") -> None:
        self.prefix = prefix

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]:
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"), ""
        )
        reply = f"{self.prefix} {last_user}".strip()
        for word in reply.split(" "):
            yield word + " "

    async def health(self) -> dict[str, object]:
        return {"adapter": self.name, "available": True, "model": "stub"}


class OpenAICompatibleAdapter:
    """llama.cpp server, Ollama or LM Studio — all speak this dialect."""

    name = "openai-compatible"

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        model: str = "local-model",
        api_key: str | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        # A local server usually needs no key. If one is supplied it is read
        # from the environment by build_adapter and never logged.
        self._api_key = api_key
        self.timeout_s = timeout_s

    def _headers(self) -> dict[str, str]:
        headers = {"content-type": "application/json", "accept": "text/event-stream"}
        if self._api_key:
            headers["authorization"] = f"Bearer {self._api_key}"
        return headers

    async def health(self) -> dict[str, object]:
        import httpx

        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{self.base_url}/models", headers=self._headers())
            return {
                "adapter": self.name,
                "available": response.status_code == 200,
                "status": response.status_code,
                "base_url": self.base_url,
                "model": self.model,
            }
        except Exception as error:  # noqa: BLE001 - any failure is "not reachable"
            return {
                "adapter": self.name,
                "available": False,
                "reason": type(error).__name__,
                "base_url": self.base_url,
                "model": self.model,
            }

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]:
        import httpx

        payload = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", "replace")[:200]
                    raise ModelRuntimeError(
                        f"Model server answered {response.status_code}: {body}"
                    )
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        parsed = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = parsed.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        yield piece


class ModelRuntimeError(RuntimeError):
    """The local runtime failed. The message is safe to show to the owner."""


def build_adapter() -> ModelAdapter:
    """Pick an adapter from the environment. Never a remote commercial API.

    ``PENGUIN_MODEL=stub`` (default) keeps a fresh install working with no
    model. ``PENGUIN_MODEL=local`` with ``PENGUIN_MODEL_URL`` and
    ``PENGUIN_MODEL_NAME`` points at a local server.

    A URL that is not on this machine is refused unless the owner sets
    ``PENGUIN_ALLOW_REMOTE_MODEL=1``: the refusal returns the stub adapter and
    is kept in ``LAST_REFUSAL``, so nothing is sent anywhere by accident.
    """
    global LAST_REFUSAL
    LAST_REFUSAL = None
    choice = os.environ.get("PENGUIN_MODEL", "stub").strip().lower()
    if choice not in {"local", "openai-compatible", "llama.cpp", "ollama", "lmstudio"}:
        return StubModelAdapter()
    url = os.environ.get("PENGUIN_MODEL_URL", DEFAULT_BASE_URL)
    try:
        checked = check(url)
    except EndpointRefused as error:
        LAST_REFUSAL = str(error)
        return StubModelAdapter()
    return OpenAICompatibleAdapter(
        base_url=checked,
        model=os.environ.get("PENGUIN_MODEL_NAME", "local-model"),
        api_key=os.environ.get("PENGUIN_MODEL_KEY") or None,
    )


def endpoint_report() -> dict[str, object]:
    """What the configured endpoint is, and whether it is allowed."""
    url = os.environ.get("PENGUIN_MODEL_URL", DEFAULT_BASE_URL)
    return {
        "url": url,
        "kind": classify(url),
        "allowed": LAST_REFUSAL is None,
        "refused_because": LAST_REFUSAL,
    }
