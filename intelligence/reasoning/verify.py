"""Verification: check the work, not the confidence.

Two checks live here, and both are mechanical:

- a plan is valid when its steps are contiguous, each has a title, and no tool
  step names a tool that was never registered;
- an answer is acceptable when it is not empty, is not the request echoed back,
  does not claim to have performed an action it had no tool for, and — when
  documents were consulted — cites the sources it relied on, or says plainly
  that it found none.

Nothing here inspects a model's "reasoning". A claim of success is only worth
what the outcome shows.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from intelligence.reasoning import Plan, StepKind


@dataclass(frozen=True)
class Verification:
    ok: bool
    problems: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {"ok": self.ok, "problems": self.problems}


def verify_plan(plan: Plan, available_tools: set[str]) -> Verification:
    problems: list[str] = []
    if not plan.steps:
        problems.append("the plan has no steps")
    for expected, step in enumerate(plan.steps):
        if step.index != expected:
            problems.append(f"step {expected} is numbered {step.index}")
        if not step.title.strip():
            problems.append(f"step {expected} has no title")
        if step.kind is StepKind.TOOL:
            if not step.tool:
                problems.append(f"step {expected} is a tool step with no tool")
            elif step.tool not in available_tools:
                problems.append(
                    f"step {expected} needs the tool '{step.tool}', which is not registered"
                )
    return Verification(ok=not problems, problems=problems)


_PAST_CLAIM = (
    "i have ",
    "i've ",
    "i deleted",
    "i removed",
    "i created the file",
    "i wrote the file",
    "i ran the command",
    "لقد حذفت",
    "لقد أنشأت الملف",
)

_DOCUMENT_CLAIM = (
    "the document says",
    "the documents say",
    "your notes say",
    "your notes state",
    "according to your documents",
    "الملف يقول",
    "ملفاتك تقول",
)


def verify_answer(
    request: str,
    answer: str,
    had_tools: bool,
    sources: list[str] | None = None,
) -> Verification:
    """Check the answer mechanically.

    ``sources`` is ``None`` when no knowledge base was consulted, a list of
    labels (``[S1]``) when it was. An answer that used documents must name
    them; an answer with no sources must not pretend the documents said
    anything. A retrieved fact and an unsupported assumption are kept apart here,
    not in a prompt.
    """
    problems: list[str] = []
    text = answer.strip()
    if not text:
        problems.append("the answer is empty")
    if text.lower() == request.strip().lower():
        problems.append("the answer only repeats the request")
    if sources is not None:
        if sources and not any(label in text for label in sources):
            problems.append("the answer cites no source, though documents were retrieved")
        if not sources:
            lowered_text = text.lower()
            if any(phrase in lowered_text for phrase in _DOCUMENT_CLAIM):
                problems.append(
                    "the answer claims the documents say something, but nothing "
                    "was retrieved"
                )
    if not had_tools:
        lowered = text.lower()
        claimed = [phrase for phrase in _PAST_CLAIM if phrase in lowered]
        if claimed:
            problems.append(
                "the answer claims a completed action, but no tool ran to perform it"
            )
    return Verification(ok=not problems, problems=problems)
