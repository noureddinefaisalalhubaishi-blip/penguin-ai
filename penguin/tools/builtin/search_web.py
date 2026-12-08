"""``search.web`` — declared, disabled, and deliberately without a handler.

The tool exists in the registry so the owner can see that it is *not* available:
no host is configured, it is switched off in the shipped configuration, and there
is no handler to reach. Adding one is a decision for the owner, not a patch.
"""

from __future__ import annotations

from penguin.tools.registry import Risk, ToolSpec

NAME = "search.web"


def spec(documents_root: str) -> ToolSpec:
    """``documents_root`` is accepted for a uniform module shape and unused."""
    del documents_root
    return ToolSpec(
        name=NAME,
        description="Search a web address the owner configures. Off by default.",
        input_schema={"query": "string"},
        risk=Risk.EXTERNAL,
        required=("query",),
        scope="none: no host is configured",
        enabled=False,
    )
