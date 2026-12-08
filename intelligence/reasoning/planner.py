"""Planning: turn a request into ordered, checkable steps.

The planner is deterministic on purpose. A model can suggest a plan later, but
the plan that executes must be inspectable, serialisable and testable, so this
module owns the structure and the model only fills in content.

A step is one of three kinds:

- ``answer``: the model replies in language.
- ``tool``: a registered tool is invoked with arguments.
- ``approval``: the plan stops and waits for the owner, because the step is
  sensitive and cannot be undone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class StepKind(str, Enum):
    ANSWER = "answer"
    TOOL = "tool"
    APPROVAL = "approval"


@dataclass(frozen=True)
class PlanStep:
    index: int
    kind: StepKind
    title: str
    tool: str | None = None
    arguments: dict[str, object] = field(default_factory=dict)
    requires_approval: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "kind": self.kind.value,
            "title": self.title,
            "tool": self.tool,
            "arguments": self.arguments,
            "requires_approval": self.requires_approval,
        }


@dataclass(frozen=True)
class Plan:
    goal: str
    steps: list[PlanStep]
    intent: str

    @property
    def needs_approval(self) -> bool:
        return any(step.requires_approval for step in self.steps)

    def as_dict(self) -> dict[str, object]:
        return {
            "goal": self.goal,
            "intent": self.intent,
            "needs_approval": self.needs_approval,
            "steps": [step.as_dict() for step in self.steps],
        }


# Words that mark a request as more than one thing to do. Deliberately small and
# readable: a false split costs a step, a missed split loses work.
_SEQUENCE = re.compile(
    r"(?i)\b(?:then|after that|and then|also|بعدها|بعد ذلك|ثم)\b|;|\n[-*]\s"
)
_MULTI_SENTENCE = re.compile(r"[.!?؟]\s+")

# Verbs that name an action a tool will own later. Until a tool is registered for
# one, the step is planned as an answer that says so, never silently dropped.
_ACTION_VERBS = {
    "read": "files.read",
    "open": "files.read",
    "list": "files.list",
    "write": "files.write",
    "save": "files.write",
    "delete": "files.delete",
    "remove": "files.delete",
    "search": "search.web",
    "find": "search.web",
    "run": "shell.run",
    "execute": "shell.run",
    "اقرا": "files.read",
    "احذف": "files.delete",
    "ابحث": "search.web",
    "شغل": "shell.run",
}

# "write" and "save" are only actions when a file is the object: "write me a
# poem" is a language request, "write the notes to a file" is not.
_FILE_OBJECT = re.compile(r"(?i)\b(file|files|folder|path|document|docx|\.txt|\.md|ملف|مجلد)\b")
_WRITE_VERBS = {"write", "save"}

# Tools whose effects cannot be undone: the plan must stop for the owner first.
_SENSITIVE_TOOLS = {"files.delete", "files.write", "shell.run"}


def detect_intent(text: str) -> str:
    """A coarse intent, enough to decide single-answer versus plan."""
    lowered = text.strip().lower()
    if not lowered:
        return "empty"
    if "?" in text or "؟" in text or lowered.startswith(
        ("what", "who", "why", "how", "when", "where", "هل", "ما", "لماذا", "كيف")
    ):
        return "question"
    if _tool_for(lowered) is not None:
        return "action"
    if _SEQUENCE.search(text) or len(_MULTI_SENTENCE.split(text.strip())) > 2:
        return "multi_step"
    return "request"


def split_steps(text: str) -> list[str]:
    """Split on explicit sequencing, keeping the pieces non-empty."""
    pieces = [piece.strip(" .\n\t") for piece in _SEQUENCE.split(text)]
    return [piece for piece in pieces if piece]


def _tool_for(piece: str) -> str | None:
    """The tool this piece asks for, or None when it is just language."""
    lowered = piece.lower()
    for verb, tool in _ACTION_VERBS.items():
        if not re.search(rf"\b{re.escape(verb)}\b", lowered):
            continue
        if verb in _WRITE_VERBS and not _FILE_OBJECT.search(lowered):
            continue  # "write me a poem" is an answer, not a file write
        return tool
    return None


def build_plan(text: str) -> Plan:
    """Produce a plan for any non-empty request.

    A question is one answer step. Anything else is split, and each piece that
    names an action becomes a tool step — sensitive ones gated on approval.
    """
    goal = text.strip()
    intent = detect_intent(goal)
    if intent in {"question", "request", "empty"}:
        return Plan(
            goal=goal,
            intent=intent,
            steps=[PlanStep(0, StepKind.ANSWER, title=goal)],
        )

    pieces = split_steps(goal) or [goal]
    steps: list[PlanStep] = []
    for index, piece in enumerate(pieces):
        tool = _tool_for(piece)
        if tool is None:
            steps.append(PlanStep(index, StepKind.ANSWER, title=piece))
            continue
        sensitive = tool in _SENSITIVE_TOOLS
        steps.append(
            PlanStep(
                index,
                StepKind.TOOL,
                title=piece,
                tool=tool,
                requires_approval=sensitive,
            )
        )
        if sensitive:
            steps.append(
                PlanStep(
                    index + 1,
                    StepKind.APPROVAL,
                    title=f"Owner approval required before: {piece}",
                )
            )
    # Re-index after the approval insertions so the plan is always 0..n-1.
    return Plan(
        goal=goal,
        intent=intent,
        steps=[
            PlanStep(i, s.kind, s.title, s.tool, s.arguments, s.requires_approval)
            for i, s in enumerate(steps)
        ],
    )
