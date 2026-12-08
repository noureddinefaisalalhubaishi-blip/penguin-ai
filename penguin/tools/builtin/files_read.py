"""``files.read`` — read one text file inside the documents folder."""

from __future__ import annotations

from pathlib import Path

from penguin.tools.registry import Risk, ToolSpec

NAME = "files.read"


def spec(documents_root: str) -> ToolSpec:
    return ToolSpec(
        name=NAME,
        description="Read one text file inside the documents folder.",
        input_schema={"path": "string"},
        risk=Risk.READ,
        scope=documents_root,
        required=("path",),
    )


def run(arguments: dict[str, object]) -> str:
    """Read with replacement, so a stray byte is readable rather than fatal."""
    return Path(str(arguments["path"])).read_text(encoding="utf-8", errors="replace")
