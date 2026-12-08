"""The built-in tools, one module per tool: the shape the owner asked for.

A new tool is a new file in ``penguin/tools/builtin/`` with its own declaration,
its own handler and its own test. These tests hold that shape in place, so it does
not drift back into one long file.
"""

import importlib

from penguin.tools.builtin import TOOL_MODULES, build, handlers
from penguin.tools.registry import Risk, default_registry


def test_every_tool_module_declares_exactly_one_name():
    names = [module.NAME for module in TOOL_MODULES]
    assert names == [
        "files.read",
        "files.list",
        "files.write",
        "files.delete",
        "search.web",
    ]
    assert len(set(names)) == len(names)
    assert all("." in name for name in names)


def test_every_tool_module_is_documented():
    for module in TOOL_MODULES:
        assert module.__doc__ and module.__doc__.strip(), module.NAME


def test_every_spec_matches_its_module_name_and_is_complete():
    for module in TOOL_MODULES:
        spec = module.spec("/documents")
        assert spec.name == module.NAME
        assert spec.description.strip()
        assert spec.input_schema
        assert spec.scope.strip()
        if spec.enabled:
            assert hasattr(module, "run"), f"{module.NAME} is enabled without a handler"


def test_a_declared_but_disabled_tool_has_no_handler():
    assert "search.web" not in handlers()
    assert "search.web" not in build("/documents").enabled()


def test_the_builtin_handlers_are_the_shipped_handlers():
    from penguin.tools.engine import default_handlers

    assert set(default_handlers()) == {"files.read", "files.list", "files.write", "files.delete"}
    assert set(handlers()) == set(default_handlers())


def test_the_default_registry_is_built_from_the_builtin_modules():
    registry = default_registry("/documents")
    assert {spec["name"] for spec in registry.describe()} == {module.NAME for module in TOOL_MODULES}
    assert registry.get("files.delete").risk is Risk.DESTRUCTIVE
    assert registry.get("files.read").requires_approval is False


def test_a_new_tool_is_one_module_away():
    """The point of the layout: registering a tool does not touch the engine."""
    new = importlib.import_module("penguin.tools.builtin.files_read")
    assert new.NAME == "files.read"
    assert callable(new.run)


def test_no_tool_module_imports_a_network_client():
    import inspect

    for module in TOOL_MODULES:
        source = inspect.getsource(module)
        for forbidden in ("import httpx", "import requests", "urllib.request", "socket"):
            assert forbidden not in source, f"{module.NAME} imports {forbidden}"
