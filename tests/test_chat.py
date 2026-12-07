"""Chat, conversations, models and planning, driven by the stub adapter.

No model and no network: the stub keeps the whole path provable on any machine.
"""

import json

from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.model import build_adapter


def auth(settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.api_token()}"}


def client(settings) -> TestClient:
    return TestClient(create_app(settings))


def events(text: str) -> list[dict]:
    parsed = []
    for line in text.splitlines():
        if line.startswith("data:"):
            parsed.append(json.loads(line[5:].strip()))
    return parsed


def test_the_default_adapter_is_the_stub(monkeypatch):
    monkeypatch.delenv("PENGUIN_MODEL", raising=False)
    assert build_adapter().name == "stub"


def test_a_local_adapter_is_selected_from_the_environment(monkeypatch):
    monkeypatch.setenv("PENGUIN_MODEL", "local")
    monkeypatch.setenv("PENGUIN_MODEL_URL", "http://127.0.0.1:11434/v1")
    adapter = build_adapter()
    assert adapter.name == "openai-compatible"
    assert adapter.base_url == "http://127.0.0.1:11434/v1"


def test_chat_creates_a_conversation_and_streams_a_reply(settings):
    c = client(settings)
    response = c.post(
        "/api/v1/chat",
        headers=auth(settings),
        json={"message": "hello penguin"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    conversation_id = response.headers["x-conversation-id"]
    stream = events(response.text)
    assert stream[0]["event"] == "start"
    assert stream[0]["conversation_id"] == conversation_id
    assert [e["event"] for e in stream][-1] == "done"
    text = "".join(e.get("text", "") for e in stream if e["event"] == "token")
    assert "[stub] hello penguin" in text

    stored = c.get(f"/api/v1/conversations/{conversation_id}", headers=auth(settings))
    assert stored.status_code == 200
    messages = stored.json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "hello penguin"
    assert "[stub]" in messages[1]["content"]


def test_a_second_turn_reuses_the_conversation_and_its_history(settings):
    c = client(settings)
    first = c.post("/api/v1/chat", headers=auth(settings), json={"message": "one"})
    conversation_id = first.headers["x-conversation-id"]
    second = c.post(
        "/api/v1/chat",
        headers=auth(settings),
        json={"message": "two", "conversation_id": conversation_id},
    )
    assert second.status_code == 200
    assert second.headers["x-conversation-id"] == conversation_id
    messages = c.get(
        f"/api/v1/conversations/{conversation_id}", headers=auth(settings)
    ).json()["messages"]
    assert [m["content"] for m in messages[:2]] == ["one", "[stub] one "]


def test_chat_refuses_an_unknown_conversation(settings):
    response = client(settings).post(
        "/api/v1/chat",
        headers=auth(settings),
        json={"message": "hi", "conversation_id": "does-not-exist"},
    )
    assert response.status_code == 404


def test_chat_requires_a_token(settings):
    response = client(settings).post("/api/v1/chat", json={"message": "hi"})
    assert response.status_code == 401


def test_an_empty_message_is_rejected(settings):
    response = client(settings).post("/api/v1/chat", headers=auth(settings), json={"message": ""})
    assert response.status_code == 422


def test_conversations_can_be_created_listed_and_read(settings):
    c = client(settings)
    created = c.post("/api/v1/conversations", headers=auth(settings), json={"title": "notes"})
    assert created.status_code == 201
    conversation_id = created.json()["id"]
    listed = c.get("/api/v1/conversations", headers=auth(settings)).json()["conversations"]
    assert [row["id"] for row in listed] == [conversation_id]
    assert listed[0]["title"] == "notes"


def test_models_reports_the_adapter_and_the_measured_hardware(settings):
    body = client(settings).get("/api/v1/models", headers=auth(settings)).json()
    assert body["adapter"]["adapter"] == "stub"
    assert body["adapter"]["available"] is True
    assert body["hardware"]["cpu_count"] >= 1
    assert body["hardware"]["total_ram_gb"] > 0


def test_plan_endpoint_shows_what_would_run(settings):
    c = client(settings)
    body = c.post(
        "/api/v1/plan",
        headers=auth(settings),
        json={"message": "read the notes then summarise them"},
    ).json()
    assert body["plan"]["intent"] == "action"
    assert [s["tool"] for s in body["plan"]["steps"] if s["kind"] == "tool"] == ["files.read"]
    assert body["runnable"] is False
    # files.read is declared and inside scope, so the plan is structurally valid;
    # it still cannot run, and the reason says which tool it is waiting for.
    assert body["verification"]["ok"] is True
    assert "files.read" in body["blocked_reason"]


def test_plan_endpoint_marks_a_plain_question_runnable(settings):
    body = client(settings).post(
        "/api/v1/plan", headers=auth(settings), json={"message": "what is penguin?"}
    ).json()
    assert body["plan"]["intent"] == "question"
    assert body["runnable"] is True


def test_the_plan_is_streamed_before_the_answer(settings):
    """The owner sees what was understood before anything is generated."""
    stream = events(
        client(settings)
        .post("/api/v1/chat", headers=auth(settings), json={"message": "what is penguin?"})
        .text
    )
    assert [e["event"] for e in stream][:2] == ["start", "plan"]
    assert stream[1]["plan"]["intent"] == "question"
    assert stream[1]["verification"]["ok"] is True


def test_the_answer_is_verified_inside_the_stream(settings):
    stream = events(
        client(settings)
        .post("/api/v1/chat", headers=auth(settings), json={"message": "hello there"})
        .text
    )
    checks = [e for e in stream if e["event"] == "verification"]
    assert len(checks) == 1
    assert checks[0]["verification"]["ok"] is True


def test_a_tool_request_is_refused_with_its_reason_instead_of_an_invented_answer(settings):
    c = client(settings)
    response = c.post(
        "/api/v1/chat", headers=auth(settings), json={"message": "delete the old file"}
    )
    stream = events(response.text)
    refused = [e for e in stream if e["event"] == "refused"]
    assert refused, "a plan that cannot run must be refused"
    assert "files.delete" in refused[0]["reason"]
    assert not [e for e in stream if e["event"] == "token"]

    conversation_id = response.headers["x-conversation-id"]
    messages = c.get(
        f"/api/v1/conversations/{conversation_id}", headers=auth(settings)
    ).json()["messages"]
    assert [m["role"] for m in messages] == ["user"]


def test_a_whitespace_only_message_is_rejected(settings):
    response = client(settings).post(
        "/api/v1/chat", headers=auth(settings), json={"message": "   \n  "}
    )
    assert response.status_code == 422


def test_the_second_turn_sees_the_first(settings):
    c = client(settings)
    first = c.post("/api/v1/chat", headers=auth(settings), json={"message": "remember seven"})
    conversation_id = first.headers["x-conversation-id"]
    second = c.post(
        "/api/v1/chat",
        headers=auth(settings),
        json={"message": "what did i say?", "conversation_id": conversation_id},
    )
    assert second.status_code == 200
    messages = c.get(
        f"/api/v1/conversations/{conversation_id}", headers=auth(settings)
    ).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[0]["content"] == "remember seven"
