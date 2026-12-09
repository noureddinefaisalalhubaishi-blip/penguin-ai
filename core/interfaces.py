"""Protocols for the layers: store, engine, model provider.

A protocol is a shape, not a base class. A component satisfies it by having the
methods, so a test double needs no import and a real component needs no change.
"""

from __future__ import annotations

from typing import Mapping, Protocol, runtime_checkable

from .events import Event


@runtime_checkable
class Store(Protocol):
    """Key and value storage, with no opinion about what a value means."""

    def get(self, key: str) -> object | None: ...

    def put(self, key: str, value: object) -> None: ...

    def delete(self, key: str) -> bool: ...


@runtime_checkable
class Engine(Protocol):
    """Runs one named action with named arguments."""

    def run(self, name: str, arguments: Mapping[str, object]) -> object: ...


@runtime_checkable
class ModelProvider(Protocol):
    """A model that can answer one prompt."""

    @property
    def name(self) -> str: ...

    def complete(self, prompt: str) -> str: ...


@runtime_checkable
class EventSink(Protocol):
    """Anything that accepts an event."""

    def publish(self, event: Event) -> object: ...


@runtime_checkable
class ClockLike(Protocol):
    """Anything that can say what time it is."""

    def now(self) -> object: ...
