"""The container hands out components and names the one that is missing."""

import pytest

from core import Clock, EventBus, Identifiers
from penguin.dependencies import Dependencies, DependencyError


def test_an_empty_container_has_the_shared_services():
    dependencies = Dependencies()
    assert isinstance(dependencies.clock, Clock)
    assert isinstance(dependencies.identifiers, Identifiers)
    assert isinstance(dependencies.events, EventBus)


def test_a_component_can_be_fetched_by_name():
    marker = object()
    dependencies = Dependencies(database=marker)
    assert dependencies.get("database") is marker
    assert dependencies.require("database") is marker
    assert dependencies.has("database") is True


def test_a_missing_component_is_none_and_not_required():
    dependencies = Dependencies()
    assert dependencies.get("engine") is None
    assert dependencies.has("engine") is False


def test_require_names_the_missing_component():
    with pytest.raises(DependencyError) as caught:
        Dependencies().require("engine")
    assert caught.value.code == "dependency_missing"
    assert caught.value.details["component"] == "engine"
    assert caught.value.status == 500


def test_an_unknown_name_is_refused():
    with pytest.raises(DependencyError):
        Dependencies().get("not_a_component")


def test_the_names_are_the_known_components():
    names = Dependencies().names()
    assert "settings" in names
    assert "database" in names
    assert "orchestrator" in names
    assert "clock" in names
    assert "events" in names


def test_as_dict_leaves_out_the_missing_components():
    dependencies = Dependencies(database="db", tasks="queue")
    values = dependencies.as_dict()
    assert values["database"] == "db"
    assert values["tasks"] == "queue"
    assert "engine" not in values
    assert "clock" in values


def test_with_component_returns_a_copy():
    original = Dependencies()
    changed = original.with_component("engine", "engine")
    assert changed.engine == "engine"
    assert original.engine is None
    assert changed.clock is original.clock


def test_with_component_refuses_an_unknown_name():
    with pytest.raises(DependencyError):
        Dependencies().with_component("not_a_component", 1)


def test_the_container_is_frozen():
    dependencies = Dependencies()
    with pytest.raises(Exception):
        dependencies.engine = "engine"  # type: ignore[misc]
