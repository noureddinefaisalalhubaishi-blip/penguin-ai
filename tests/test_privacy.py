"""Privacy and custody: export, delete, erase, audit — and no silent deletion."""

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.privacy import DataCustodian, EraseRequiresConfirmation
from penguin.privacy.data import ERASE_CONFIRMATION
from penguin.security import AuditLog
from penguin.storage import Database


@pytest.fixture()
def db(tmp_path):
    database = Database(tmp_path / "penguin.db")
    yield database
    database.close()


@pytest.fixture()
def custodian(db):
    return DataCustodian(db, AuditLog(db))


def add_conversation(db, text="hello"):
    from penguin.memory import ConversationRepository

    repo = ConversationRepository(db)
    conversation_id = repo.create(title=text)
    repo.append(conversation_id, "user", text)
    repo.append(conversation_id, "assistant", "reply")
    return conversation_id


def test_export_contains_everything_the_owner_owns(db, custodian):
    add_conversation(db, "my private note")
    export = custodian.export()
    assert export["format"] == "penguin-ai.export.v1"
    assert len(export["conversations"]) == 1
    assert len(export["messages"]) == 2
    assert "my private note" in str(export["messages"])


def test_export_is_itself_audited(db, custodian):
    custodian.export()
    assert any(e.action == "data.export" for e in AuditLog(db).recent())


def test_deleting_one_conversation_removes_its_messages(db, custodian):
    conversation_id = add_conversation(db)
    assert custodian.delete_conversation(conversation_id) is True
    assert custodian.inventory()["message"] == 0
    assert custodian.delete_conversation(conversation_id) is False


def test_erase_refuses_without_the_exact_confirmation(db, custodian):
    add_conversation(db)
    with pytest.raises(EraseRequiresConfirmation):
        custodian.erase("yes please")
    assert custodian.inventory()["message"] == 2


def test_erase_removes_everything_with_the_exact_confirmation(db, custodian):
    add_conversation(db)
    counts = custodian.erase(ERASE_CONFIRMATION)
    assert counts["message"] == 2
    assert custodian.inventory()["message"] == 0
    assert custodian.inventory()["conversation"] == 0


def test_the_audit_log_never_stores_message_bodies(db, custodian):
    add_conversation(db, "a very private sentence")
    AuditLog(db).record("chat.turn", subject="conv", detail="adapter=stub")
    export = custodian.export()
    audit_text = str(export["audit"])
    assert "a very private sentence" not in audit_text


def test_the_privacy_route_reports_what_is_stored(settings):
    client = TestClient(create_app(settings))
    token = settings.api_token()
    body = client.get(
        "/api/v1/privacy", headers={"Authorization": f"Bearer {token}"}
    ).json()
    assert body["storage"]["local_only"] is True
    assert body["stored"]["message"] == 0
    assert body["erase_confirmation_phrase"] == ERASE_CONFIRMATION
    assert body["outbound_network"]["model_adapter"] == "stub"


def test_export_and_erase_through_the_api(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    client.post("/api/v1/chat", headers=headers, json={"message": "secret text"})
    export = client.get("/api/v1/data/export", headers=headers).json()
    assert "secret text" in str(export["messages"])
    refused = client.post("/api/v1/data/erase", headers=headers, json={"confirmation": "nope"})
    assert refused.status_code == 400
    erased = client.post(
        "/api/v1/data/erase", headers=headers, json={"confirmation": ERASE_CONFIRMATION}
    )
    assert erased.status_code == 200
    # the user turn and its reply were both stored, and both are gone
    assert erased.json()["erased"]["message"] == 2


def test_deleting_a_conversation_through_the_api(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    created = client.post("/api/v1/conversations", headers=headers, json={"title": "t"}).json()
    deleted = client.delete(f"/api/v1/conversations/{created['id']}", headers=headers)
    assert deleted.status_code == 200
    again = client.delete(f"/api/v1/conversations/{created['id']}", headers=headers)
    assert again.status_code == 404
