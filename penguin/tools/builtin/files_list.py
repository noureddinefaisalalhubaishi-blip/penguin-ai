"""``files.list`` — list one folder inside the documents folder."""

from __future__ import annotations

from pathlib import Path

from penguin.tools.registry import Risk, ToolSpec

NAME = "files.list"


def spec(documents_root: str) -> ToolSpec:
    return ToolSpec(
        name=NAME,
        description="List the documents folder.",
        input_schema={"path": "string"},
        risk=Risk.READ,
        scope=documents_root,
        required=("path",),
    )


def run(arguments: dict[str, object]) -> str:
    """Sorted names, a trailing slash marking a directory."""
    path = Path(str(arguments["path"]))
    names = sorted(item.name + ("/" if item.is_dir() else "") for item in path.iterdir())
    return "\n".join(names)
