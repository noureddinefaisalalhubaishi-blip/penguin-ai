"""The central intelligence: request → plan → work → verified result.

Nothing here talks to a model API directly; it receives a ``ModelAdapter`` and a
set of registered tool names. That is what keeps the core replaceable and
testable: the tests give it the stub adapter and no tools.

Deliberate limits for this phase: a plan with a tool step, or with an approval
step, is *not* executed yet. The orchestrator returns the plan and says what it
would need. Executing tools arrives with the tool engine, and pretending now
would be the exact false-success the project forbids.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from penguin.model import ChatMessage, ModelAdapter
from penguin.planning import Plan, StepKind, build_plan
from penguin.reasoning import Verification, verify_answer, verify_plan


@dataclass(frozen=True)
class OrchestratorResult:
    plan: Plan
    answer: str
    verification: Verification
    executed: bool
    blocked_reason: str | None = None
    history: list[ChatMessage] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "plan": self.plan.as_dict(),
            "answer": self.answer,
            "verification": self.verification.as_dict(),
            "executed": self.executed,
            "blocked_reason": self.blocked_reason,
        }


class Orchestrator:
    def __init__(
        self,
        adapter: ModelAdapter,
        available_tools: set[str] | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.adapter = adapter
        self.available_tools = available_tools or set()
        self.system_prompt = system_prompt or (
            "You are PENGUIN AI, the owner's personal assistant. Answer directly "
            "and briefly. Never claim an action was performed unless it was."
        )

    async def plan(self, request: str) -> Plan:
        return build_plan(request)

    async def run(self, request: str, history: list[ChatMessage] | None = None) -> OrchestratorResult:
        history = list(history or [])
        plan = await self.plan(request)
        plan_check = verify_plan(plan, self.available_tools)
        if not plan_check.ok:
            return OrchestratorResult(
                plan=plan,
                answer="",
                verification=plan_check,
                executed=False,
                blocked_reason="Nothing was run: " + "; ".join(plan_check.problems) + ".",
                history=history,
            )

        needs_tool = any(step.kind is StepKind.TOOL for step in plan.steps)
        if needs_tool or plan.needs_approval:
            reason = (
                "This plan needs a tool, and the tool engine is not wired yet."
                if needs_tool
                else "This plan needs the owner's approval before it can run."
            )
            return OrchestratorResult(
                plan=plan,
                answer="",
                verification=Verification(ok=True),
                executed=False,
                blocked_reason=reason,
                history=history,
            )

        messages = [ChatMessage("system", self.system_prompt), *history, ChatMessage("user", request)]
        collected: list[str] = []
        async for piece in self.adapter.stream(messages):
            collected.append(piece)
        answer = "".join(collected).strip()
        answer_check = verify_answer(request, answer, had_tools=False)
        new_history = history + [
            ChatMessage("user", request),
            ChatMessage("assistant", answer),
        ]
        return OrchestratorResult(
            plan=plan,
            answer=answer,
            verification=answer_check,
            executed=answer_check.ok,
            blocked_reason=None if answer_check.ok else "The answer failed verification.",
            history=new_history,
        )
