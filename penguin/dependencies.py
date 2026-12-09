"""Hand the injected components to the other layers.

One container holds what the application assembled. A layer asks for a component
by name and gets either the component or a clear error that names the missing
one, so a wiring mistake fails at the first use instead of at the first
attribute access on ``None``.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

from core.clock import Clock
from core.errors import CoreError
from core.events import EventBus
from core.identifiers import Identifiers


class DependencyError(CoreError):
    """A component the caller needs was not assembled."""

    code = "dependency_missing"
    status = 500


@dataclass(frozen=True)
class Dependencies:
    """The components one application assembled, by name."""

    settings: Any = None
    database: Any = None
    conversations: Any = None
    adapter: Any = None
    registry: Any = None
    audit: Any = None
    custodian: Any = None
    library: Any = None
    presence: Any = None
    approvals: Any = None
    engine: Any = None
    tasks: Any = None
    orchestrator: Any = None
    clock: Clock = field(default_factory=Clock)
    identifiers: Identifiers = field(default_factory=Identifiers)
    events: EventBus = field(default_factory=EventBus)

    def get(self, name: str) -> Any:
        """The component, or ``None`` when it was not assembled."""
        if name not in self.names():
            raise DependencyError("that component name is not known")
        return getattr(self, name)

    def require(self, name: str) -> Any:
        """The component, or :class:`DependencyError` when it is missing."""
        value = self.get(name)
        if value is None:
            raise DependencyError(
                "a required component was not assembled", details={"component": name}
            )
        return value

    def has(self, name: str) -> bool:
        return self.get(name) is not None

    def names(self) -> tuple[str, ...]:
        return tuple(item.name for item in fields(self))

    def as_dict(self) -> dict[str, Any]:
        """Every assembled component, by name. Missing ones are left out."""
        return {
            name: value
            for name in self.names()
            if (value := getattr(self, name)) is not None
        }

    def with_component(self, name: str, value: Any) -> "Dependencies":
        """A copy with one component replaced."""
        if name not in self.names():
            raise DependencyError("that component name is not known")
        values = {item.name: getattr(self, item.name) for item in fields(self)}
        values[name] = value
        return Dependencies(**values)
