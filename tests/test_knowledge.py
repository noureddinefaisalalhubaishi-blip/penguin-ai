"""Knowledge over local files: chunking, local embeddings, citations, refusal."""

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.knowledge import KnowledgeLibrary, cosine, embed
from penguin.knowledge.library import OutsideTheLibrary, chunk_text
from penguin.security import AuditLog
from penguin.storage import Database


VOCAB = """
Penguin AI runs entirely on the owner's own machine and needs no vendor.

The planner splits a request into numbered steps before anything is generated.

Privacy means the owner can export every row and erase it with a confirmation.
"""


@pytest.fixture()
def library(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    database = Database(tmp_path / "penguin.db")
    yield KnowledgeLibrary(database, root, AuditLog(database)), root, database
    database.close()


def test_the_same_text_always_gives_the_same_vector():
    assert embed("hello penguin") == embed("hello penguin")
    assert embed("hello") != embed("penguin")


def test_vectors_are_unit_length_and_comparable():
    assert abs(cosine(embed("penguin"), embed("penguin")) - 1.0) < 1e-6
    assert cosine(embed("penguin"), embed("penguin")) > cosine(
        embed("penguin"), embed("volcano")
    )


def test_chunks_are_built_from_whole_paragraphs():
    chunks = chunk_text(VOCAB, limit=60)
    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)
    assert all(len(chunk) <= 200 for chunk in chunks)


def test_an_empty_document_has_no_chunks():
    assert chunk_text("   \n\n  ") == []


def test_importing_a_file_stores_it_with_its_chunks(library):
    lib, root, _ = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    document = lib.import_file("notes.md")
    assert document.path == "notes.md"
    assert document.chunks >= 1
    assert [d.path for d in lib.documents()] == ["notes.md"]


def test_search_returns_the_file_and_chunk_it_came_from(library):
    lib, root, _ = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")
    results = lib.search("planner steps")
    assert results
    assert results[0].path == "notes.md"
    assert results[0].citation.startswith("notes.md#chunk-")
    assert "planner" in results[0].text


def test_a_query_with_no_source_says_there_is_no_source(library):
    lib, root, _ = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")
    context = lib.context("zeppelin airship")
    assert context["found"] is False
    assert context["sources"] == []
    assert "no source" in context["note"]


def test_a_path_outside_the_library_is_refused(library):
    lib, _, _ = library
    with pytest.raises(OutsideTheLibrary):
        lib.import_file("/etc/hostname")


def test_unsupported_suffixes_are_refused(library):
    lib, root, _ = library
    (root / "image.png").write_bytes(b"\x89PNG")
    with pytest.raises(OutsideTheLibrary):
        lib.import_file("image.png")


def test_reimporting_replaces_rather_than_duplicates(library):
    lib, root, _ = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    lib.import_file("notes.md")
    lib.import_file("notes.md")
    assert len(lib.documents()) == 1


def test_deleting_a_document_removes_its_chunks(library):
    lib, root, database = library
    (root / "notes.md").write_text(VOCAB, encoding="utf-8")
    document = lib.import_file("notes.md")
    assert lib.delete(document.id) is True
    assert lib.documents() == []
    assert lib.search("planner") == []


def test_import_and_search_through_the_api(settings):
    client = TestClient(create_app(settings))
    headers = {"Authorization": f"Bearer {settings.api_token()}"}
    (settings.docs_path / "private.md").write_text(VOCAB, encoding="utf-8")

    imported = client.post(
        "/api/v1/knowledge/import", headers=headers, json={"path": "private.md"}
    )
    assert imported.status_code == 200

    found = client.get(
        "/api/v1/knowledge/search", headers=headers, params={"q": "vendor machine"}
    ).json()
    assert found["found"] is True
    assert found["sources"][0]["citation"].startswith("private.md#chunk-")

    listed = client.get("/api/v1/knowledge", headers=headers).json()
    assert [d["path"] for d in listed["documents"]] == ["private.md"]

    document_id = imported.json()["document"]["id"]
    deleted = client.delete(f"/api/v1/knowledge/{document_id}", headers=headers)
    assert deleted.status_code == 200
