"""New tables are the owner's data too: exported, counted, and erased."""

from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.privacy.data import ERASE_CONFIRMATION


def test_a_task_goal_is_exported_and_erased(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    goal = "my private plan about the house move"
    client.post("/api/v1/tasks", json={"goal": goal}, headers=headers)
    client.post(
        "/api/v1/tools/approvals",
        json={"tool": "files.write", "arguments": {"path": "a.md", "text": "x"}},
        headers=headers,
    )

    exported = client.get("/api/v1/data/export", headers=headers).json()
    assert [task["goal"] for task in exported["tasks"]] == [goal]
    assert exported["approvals"][0]["tool"] == "files.write"

    inventory = client.get("/api/v1/privacy", headers=headers).json()["stored"]
    assert inventory["task"] == 1
    assert inventory["task_step"] >= 1
    assert inventory["tool_approval"] == 1

    erased = client.post(
        "/api/v1/data/erase", json={"confirmation": ERASE_CONFIRMATION}, headers=headers
    ).json()["erased"]
    assert erased["task"] == 1
    assert erased["tool_approval"] == 1

    after = client.get("/api/v1/privacy", headers=headers).json()["stored"]
    assert after["task"] == 0
    assert after["task_step"] == 0
    assert after["tool_approval"] == 0


def test_erasing_still_requires_the_phrase(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    client.post("/api/v1/tasks", json={"goal": "keep me"}, headers=headers)
    refused = client.post(
        "/api/v1/data/erase", json={"confirmation": "erase"}, headers=headers
    )
    assert refused.status_code == 400
    assert client.get("/api/v1/tasks", headers=headers).json()["tasks"]
