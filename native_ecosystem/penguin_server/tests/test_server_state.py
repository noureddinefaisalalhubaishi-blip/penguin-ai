"""Lifecycle: the four states and the moves between them."""

import pytest

from penguin_server import (
    ALLOWED_TRANSITIONS,
    Lifecycle,
    ServerState,
    StateError,
)


def test_states_are_named_strings():
    assert ServerState.CREATED.value == "created"
    assert ServerState.RUNNING.value == "running"
    assert ServerState.STOPPING.value == "stopping"
    assert ServerState.STOPPED.value == "stopped"
    assert ServerState.RUNNING == "running"


def test_a_new_lifecycle_is_created():
    assert Lifecycle().state is ServerState.CREATED


def test_allowed_transitions_are_complete():
    assert set(ALLOWED_TRANSITIONS) == set(ServerState)
    assert ALLOWED_TRANSITIONS[ServerState.CREATED] == (
        ServerState.RUNNING,
        ServerState.STOPPED,
    )
    assert ALLOWED_TRANSITIONS[ServerState.RUNNING] == (ServerState.STOPPING,)
    assert ALLOWED_TRANSITIONS[ServerState.STOPPING] == (ServerState.STOPPED,)
    assert ALLOWED_TRANSITIONS[ServerState.STOPPED] == ()


def test_the_happy_path():
    lifecycle = Lifecycle()
    assert lifecycle.transition(ServerState.RUNNING) is ServerState.RUNNING
    assert lifecycle.transition(ServerState.STOPPING) is ServerState.STOPPING
    assert lifecycle.transition(ServerState.STOPPED) is ServerState.STOPPED


def test_created_may_go_straight_to_stopped():
    lifecycle = Lifecycle()
    assert lifecycle.transition(ServerState.STOPPED) is ServerState.STOPPED


def reach(state):
    """Build a lifecycle in ``state`` using allowed moves only."""
    lifecycle = Lifecycle()
    if state is ServerState.CREATED:
        return lifecycle
    if state is ServerState.STOPPED:
        lifecycle.transition(ServerState.STOPPED)
        return lifecycle
    lifecycle.transition(ServerState.RUNNING)
    if state is ServerState.STOPPING:
        lifecycle.transition(ServerState.STOPPING)
    return lifecycle


@pytest.mark.parametrize(
    "start,moves",
    [
        (ServerState.CREATED, [ServerState.STOPPING]),
        (ServerState.CREATED, [ServerState.CREATED]),
        (ServerState.RUNNING, [ServerState.CREATED]),
        (ServerState.RUNNING, [ServerState.RUNNING]),
        (ServerState.RUNNING, [ServerState.STOPPED]),
        (ServerState.STOPPING, [ServerState.RUNNING]),
        (ServerState.STOPPING, [ServerState.STOPPING]),
        (ServerState.STOPPED, [ServerState.RUNNING]),
        (ServerState.STOPPED, [ServerState.STOPPED]),
    ],
)
def test_forbidden_moves_raise(start, moves):
    lifecycle = reach(start)
    assert lifecycle.state is start
    for target in moves:
        with pytest.raises(StateError):
            lifecycle.transition(target)
    assert lifecycle.state is start


def test_state_error_names_the_state_and_the_operation():
    lifecycle = Lifecycle()
    with pytest.raises(StateError) as failure:
        lifecycle.transition(ServerState.STOPPING)
    assert failure.value.state is ServerState.CREATED
    assert "created" in str(failure.value)
    assert "stopping" in str(failure.value)


def test_state_error_keeps_the_operation():
    error = StateError(ServerState.STOPPED, "start")
    assert error.operation == "start"
    assert error.state is ServerState.STOPPED
    assert "start" in str(error)
    assert "stopped" in str(error)


def test_can_answers_without_moving():
    lifecycle = Lifecycle()
    assert lifecycle.can(ServerState.RUNNING) is True
    assert lifecycle.can(ServerState.STOPPING) is False
    assert lifecycle.state is ServerState.CREATED


def test_require_accepts_the_expected_state():
    lifecycle = Lifecycle()
    lifecycle.require(ServerState.CREATED, "start")
    lifecycle.transition(ServerState.RUNNING)
    lifecycle.require(ServerState.RUNNING, "accept")


def test_require_refuses_any_other_state():
    lifecycle = Lifecycle()
    with pytest.raises(StateError) as failure:
        lifecycle.require(ServerState.RUNNING, "accept")
    assert failure.value.operation == "accept"
    assert lifecycle.state is ServerState.CREATED


def test_transition_needs_a_state():
    with pytest.raises(TypeError):
        Lifecycle().transition("running")  # type: ignore[arg-type]


def test_state_error_is_a_runtime_error():
    assert issubclass(StateError, RuntimeError)
