"""The application assembles the components once and starts them in order."""

import pytest

from penguin.application import Application
from penguin.config import Settings
from penguin.dependencies import Dependencies, DependencyError
from penguin.lifecycle import LifecycleState


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("PENGUIN_API_TOKEN", "test-token")
    return Settings(home=tmp_path / "home")


@pytest.fixture()
def application(settings):
    app = Application.create(settings)
    yield app
    app.stop()


def test_create_makes_an_application_without_starting_it(application):
    assert application.state is LifecycleState.CREATED
    assert application.lifecycle.started == ()


def test_create_assembles_every_named_component(application):
    for name in (
        "settings",
        "database",
        "conversations",
        "adapter",
        "registry",
        "audit",
        "custodian",
        "library",
        "presence",
        "approvals",
        "engine",
        "tasks",
        "orchestrator",
    ):
        assert application.dependencies.has(name), name


def test_the_dependencies_are_one_container(application):
    assert isinstance(application.dependencies, Dependencies)
    assert application.component("engine") is application.dependencies.engine


def test_a_missing_component_is_named(application):
    with pytest.raises(DependencyError):
        application.component("not_a_component")


def test_the_steps_start_in_the_expected_order(application):
    assert application.lifecycle.steps == ("database", "tasks", "tools")


def test_start_runs_the_steps_and_reaches_started(application):
    assert application.start() == ("database", "tasks", "tools")
    assert application.state is LifecycleState.STARTED


def test_stop_runs_in_reverse_and_reaches_stopped(application):
    application.start()
    assert application.stop() == ("tools", "tasks", "database")
    assert application.state is LifecycleState.STOPPED


def test_the_application_works_as_a_context_manager(settings):
    with Application.create(settings) as app:
        assert app.state is LifecycleState.STARTED
        assert app.dependencies.engine is not None
    assert app.state is LifecycleState.STOPPED


def test_the_available_tools_come_from_the_registry(application):
    tools = application.available_tools
    assert isinstance(tools, tuple)
    assert "shell.run" not in tools


def test_the_settings_are_the_given_ones(application, settings):
    assert application.settings is settings
    assert application.settings.db_path.exists()


def test_create_refuses_another_settings_type():
    with pytest.raises(TypeError):
        Application("not settings", Dependencies(), object(), object())  # type: ignore[arg-type]


def test_close_is_stop(settings):
    app = Application.create(settings)
    app.start()
    assert app.close() == ("tools", "tasks", "database")
    assert app.state is LifecycleState.STOPPED
