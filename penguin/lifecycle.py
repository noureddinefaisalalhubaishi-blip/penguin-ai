"""Start in order, stop in reverse.

The database opens first, then a task that was running when the last process
stopped goes back in the queue, then the tools are made ready. Stopping walks
the same list backwards, so a component is never stopped before the one that
depends on it. A step that fails stops the steps that already started, in
reverse, and then raises: a half-started application is not left running.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Sequence

from core.errors import InvalidStateError, ValidationError


class LifecycleState(str, Enum):
    """Where the application is in its life."""

    CREATED = "created"
    STARTED = "started"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class Step:
    """One named part of the start and stop sequence."""

    name: str
    start: Callable[[], object] | None = None
    stop: Callable[[], object] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValidationError("a step needs a name")
        if self.start is not None and not callable(self.start):
            raise ValidationError("a step start must be callable")
        if self.stop is not None and not callable(self.stop):
            raise ValidationError("a step stop must be callable")


class Lifecycle:
    """The ordered start and the reverse stop of a fixed list of steps."""

    def __init__(self, steps: Sequence[Step]):
        if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
            raise ValidationError("steps must be a sequence of Step values")
        names: set[str] = set()
        for step in steps:
            if not isinstance(step, Step):
                raise ValidationError("steps must be Step values")
            if step.name in names:
                raise ValidationError("a step name must be unique")
            names.add(step.name)
        self._steps = tuple(steps)
        self._state = LifecycleState.CREATED
        self._started: list[Step] = []
        self._error: BaseException | None = None

    # ------------------------------------------------------------ properties

    @property
    def state(self) -> LifecycleState:
        return self._state

    @property
    def steps(self) -> tuple[str, ...]:
        return tuple(step.name for step in self._steps)

    @property
    def started(self) -> tuple[str, ...]:
        return tuple(step.name for step in self._started)

    @property
    def error(self) -> BaseException | None:
        return self._error

    # --------------------------------------------------------------- control

    def start(self) -> tuple[str, ...]:
        """Run every start step in order. Returns the names that started."""
        if self._state is LifecycleState.STARTED:
            raise InvalidStateError("the application is already started")
        if self._state is LifecycleState.STOPPED:
            raise InvalidStateError("a stopped application cannot start again")
        if self._state is LifecycleState.FAILED:
            raise InvalidStateError("a failed application cannot start again")

        for step in self._steps:
            if step.start is None:
                self._started.append(step)
                continue
            try:
                step.start()
            except BaseException as failure:  # noqa: BLE001 - cleaned up, then raised
                self._error = failure
                self._state = LifecycleState.FAILED
                self._stop_started()
                raise
            self._started.append(step)
        self._state = LifecycleState.STARTED
        return self.started

    def stop(self) -> tuple[str, ...]:
        """Run every stop step in reverse order. Safe to call twice."""
        if self._state is LifecycleState.CREATED:
            self._state = LifecycleState.STOPPED
            return ()
        if self._state is LifecycleState.STOPPED:
            return ()
        stopped = self._stop_started()
        self._state = LifecycleState.STOPPED
        return stopped

    def _stop_started(self) -> tuple[str, ...]:
        stopped: list[str] = []
        while self._started:
            step = self._started.pop()
            if step.stop is None:
                stopped.append(step.name)
                continue
            try:
                step.stop()
            except Exception:  # noqa: BLE001 - one bad stop must not block the rest
                pass
            stopped.append(step.name)
        return tuple(stopped)
