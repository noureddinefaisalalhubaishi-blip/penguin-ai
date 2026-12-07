"""The tool registry: declarations, permissions, and nothing else.

Phase 5 starts here, and the engine (``engine``) is what acts. A tool is
declared here with the contract from ``docs/TOOL_SYSTEM_SPECIFICATION.md``, and a
declaration that is incomplete is refused.

The registry is data the owner can read at ``GET /api/v1/tools``. Registering a
tool is not a way to gain a permission: risk, scope, required arguments and
approval are declared here and enforced on every call.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Risk(str, Enum):
    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"
    EXTERNAL = "external"


class InvalidTool(ValueError):
    """Raised when a tool declaration is incomplete or contradicts itself."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, str]
    risk: Risk
    scope: str
    required: tuple[str, ...] = ()
    enabled: bool = True

    @property
    def requires_approval(self) -> bool:
        """Everything but a scoped read needs the owner's yes."""
        return self.risk is not Risk.READ

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "risk": self.risk.value,
            "scope": self.scope,
            "required": list(self.required),
            "requires_approval": self.requires_approval,
            "enabled": self.enabled,
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if not spec.name or "." not in spec.name:
            raise InvalidTool(f"Refusing '{spec.name}': a name is namespace.verb.")
        if not spec.description.strip():
            raise InvalidTool(f"Refusing '{spec.name}': it needs a description.")
        if not spec.input_schema:
            raise InvalidTool(f"Refusing '{spec.name}': it needs an input schema.")
        if not spec.scope.strip():
            raise InvalidTool(f"Refusing '{spec.name}': it needs a declared scope.")
        if spec.name in self._specs:
            raise InvalidTool(f"Refusing '{spec.name}': already registered.")
        self._specs[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._specs.get(name)

    def enabled(self) -> set[str]:
        """Only the names a plan may name; a disabled tool is invisible."""
        return {name for name, spec in self._specs.items() if spec.enabled}

    def describe(self) -> list[dict[str, object]]:
        return [spec.as_dict() for spec in self._specs.values()]

    def validate(self, name: str, arguments: dict[str, object]) -> list[str]:
        """Problems with a call, mechanically. An empty list means it is valid."""
        spec = self._specs.get(name)
        if spec is None:
            return [f"'{name}' is not registered"]
        if not spec.enabled:
            return [f"'{name}' is disabled"]
        problems = [f"'{name}' needs '{key}'" for key in spec.required if key not in arguments]
        problems += [
            f"'{name}' does not take '{key}'" for key in arguments if key not in spec.input_schema
        ]
        for key, kind in spec.input_schema.items():
            value = arguments.get(key)
            if value is None:
                continue
            expected = {"string": str, "integer": int, "boolean": bool}.get(kind)
            if expected is None:
                problems.append(f"'{name}' declares an unknown type '{kind}' for '{key}'")
            elif not isinstance(value, expected):
                problems.append(f"'{name}' expects a {kind} for '{key}'")
        return problems


def default_registry(documents_root: str) -> ToolRegistry:
    """The tools the shipped configuration declares.

    ``shell.run`` is deliberately absent: it is destructive by default and
    disabled in the shipped configuration, and registering it here would grant
    what the owner never granted.
    """
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="files.read",
            description="Read one text file inside the documents folder.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=documents_root,
            required=("path",),
        )
    )
    registry.register(
        ToolSpec(
            name="files.list",
            description="List the documents folder.",
            input_schema={"path": "string"},
            risk=Risk.READ,
            scope=documents_root,
            required=("path",),
        )
    )
    registry.register(
        ToolSpec(
            name="files.write",
            description="Create or replace one text file inside the documents folder.",
            input_schema={"path": "string", "text": "string"},
            risk=Risk.WRITE,
            scope=documents_root,
            required=("path", "text"),
        )
    )
    registry.register(
        ToolSpec(
            name="files.delete",
            description="Delete one file inside the documents folder.",
            input_schema={"path": "string"},
            risk=Risk.DESTRUCTIVE,
            scope=documents_root,
            required=("path",),
        )
    )
    registry.register(
        ToolSpec(
            name="search.web",
            description="Search a web address the owner configures. Off by default.",
            input_schema={"query": "string"},
            risk=Risk.EXTERNAL,
            required=("query",),
            scope="none: no host is configured",
            enabled=False,
        )
    )
    return registry
