"""Start in order, stop in reverse, and never leave a half-started application."""

import pytest

from core import InvalidStateError, ValidationError
from penguin.lifecycle import Lifecycle, LifecycleState, Step


def make_lifecycle(log):
    return Lifecycle(
        (
            Step("database", start=lambda: log.append("start:database"), stop=lambda: log.append("stop:database")),
            Step("tasks", start=lambda: log.append("start:tasks"), stop=lambda: log.append("stop:tasks")),
            Step("tools", start=lambda: log.append("start:tools"), stop=lambda: log.append("stop:tools")),
        )
    )


def test_a_new_lifecycle_is_created():
    assert Lifecycle(()).state is LifecycleState.CREATED


def test_start_runs_the_steps_in_order():
    log: list[str] = []
    lifecycle = make_lifecycle(log)
    assert lifecycle.start() == ("database", "tasks", "tools")
    assert log == ["start:database", "start:tasks", "start:tools"]
    assert lifecycle.state is LifecycleState.STARTED


def test_stop_runs_the_steps_in_reverse_order():
    log: list[str] = []
    lifecycle = make_lifecycle(log)
    lifecycle.start()
    log.clear()
    assert lifecycle.stop() == ("tools", "tasks", "database")
    assert log == ["stop:tools", "stop:tasks", "stop:database"]
    assert lifecycle.state is LifecycleState.STOPPED


def test_start_twice_is_refused():
    lifecycle = make_lifecycle([])
    lifecycle.start()
    with pytest.raises(InvalidStateError):
        lifecycle.start()


def test_a_stopped_lifecycle_cannot_start_again():
    lifecycle = make_lifecycle([])
    lifecycle.start()
    lifecycle.stop()
    with pytest.raises(InvalidStateError):
        lifecycle.start()


def test_stop_twice_is_safe():
    lifecycle = make_lifecycle([])
    lifecycle.start()
    lifecycle.stop()
    assert lifecycle.stop() == ()
    assert lifecycle.state is LifecycleState.STOPPED


def test_stop_before_start_does_nothing():
    log: list[str] = []
    lifecycle = make_lifecycle(log)
    assert lifecycle.stop() == ()
    assert log == []
    assert lifecycle.state is LifecycleState.STOPPED


def test_a_step_without_a_start_or_stop_still_counts():
    lifecycle = Lifecycle((Step("database"),))
    assert lifecycle.start() == ("database",)
    assert lifecycle.stop() == ("database",)


def test_a_failing_start_stops_what_already_started():
    log: list[str] = []

    def fail():
        log.append("start:tools")
        raise RuntimeError("tools failed")

    lifecycle = Lifecycle(
        (
            Step("database", start=lambda: log.append("start:database"), stop=lambda: log.append("stop:database")),
            Step("tasks", start=lambda: log.append("start:tasks"), stop=lambda: log.append("stop:tasks")),
            Step("tools", start=fail, stop=lambda: log.append("stop:tools")),
        )
    )
    with pytest.raises(RuntimeError):
        lifecycle.start()
    assert log == [
        "start:database",
        "start:tasks",
        "start:tools",
        "stop:tasks",
        "stop:database",
    ]
    assert lifecycle.state is LifecycleState.FAILED
    assert isinstance(lifecycle.error, RuntimeError)
    assert lifecycle.started == ()


def test_a_failed_lifecycle_cannot_start_again():
    lifecycle = Lifecycle((Step("database", start=lambda: 1 / 0),))
    with pytest.raises(ZeroDivisionError):
        lifecycle.start()
    with pytest.raises(InvalidStateError):
        lifecycle.start()


def test_a_failing_stop_does_not_block_the_other_stops():
    log: list[str] = []

    def fail():
        log.append("stop:tools")
        raise RuntimeError("stop failed")

    lifecycle = Lifecycle(
        (
            Step("database", start=lambda: None, stop=lambda: log.append("stop:database")),
            Step("tools", start=lambda: None, stop=fail),
        )
    )
    lifecycle.start()
    assert lifecycle.stop() == ("tools", "database")
    assert log == ["stop:tools", "stop:database"]
    assert lifecycle.state is LifecycleState.STOPPED


def test_duplicate_step_names_are_refused():
    with pytest.raises(ValidationError):
        Lifecycle((Step("database"), Step("database")))


def test_a_step_needs_a_name():
    with pytest.raises(ValidationError):
        Step("")


def test_a_step_start_must_be_callable():
    with pytest.raises(ValidationError):
        Step("database", start="not callable")  # type: ignore[arg-type]


def test_the_steps_are_reported_in_order():
    lifecycle = make_lifecycle([])
    assert lifecycle.steps == ("database", "tasks", "tools")
