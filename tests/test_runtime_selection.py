"""Choosing the engine, reporting it honestly, and surviving a broken one.

Three separate claims, tested separately:

- the factory picks ``build_adapter()`` exactly as before unless the owner sets
  ``PENGUIN_RUNTIME=llamacpp``, so no existing behaviour moved;
- ``runtime_status()``/``selection_report()`` distinguish *configured*,
  *available* and *misconfigured* — the distinction the owner asked for;
- a backend that fails to check, to load, or to generate becomes a refusal, and
  never an exception that escapes into a request or into ``/health``.
"""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.runtime import (
    ChatTurn,
    CompletionRequest,
    LocalModelRuntime,
    RuntimeAdapter,
    RuntimeUnavailable,
    build_model,
    runtime_status,
    selection_report,
    wants_runtime,
)
from penguin.runtime.llamacpp import LlamaCppBackend


def request() -> CompletionRequest:
    return CompletionRequest(messages=[ChatTurn("user", "hi")])


def fresh_env(monkeypatch) -> None:
    for name in ("PENGUIN_RUNTIME", "PENGUIN_MODEL", "PENGUIN_MODEL_URL", "PENGUIN_MODEL_PATH"):
        monkeypatch.delenv(name, raising=False)


# -- the factory ----------------------------------------------------------


def test_by_default_the_factory_returns_the_adapter_it_always_did(monkeypatch) -> None:
    fresh_env(monkeypatch)
    assert wants_runtime() is False
    assert build_model().name == "stub"

    monkeypatch.setenv("PENGUIN_MODEL", "local")
    monkeypatch.setenv("PENGUIN_MODEL_URL", "http://127.0.0.1:8080")
    assert build_model().name == "openai-compatible"


def test_asking_for_the_runtime_returns_a_runtime_adapter_when_it_can_answer(monkeypatch) -> None:
    """Configured and available: the runtime serves, through the old contract."""
    from penguin.runtime import NullBackend

    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")

    assert wants_runtime() is True
    adapter = build_model(runtime_factory=lambda: LocalModelRuntime(NullBackend()))
    assert isinstance(adapter, RuntimeAdapter)
    assert adapter.name == "runtime:null"


def test_an_unavailable_runtime_falls_back_visibly(monkeypatch) -> None:
    """Configured but not available: the transport serves, and says why."""
    import penguin.runtime.factory as factory

    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")

    adapter = factory.build_model()

    assert adapter.name == "stub"  # PENGUIN keeps working without the engine
    assert factory.LAST_FALLBACK is not None
    assert "cannot answer" in factory.LAST_FALLBACK
    report = factory.selection_report()
    assert report["mode"] == "runtime"      # what was asked for
    assert report["state"] == "unavailable"  # what is true
    assert report["serving"] == "transport"  # what is actually answering
    assert report["fallback_reason"] == factory.LAST_FALLBACK


def test_the_factory_uses_the_runtime_it_is_given(monkeypatch) -> None:
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    sentinel = LocalModelRuntime()

    assert build_model(runtime_factory=lambda: sentinel).runtime is sentinel


def test_an_unknown_runtime_name_does_not_break_the_factory(monkeypatch) -> None:
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "gpt-in-the-cloud")

    assert wants_runtime() is False
    assert build_model().name == "stub"


# -- the report -----------------------------------------------------------


def test_the_report_separates_configured_from_available(monkeypatch) -> None:
    fresh_env(monkeypatch)
    report = runtime_status()
    assert report["configured"] == "null"
    assert report["available"] is True
    assert report["state"] == "available"
    assert report["mode" if "mode" in report else "offline_ok"] is True

    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    report = runtime_status()
    assert report["configured"] == "llamacpp"
    assert report["available"] is False
    assert report["state"] == "unavailable"
    assert "PENGUIN_MODEL_PATH" in report["reason"]


def test_an_unknown_engine_is_reported_as_misconfigured(monkeypatch) -> None:
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "magic")

    report = selection_report()
    assert report["state"] == "misconfigured"
    assert report["available"] is False
    assert "magic" in report["reason"]
    assert report["mode"] == "transport"


def test_the_report_survives_a_backend_that_raises_while_checking() -> None:
    class Exploding:
        name = "exploding"
        model = "?"

        def available(self) -> bool:
            raise RuntimeError("driver gone")

        async def complete(self, request):  # pragma: no cover
            raise AssertionError("must not be called")

    runtime = LocalModelRuntime(Exploding())  # type: ignore[arg-type]
    assert runtime.available() is False

    async def run() -> None:
        with pytest.raises(RuntimeUnavailable):
            await runtime.complete(request())

    asyncio.run(run())


# -- failures become refusals --------------------------------------------


def test_a_load_failure_is_a_refusal(tmp_path: Path, monkeypatch) -> None:
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"stand-in")

    class FailingLlama:
        def __init__(self, **kwargs) -> None:
            raise OSError("cannot map model into memory")

    module = types.ModuleType("llama_cpp")
    module.Llama = FailingLlama  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "llama_cpp", module)

    backend = LlamaCppBackend(str(model))
    assert backend.available() is True  # the file and the binding are there

    async def run() -> None:
        with pytest.raises(RuntimeUnavailable) as refused:
            await backend.complete(request())
        assert "failed while generating" in str(refused.value)

    asyncio.run(run())


def test_a_generation_failure_is_a_refusal(tmp_path: Path, monkeypatch) -> None:
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"stand-in")

    class ExplodingLlama:
        def __init__(self, **kwargs) -> None:
            pass

        def create_chat_completion(self, **kwargs):
            raise RuntimeError("context overflow")

    module = types.ModuleType("llama_cpp")
    module.Llama = ExplodingLlama  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "llama_cpp", module)

    backend = LlamaCppBackend(str(model))

    async def run() -> None:
        with pytest.raises(RuntimeUnavailable) as refused:
            await backend.complete(request())
        assert "context overflow" in str(refused.value)

    asyncio.run(run())


def test_an_unknown_engine_still_raises_when_a_runtime_is_built(monkeypatch) -> None:
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "magic")
    from penguin.runtime import build_runtime

    with pytest.raises(RuntimeUnavailable):
        build_runtime()


# -- the API reports it without changing its old shape -------------------


def test_models_reports_the_runtime_and_keeps_its_old_keys(settings, monkeypatch) -> None:
    fresh_env(monkeypatch)
    token = settings.api_token()
    response = TestClient(create_app(settings)).get(
        "/api/v1/models", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    body = response.json()
    assert {"adapter", "endpoint", "hardware", "runtime"} <= set(body)
    assert body["runtime"]["configured"] == "null"
    assert body["runtime"]["state"] == "available"


def test_health_details_reports_the_runtime_and_keeps_its_old_keys(settings, monkeypatch) -> None:
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    token = settings.api_token()
    response = TestClient(create_app(settings)).get(
        "/api/v1/health/details", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    body = response.json()
    assert {"status", "database", "settings", "runtime"} <= set(body)
    assert body["runtime"]["configured"] == "llamacpp"
    assert body["runtime"]["state"] == "unavailable"
    assert token not in response.text


def test_liveness_health_keeps_exactly_its_old_shape(settings, monkeypatch) -> None:
    """The unauthenticated route must not start reporting configuration."""
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    body = TestClient(create_app(settings)).get("/api/v1/health").json()

    assert set(body) == {"status", "service", "version", "time"}


def test_the_api_still_answers_when_the_runtime_cannot(settings, monkeypatch) -> None:
    """Configured engine, absent engine: the API starts and models still reports."""
    fresh_env(monkeypatch)
    monkeypatch.setenv("PENGUIN_RUNTIME", "llamacpp")
    token = settings.api_token()
    response = TestClient(create_app(settings)).get(
        "/api/v1/models", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["adapter"]["available"] is True          # the stub still answers
    assert body["runtime"]["state"] == "unavailable"
    assert body["runtime"]["serving"] == "transport"
