"""The tool registry and the engine, end to end through the API."""

import pytest
from fastapi.testclient import TestClient

from penguin.api import create_app
from penguin.tools import Risk, ToolRegistry, ToolSpec, default_registry
from penguin.tools.registry import InvalidTool


def a_spec(**overrides) -> ToolSpec:
    fields = {
        "name": "files.read",
        "description": "Read one file.",
        "input_schema": {"path": "string"},
        "risk": Risk.READ,
        "scope": "/documents",
        "required": ("path",),
    }
    fields.update(overrides)
    return ToolSpec(**fields)


def test_a_read_tool_needs_no_approval_and_a_delete_does():
    assert a_spec().requires_approval is False
    assert a_spec(risk=Risk.WRITE).requires_approval is True
    assert a_spec(risk=Risk.DESTRUCTIVE).requires_approval is True
    assert a_spec(risk=Risk.EXTERNAL).requires_approval is True


def test_an_incomplete_declaration_is_refused():
    registry = ToolRegistry()
    for bad in (
        a_spec(name="read"),
        a_spec(description="   "),
        a_spec(input_schema={}),
        a_spec(scope=""),
    ):
        with pytest.raises(InvalidTool):
            registry.register(bad)


def test_a_name_cannot_be_registered_twice():
    registry = ToolRegistry()
    registry.register(a_spec())
    with pytest.raises(InvalidTool):
        registry.register(a_spec())


def test_a_disabled_tool_is_invisible_to_the_planner():
    registry = default_registry("/documents")
    assert "search.web" in [spec["name"] for spec in registry.describe()]
    assert "search.web" not in registry.enabled()


def test_a_call_outside_the_declared_arguments_is_refused():
    registry = default_registry("/documents")
    assert registry.validate("files.read", {"path": "a.md"}) == []
    assert registry.validate("files.read", {"image": "a.png"})
    assert registry.validate("files.read", {"path": 7})


def test_a_required_argument_is_not_optional():
    registry = default_registry("/documents")
    assert registry.validate("files.read", {}) == ["'files.read' needs 'path'"]
    assert registry.validate("files.write", {"path": "a.md"}) == [
        "'files.write' needs 'text'"
    ]


def test_an_unknown_tool_is_refused():
    assert ToolRegistry().validate("shell.run", {}) == ["'shell.run' is not registered"]


def test_the_shipped_registry_declares_no_shell():
    names = [spec["name"] for spec in default_registry("/documents").describe()]
    assert "shell.run" not in names


def test_the_api_lists_tools_with_their_permissions(settings):
    body = (
        TestClient(create_app(settings))
        .get("/api/v1/tools", headers={"Authorization": f"Bearer {settings.api_token()}"})
        .json()
    )
    by_name = {tool["name"]: tool for tool in body["tools"]}
    assert by_name["files.read"]["requires_approval"] is False
    assert by_name["files.write"]["requires_approval"] is True
    assert by_name["files.delete"]["risk"] == "destructive"
    assert by_name["files.delete"]["scope"] == str(settings.docs_path)
    assert by_name["search.web"]["enabled"] is False
    assert by_name["files.read"]["handler"] is True
    assert by_name["search.web"]["handler"] is False
    assert "an approval for that exact call" in body["execution"]
    assert body["approval"]["single_use"] is True
    assert body["approval"]["ttl_seconds"] == 300
    assert "not registered" in body["note"]


def test_the_api_refuses_the_tools_list_without_a_token(settings):
    response = TestClient(create_app(settings)).get("/api/v1/tools")
    assert response.status_code == 401


def test_the_engine_reports_a_tools_permissions(settings):
    from penguin.security import AuditLog as _Audit
    from penguin.storage import Database as _Db
    from penguin.tools import ToolEngine

    database = _Db(settings.db_path)
    registry = default_registry(str(settings.docs_path))
    engine = ToolEngine(registry, _Audit(database))
    described = engine.permissions(registry.get("files.delete"))
    assert described["risk"] == "destructive"
    assert described["requires_approval"] is True
    assert described["requires_approval_always"] is True
    assert described["scope"] == str(settings.docs_path)
    database.close()
