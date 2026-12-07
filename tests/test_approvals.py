"""Approvals: bound to one call, single-use, expiring, and never silent.

Each test is an attempt to get past the approval gate: presenting nothing,
presenting the same approval twice, changing an argument after granting it,
pointing it at another scope, or waiting until it expires.
"""

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.security import AuditLog
from penguin.storage import Database
from penguin.tools import ApprovalStore, ToolEngine, default_registry, fingerprint


@pytest.fixture()
def world(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    database = Database(tmp_path / "penguin.db")
    audit = AuditLog(database)
    registry = default_registry(str(root))
    yield registry, root, database, audit
    database.close()


def build(registry, database, audit, ttl=300):
    approvals = ApprovalStore(database, audit, ttl_seconds=ttl)
    return ToolEngine(registry, audit, approvals=approvals), approvals


def grant(approvals, tool, arguments, scope):
    approval = approvals.request(tool, arguments, scope)
    return approvals.grant(approval.id)


def test_a_write_never_runs_without_a_granted_approval(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    result = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert result.status == "refused"
    assert "no approval" in result.reason
    assert not (root / "a.md").exists()


def test_a_pending_approval_is_not_an_approval(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    approvals.request("files.write", {"path": "a.md", "text": "x"}, scope)
    result = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert result.status == "refused"
    assert not (root / "a.md").exists()


def test_a_granted_approval_runs_the_call_once(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    grant(approvals, "files.write", {"path": "a.md", "text": "x"}, scope)
    first = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert first.ok is True
    assert first.approval == "granted"
    assert (root / "a.md").read_text(encoding="utf-8") == "x"


def test_a_used_approval_cannot_be_replayed(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    approval = grant(approvals, "files.write", {"path": "a.md", "text": "x"}, scope)
    assert engine.call("files.write", {"path": "a.md", "text": "x"}).ok is True
    replay = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert replay.status == "refused"
    assert "already used" in replay.reason
    assert approvals.get(approval.id).status == "used"


def test_modified_arguments_do_not_match_the_approval(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    grant(approvals, "files.write", {"path": "a.md", "text": "harmless"}, scope)
    tampered = engine.call("files.write", {"path": "a.md", "text": "something else"})
    assert tampered.status == "refused"
    assert "does not match" in tampered.reason
    assert not (root / "a.md").exists()
    # The genuine call is still honoured, because nothing was consumed.
    assert engine.call("files.write", {"path": "a.md", "text": "harmless"}).ok is True


def test_a_modified_path_does_not_match_either(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    grant(approvals, "files.write", {"path": "a.md", "text": "x"}, scope)
    other = engine.call("files.write", {"path": "b.md", "text": "x"})
    assert other.status == "refused"
    assert not (root / "b.md").exists()


def test_an_approval_does_not_cross_tools(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    grant(approvals, "files.write", {"path": "a.md", "text": "x"}, scope)
    delete = engine.call("files.delete", {"path": "a.md"})
    assert delete.status == "refused"
    assert "no approval" in delete.reason


def test_an_approval_for_another_scope_does_not_match(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    approval = approvals.request("files.write", {"path": "a.md", "text": "x"}, "/elsewhere")
    approvals.grant(approval.id)
    result = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert result.status == "refused"
    assert "does not match" in result.reason


def test_the_fingerprint_is_stable_and_argument_order_independent():
    one = fingerprint("files.write", {"path": "a", "text": "t"}, "/documents")
    two = fingerprint("files.write", {"text": "t", "path": "a"}, "/documents")
    assert one == two
    assert one != fingerprint("files.write", {"path": "a", "text": "T"}, "/documents")


def test_an_expired_approval_is_refused(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit, ttl=0)
    scope = registry.get("files.write").scope
    approval = approvals.request("files.write", {"path": "a.md", "text": "x"}, scope)
    approvals.grant(approval.id)  # already expired, so this is refused too
    result = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert result.status == "refused"
    assert not (root / "a.md").exists()
    assert approvals.get(approval.id).status == "expired"


def test_an_approval_that_expires_after_granting_cannot_be_used(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    approval = grant(approvals, "files.write", {"path": "a.md", "text": "x"}, scope)
    assert approval.status == "granted"
    with database.connection:
        database.connection.execute(
            "UPDATE tool_approval SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (approval.id,),
        )
    result = engine.call("files.write", {"path": "a.md", "text": "x"})
    assert result.status == "refused"
    assert not (root / "a.md").exists()


def test_a_cancelled_approval_is_refused(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    approval = approvals.request("files.write", {"path": "a.md", "text": "x"}, scope)
    assert approvals.cancel(approval.id) is True
    assert approvals.grant(approval.id).status == "cancelled"
    assert engine.call("files.write", {"path": "a.md", "text": "x"}).status == "refused"


def test_purging_marks_only_what_expired(world):
    registry, root, database, audit = world
    engine, approvals = build(registry, database, audit)
    scope = registry.get("files.write").scope
    live = approvals.request("files.write", {"path": "a.md", "text": "x"}, scope)
    old = approvals.request("files.write", {"path": "b.md", "text": "x"}, scope)
    with database.connection:
        database.connection.execute(
            "UPDATE tool_approval SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (old.id,),
        )
    assert approvals.purge_expired() == 1
    assert approvals.get(old.id).status == "expired"
    assert approvals.get(live.id).status == "pending"


def test_a_call_quota_stops_a_loop(world):
    registry, root, database, audit = world
    approvals = ApprovalStore(database, audit)
    engine = ToolEngine(registry, audit, approvals=approvals, max_calls_per_minute=2)
    (root / "n.md").write_text("x", encoding="utf-8")
    assert engine.call("files.read", {"path": "n.md"}).ok is True
    assert engine.call("files.read", {"path": "n.md"}).ok is True
    third = engine.call("files.read", {"path": "n.md"})
    assert third.status == "refused"
    assert "quota" in third.reason


def test_the_api_approval_workflow_end_to_end(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    call = {"tool": "files.write", "arguments": {"path": "report.md", "text": "hello"}}

    pending = client.post("/api/v1/tools/approvals", json=call, headers=headers).json()
    assert pending["approval"]["status"] == "pending"

    refused = client.post("/api/v1/tools/call", json=call, headers=headers).json()
    assert refused["result"]["status"] == "refused"

    approval_id = pending["approval"]["id"]
    granted = client.post(
        f"/api/v1/tools/approvals/{approval_id}/approve", headers=headers
    ).json()
    assert granted["approval"]["status"] == "granted"

    ran = client.post("/api/v1/tools/call", json=call, headers=headers).json()
    assert ran["result"]["status"] == "ok"
    assert ran["result"]["approval"] == "granted"

    again = client.post("/api/v1/tools/call", json=call, headers=headers).json()
    assert again["result"]["status"] == "refused"
    assert "already used" in again["result"]["reason"]


def test_the_api_refuses_to_approve_a_safe_tool(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    response = client.post(
        "/api/v1/tools/approvals",
        json={"tool": "files.read", "arguments": {"path": "a.md"}},
        headers=headers,
    )
    assert response.status_code == 400


def test_the_api_refuses_to_approve_an_unregistered_tool(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    response = client.post(
        "/api/v1/tools/approvals",
        json={"tool": "shell.run", "arguments": {}},
        headers=headers,
    )
    assert response.status_code == 404


def test_the_api_refuses_to_grant_an_unknown_approval(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    response = client.post("/api/v1/tools/approvals/nope/approve", headers=headers)
    assert response.status_code == 404


def test_the_approval_routes_need_the_token(settings):
    client = TestClient(create_app(settings))
    assert client.get("/api/v1/tools/approvals").status_code == 401
    assert client.post("/api/v1/tools/call", json={"tool": "files.read"}).status_code == 401
