"""Retrieved facts versus assumptions: citation rules, end to end.

The point of this module is the distinction. A system that answers from the
owner's documents and does not say which one it used is worse than one that says
nothing, because the owner cannot check it.
"""

import asyncio
import json
import pathlib

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.core import Orchestrator
from penguin.knowledge import KnowledgeLibrary
from penguin.model import StubModelAdapter
from penguin.reasoning import verify_answer
from penguin.security import AuditLog
from penguin.storage import Database

VOCAB = """
Penguin AI runs entirely on the owner's own machine and needs no vendor.

The planner splits a request into numbered steps before anything is generated.
"""


@pytest.fixture()
def library(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    database = Database(tmp_path / "penguin.db")
    yield KnowledgeLibrary(database, root, AuditLog(database)), root
    database.close()


def stream(orchestrator, request):
    async def collect():
        return [event async for event in orchestrator.stream(request)]

    return asyncio.run(collect())


def test_the_retrieved_sources_are_announced_before_the_answer(library):
    lib, root = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")

    events = stream(Orchestrator(StubModelAdapter(), library=lib), "planner steps")
    kinds = [event["event"] for event in events]
    assert kinds[:3] == ["plan", "sources", "token"]
    assert kinds[-2:] == ["verification", "done"]
    sources = [event for event in events if event["event"] == "sources"][0]["sources"]
    assert sources and sources[0]["citation"] == "notes.md#chunk-0"
    assert "planner" in sources[0]["text"]


def test_an_answer_that_cites_nothing_is_flagged(library):
    lib, root = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")
    events = stream(Orchestrator(StubModelAdapter(), library=lib), "planner steps")
    check = [event for event in events if event["event"] == "verification"][0]["verification"]
    assert check["ok"] is False
    assert any("cites no source" in problem for problem in check["problems"])


def test_a_question_with_no_source_is_answered_plainly(library):
    lib, _ = library
    events = stream(Orchestrator(StubModelAdapter(), library=lib), "zeppelin airship")
    sources = [event for event in events if event["event"] == "sources"][0]["sources"]
    assert sources == []
    check = [event for event in events if event["event"] == "verification"][0]["verification"]
    assert check["ok"] is True


def test_the_context_given_to_the_model_holds_the_source_text(library):
    lib, root = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")
    orchestrator = Orchestrator(StubModelAdapter(), library=lib)
    sources = orchestrator.gather("planner steps")
    context = orchestrator.messages("planner steps", None, sources)
    assert "[S1] notes.md#chunk-0" in context[1].content
    assert "planner" in context[1].content


def test_no_library_means_no_knowledge_message():
    orchestrator = Orchestrator(StubModelAdapter())
    assert [message.role for message in orchestrator.messages("hi")] == ["system", "user"]


def test_verify_answer_accepts_a_cited_answer():
    check = verify_answer("q", "It runs locally [S1].", False, sources=["[S1]"])
    assert check.ok is True


def test_verify_answer_flags_a_document_claim_with_no_source():
    check = verify_answer("q", "The document says it runs locally.", False, sources=[])
    assert check.ok is False
    assert any("nothing was retrieved" in problem for problem in check.problems)


def test_the_chat_route_streams_sources_and_audits_their_use(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    (settings.docs_path / "private.md").write_text(VOCAB, encoding="utf-8")
    client.post("/api/v1/knowledge/import", headers=headers, json={"path": "private.md"})

    response = client.post("/api/v1/chat", headers=headers, json={"message": "planner steps"})
    lines = [
        json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")
    ]
    sources = [line for line in lines if line["event"] == "sources"]
    assert sources and sources[0]["sources"][0]["citation"] == "private.md#chunk-0"

    audit = client.get("/api/v1/audit", headers=headers).json()["entries"]
    assert any(entry["action"] == "knowledge.use" for entry in audit)


def test_ingest_and_reindex_are_available_from_the_api(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    (settings.docs_path / "one.md").write_text(VOCAB, encoding="utf-8")

    ingested = client.post("/api/v1/knowledge/ingest", headers=headers)
    assert ingested.status_code == 200
    assert [item["path"] for item in ingested.json()["imported"]] == ["one.md"]

    (settings.docs_path / "one.md").unlink()
    rebuilt = client.post("/api/v1/knowledge/reindex", headers=headers)
    assert rebuilt.status_code == 200
    assert client.get("/api/v1/knowledge", headers=headers).json()["documents"] == []


def test_no_module_outside_the_adapter_can_reach_the_network():
    """Privacy is checked, not promised: one file owns the network client."""
    root = pathlib.Path("penguin")
    offenders = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "import httpx" in text or "urllib.request" in text or "import requests" in text:
            if path.name != "adapter.py":
                offenders.append(str(path))
    assert offenders == [], f"network client outside the adapter: {offenders}"
