"""Verification: check the work, not the confidence.

Two checks live here, and both are mechanical:

- a plan is valid when its steps are contiguous, each has a title, and no tool
  step names a tool that was never registered;
- an answer is acceptable when it is not empty, is not the request echoed back,
  and does not claim to have performed an action it had no tool for.

Nothing here inspects a model's "reasoning". A claim of success is only worth
what the outcome shows.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from penguin.planning import Plan, StepKind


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


def verify_answer(request: str, answer: str, had_tools: bool) -> Verification:
    problems: list[str] = []
    text = answer.strip()
    if not text:
        problems.append("the answer is empty")
    if text.lower() == request.strip().lower():
        problems.append("the answer only repeats the request")
    if not had_tools:
        lowered = text.lower()
        claimed = [phrase for phrase in _PAST_CLAIM if phrase in lowered]
        if claimed:
            problems.append(
                "the answer claims a completed action, but no tool ran to perform it"
            )
    return Verification(ok=not problems, problems=problems)
