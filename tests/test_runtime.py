"""The runtime layer (B-005): one interface, working offline, llama.cpp optional.

What is proven here and what is not, because the difference matters:

- Proven: the runtime answers with no model at all, a missing llama.cpp is a
  specific refusal and nothing else breaks, the llama.cpp adapter passes the
  request through and returns the binding's text, and the bridge yields exactly
  the words the old adapter contract expects.
- NOT proven: real inference. The llama.cpp tests inject a stand-in binding, so
  they prove the wiring, not a token. No model has been run in this environment.

Async tests are driven with ``asyncio.run`` on purpose: the project has no
``pytest-asyncio``, and adding a test dependency for this is not warranted.
"""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import pytest

from penguin.model.adapter import ChatMessage, StubModelAdapter, build_adapter
from penguin.runtime import (
    ChatTurn,
    CompletionRequest,
    LlamaCppBackend,
    LocalModelRuntime,
    NullBackend,
    RuntimeAdapter,
    RuntimeUnavailable,
    build_runtime,
    llamacpp_available,
)


def request(*turns: ChatTurn) -> CompletionRequest:
    return CompletionRequest(messages=list(turns) or [ChatTurn("user", "مرحبا")])


def test_a_request_needs_a_message_and_a_known_role() -> None:
    with pytest.raises(ValueError):
        CompletionRequest(messages=[])
    with pytest.raises(ValueError):
        ChatTurn(role="wizard", content="hi")
    with pytest.raises(ValueError):
        CompletionRequest(messages=[ChatTurn("user", "hi")], max_tokens=0)
    with pytest.raises(ValueError):
        CompletionRequest(messages=[ChatTurn("user", "hi")], temperature=3.0)


def test_the_null_backend_answers_offline_and_deterministically() -> None:
    async def run() -> None:
        runtime = LocalModelRuntime(NullBackend())
        first = await runtime.complete(request(ChatTurn("user", "ahoy")))
        second = await runtime.complete(request(ChatTurn("user", "ahoy")))
        assert first.text == second.text == "[null] ahoy"
        assert first.backend == "null"
        assert runtime.health() == {"runtime": "null", "model": "none", "available": True}
        assert set(first.as_dict()) == {"text", "backend", "model", "duration_ms"}

    asyncio.run(run())


def test_the_null_backend_streams_its_whole_text() -> None:
    async def run() -> None:
        runtime = LocalModelRuntime(NullBackend())
        pieces = [piece async for piece in runtime.astream(request(ChatTurn("user", "a b c")))]
        assert "".join(pieces).rstrip() == "[null] a b c"

    asyncio.run(run())


def test_a_backend_that_cannot_answer_is_refused_not_guessed() -> None:
    class Missing:
        name = "missing"
        model = "gone"

        def available(self) -> bool:
            return False

        async def complete(self, request):  # pragma: no cover - must not be called
            raise AssertionError("a backend that is unavailable must not be called")

    async def run() -> None:
        runtime = LocalModelRuntime(Missing())  # type: ignore[arg-type]
        with pytest.raises(RuntimeUnavailable) as refused:
            await runtime.complete(request())
        assert "PENGUIN_RUNTIME=null" in str(refused.value)

    asyncio.run(run())


def test_build_runtime_defaults_to_null_and_honours_the_environment(monkeypatch) -> None:
    monkeypatch.delenv("PENGUIN_RUNTIME", raising=False)
    assert build_runtime().name == "null"

    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    assert build_runtime().name == "llama.cpp"

    monkeypatch.setenv("PENGUIN_RUNTIME", "gpt-in-the-cloud")
    with pytest.raises(RuntimeUnavailable):
        build_runtime()


def test_without_llamacpp_the_refusal_is_specific_and_fetches_nothing(monkeypatch) -> None:
    monkeypatch.delenv("PENGUIN_MODEL_PATH", raising=False)
    backend = LlamaCppBackend()

    assert backend.available() is False
    assert llamacpp_available() is False
    with pytest.raises(RuntimeUnavailable) as refused:
        asyncio.run(backend.complete(request()))
    assert "PENGUIN_MODEL_PATH" in str(refused.value)
    assert "Nothing was downloaded" in str(refused.value)


def test_a_configured_model_file_without_the_binding_still_refuses(
    tmp_path: Path, monkeypatch
) -> None:
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"not a real model")
    monkeypatch.setitem(sys.modules, "llama_cpp", None)  # makes the import fail
    backend = LlamaCppBackend(str(model))

    assert backend.available() is False
    assert "llama-cpp-python" in backend._refusal()


def test_the_llamacpp_adapter_passes_the_request_and_returns_its_text(
    tmp_path: Path, monkeypatch
) -> None:
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"stand-in")
    seen: dict[str, object] = {}

    class FakeLlama:
        def __init__(self, **kwargs) -> None:
            seen["kwargs"] = kwargs

        def create_chat_completion(self, **kwargs):
            seen["call"] = kwargs
            return {"choices": [{"message": {"content": "أهلاً من النموذج"}}]}

    module = types.ModuleType("llama_cpp")
    module.Llama = FakeLlama  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "llama_cpp", module)

    backend = LlamaCppBackend(str(model), n_ctx=1024, n_threads=2)
    assert backend.available() is True

    async def run():
        return await backend.complete(
            CompletionRequest(
                messages=[ChatTurn("user", "hi")], max_tokens=8, temperature=0.0, stop=("</s>",)
            )
        )

    result = asyncio.run(run())
    assert result.text == "أهلاً من النموذج"
    assert result.backend == "llama.cpp" and result.model == "tiny.gguf"
    assert seen["kwargs"] == {"model_path": str(model), "n_ctx": 1024, "n_threads": 2}
    assert seen["call"] == {
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 8,
        "temperature": 0.0,
        "stop": ["</s>"],
    }


def test_the_bridge_streams_exactly_what_the_old_contract_expects() -> None:
    messages = [ChatMessage("system", "be brief"), ChatMessage("user", "hello there")]

    async def collect(adapter) -> list[str]:
        return [piece async for piece in adapter.stream(messages)]

    expected = asyncio.run(collect(StubModelAdapter(prefix="[null]")))
    bridged = asyncio.run(collect(RuntimeAdapter(LocalModelRuntime(NullBackend()))))

    assert bridged == expected
    assert "".join(bridged) == "[null] hello there "


def test_the_bridge_reports_the_keys_the_api_already_reads() -> None:
    health = asyncio.run(RuntimeAdapter(LocalModelRuntime(NullBackend())).health())

    assert health["adapter"] == "runtime:null"
    assert health["available"] is True
    assert health["model"] == "none"
    assert set(health) >= {"adapter", "available", "model"}


def test_the_existing_transport_is_untouched(monkeypatch) -> None:
    """The runtime is an addition: PENGUIN_MODEL and PENGUIN_MODEL_URL behave as before."""
    monkeypatch.delenv("PENGUIN_MODEL", raising=False)
    assert build_adapter().name == "stub"

    monkeypatch.setenv("PENGUIN_MODEL", "local")
    monkeypatch.setenv("PENGUIN_MODEL_URL", "http://127.0.0.1:8080")
    assert build_adapter().name == "openai-compatible"

    monkeypatch.setenv("PENGUIN_MODEL_URL", "http://example.com:8080")
    monkeypatch.delenv("PENGUIN_ALLOW_REMOTE_MODEL", raising=False)
    assert build_adapter().name == "stub"  # a remote host is still refused
