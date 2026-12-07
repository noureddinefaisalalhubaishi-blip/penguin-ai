"""The model endpoint: local by default, and a remote one never used silently."""

import httpx
import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.model import build_adapter
from penguin.model.endpoint import EndpointRefused, classify, check


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setenv("PENGUIN_MODEL", "local")
    monkeypatch.delenv("PENGUIN_ALLOW_REMOTE_MODEL", raising=False)
    return monkeypatch


def test_loopback_is_local():
    for url in (
        "http://127.0.0.1:11434/v1",
        "http://localhost:8080/v1",
        "http://127.0.0.2:1234/v1",
        "http://[::1]:8000/v1",
    ):
        assert classify(url) == "local"
        assert check(url) == url


def test_anything_else_is_remote():
    for url in ("https://api.example.com/v1", "http://192.168.1.9:11434/v1"):
        assert classify(url) == "remote"
        with pytest.raises(EndpointRefused):
            check(url)


def test_a_non_url_is_refused():
    assert classify("not a url") == "invalid"
    with pytest.raises(EndpointRefused):
        check("not a url")


def test_the_default_endpoint_is_on_this_machine(env):
    env.delenv("PENGUIN_MODEL_URL", raising=False)
    assert build_adapter().name == "openai-compatible"


def test_a_remote_endpoint_falls_back_to_the_stub(env):
    from penguin.model import adapter

    env.setenv("PENGUIN_MODEL_URL", "https://api.example.com/v1")
    built = build_adapter()
    assert built.name == "stub"
    assert adapter.LAST_REFUSAL
    assert "PENGUIN_ALLOW_REMOTE_MODEL" in adapter.LAST_REFUSAL


def test_a_remote_endpoint_is_used_only_with_the_owners_explicit_setting(env):
    env.setenv("PENGUIN_MODEL_URL", "https://api.example.com/v1")
    env.setenv("PENGUIN_ALLOW_REMOTE_MODEL", "1")
    from penguin.model import adapter

    assert build_adapter().name == "openai-compatible"
    assert adapter.LAST_REFUSAL is None


def test_a_remote_endpoint_never_sends_a_conversation(settings, env):
    """The whole point: a refused endpoint must not touch the network."""
    env.setenv("PENGUIN_MODEL_URL", "https://api.example.com/v1")

    calls = []

    def forbidden(*args, **kwargs):
        calls.append(args)
        raise AssertionError("a refused endpoint opened a connection")

    env.setattr(httpx, "AsyncClient", forbidden)
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    with client.stream(
        "POST", "/api/v1/chat", json={"message": "my private question"}, headers=headers
    ) as response:
        body = "".join(response.iter_text())
    assert "token" in body
    assert calls == []


def test_the_models_route_says_where_the_endpoint_is(settings, env):
    env.setenv("PENGUIN_MODEL_URL", "https://api.example.com/v1")
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    body = client.get("/api/v1/models", headers=headers).json()
    assert body["endpoint"]["kind"] == "remote"
    assert body["endpoint"]["refused_because"]
