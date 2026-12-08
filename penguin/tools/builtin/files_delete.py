"""``files.delete`` — delete one file inside the documents folder.

Destructive: it always needs an approval for that exact call, and the engine
refuses it outright when no approval store is configured.
"""

from __future__ import annotations

from pathlib import Path

from penguin.tools.registry import Risk, ToolSpec

NAME = "files.delete"


def spec(documents_root: str) -> ToolSpec:
    return ToolSpec(
        name=NAME,
        description="Delete one file inside the documents folder.",
        input_schema={"path": "string"},
        risk=Risk.DESTRUCTIVE,
        scope=documents_root,
        required=("path",),
    )


def run(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    path.unlink()
    return f"deleted {path.name}"
