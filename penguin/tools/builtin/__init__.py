"""The built-in tools, one module per tool.

Each module in this package declares exactly one tool and, when it acts, one
handler for it. The module owns three facts and nothing else:

- ``NAME`` — the tool's name, in the ``namespace.verb`` form the registry requires;
- ``spec(documents_root)`` — its declaration: risk, scope, arguments, and whether
  the shipped configuration enables it;
- ``run(arguments)`` — the handler, present only when the tool can act.

A tool that is declared but has no handler (``search.web``) is listed as declared
and reported as having no handler installed; the engine refuses to call it. That
is deliberate: a declaration is not a permission, and a name in the list is not
an implementation.

Why one module per tool: adding a tool is then a single new file in a known
place, with its own declaration, its own handler and its own test — see
``docs/INTERNAL_FIRST.md``. Nothing here reaches a network, a service or a
provider; the only folder anything may touch is the documents folder the owner
configured, and the engine enforces that on every call.
"""

from __future__ import annotations

from collections.abc import Callable

from penguin.tools.registry import ToolRegistry

from . import files_delete, files_list, files_read, files_write, search_web

TOOL_MODULES = (files_read, files_list, files_write, files_delete, search_web)


def build(documents_root: str) -> ToolRegistry:
    """The registry the shipped configuration declares.

    A declaration that is incomplete raises from ``ToolRegistry.register`` at
    build time, not on the first call, so a broken tool stops startup instead of
    failing later in front of the owner.
    """
    registry = ToolRegistry()
    for module in TOOL_MODULES:
        registry.register(module.spec(documents_root))
    return registry


def handlers() -> dict[str, Callable[[dict[str, object]], str]]:
    """The handlers that exist, by tool name.

    A module without ``run`` contributes no handler, and the engine refuses to
    call that tool instead of pretending it ran.
    """
    installed: dict[str, Callable[[dict[str, object]], str]] = {}
    for module in TOOL_MODULES:
        handler = getattr(module, "run", None)
        if handler is not None:
            installed[module.NAME] = handler
    return installed


__all__ = ["TOOL_MODULES", "build", "handlers"]
