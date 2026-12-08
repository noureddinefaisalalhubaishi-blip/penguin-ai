"""``files.write`` — create or replace one text file inside the documents folder.

Replacing needs the owner's approval for that exact call: the engine consumes it
before the handler runs, so a write cannot borrow an earlier yes.
"""

from __future__ import annotations

from pathlib import Path

from penguin.tools.registry import Risk, ToolSpec

NAME = "files.write"


def spec(documents_root: str) -> ToolSpec:
    return ToolSpec(
        name=NAME,
        description="Create or replace one text file inside the documents folder.",
        input_schema={"path": "string", "text": "string"},
        risk=Risk.WRITE,
        scope=documents_root,
        required=("path", "text"),
    )


def run(arguments: dict[str, object]) -> str:
    path = Path(str(arguments["path"]))
    path.write_text(str(arguments["text"]), encoding="utf-8")
    return f"wrote {path.name}"
