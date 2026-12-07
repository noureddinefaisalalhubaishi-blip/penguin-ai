"""The central intelligence: request → plan → work → verified result.

Nothing here talks to a model API directly; it receives a ``ModelAdapter`` and a
set of registered tool names. That is what keeps the core replaceable and
testable: the tests give it the stub adapter and no tools.

Deliberate limits: a plan with a tool step, or with an approval step, is *not*
executed. The orchestrator returns the plan and says what it would need.
Executing tools arrives with the tool engine, and pretending now would be the
exact false-success the project forbids.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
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

    def blocked_reason(self, plan: Plan, check: Verification) -> str | None:
        """Why this plan cannot run yet, or None when it can.

        One place decides this, so the chat route, the plan route and ``run`` can
        never disagree about whether something was executed.
        """
        if not check.ok:
            return "Nothing was run: " + "; ".join(check.problems) + "."
        tools = [step.tool for step in plan.steps if step.kind is StepKind.TOOL]
        if plan.needs_approval:
            named = ", ".join(tool for tool in tools if tool)
            return (
                "This plan needs the owner's approval before it can run"
                + (f" ({named})." if named else ".")
            )
        if tools:
            named = ", ".join(tool for tool in tools if tool)
            return (
                f"This plan needs the tool engine, which is not wired yet "
                f"({named})."
            )
        return None

    def messages(
        self, request: str, history: list[ChatMessage] | None = None
    ) -> list[ChatMessage]:
        """The context sent to the adapter: system prompt, history, request.

        History is passed in order and never rewritten; the owner's words are
        theirs. A system prompt of ``None`` means no system message at all.
        """
        messages: list[ChatMessage] = []
        if self.system_prompt:
            messages.append(ChatMessage("system", self.system_prompt))
        messages.extend(history or [])
        messages.append(ChatMessage("user", request))
        return messages

    async def stream(
        self, request: str, history: list[ChatMessage] | None = None
    ) -> AsyncIterator[dict[str, object]]:
        """One turn as a sequence of events, so a route can stream it.

        Events: ``plan`` (what was understood, before any generation), ``token``
        (a piece of the answer), ``refused`` (a plan that will not run, with the
        reason), ``verification`` (the mechanical check of the answer) and
        ``done``. There is no event that claims more than happened.
        """
        history = list(history or [])
        plan = await self.plan(request)
        check = verify_plan(plan, self.available_tools)
        yield {"event": "plan", "plan": plan.as_dict(), "verification": check.as_dict()}

        reason = self.blocked_reason(plan, check)
        if reason is not None:
            yield {"event": "refused", "reason": reason}
            yield {"event": "done", "executed": False}
            return

        collected: list[str] = []
        async for piece in self.adapter.stream(self.messages(request, history)):
            collected.append(piece)
            yield {"event": "token", "text": piece}
        answer = "".join(collected).strip()
        answer_check = verify_answer(request, answer, had_tools=False)
        yield {"event": "verification", "verification": answer_check.as_dict()}
        yield {"event": "done", "executed": answer_check.ok}

    async def run(
        self, request: str, history: list[ChatMessage] | None = None
    ) -> OrchestratorResult:
        history = list(history or [])
        plan = await self.plan(request)
        plan_check = verify_plan(plan, self.available_tools)
        if not plan_check.ok:
            return OrchestratorResult(
                plan=plan,
                answer="",
                verification=plan_check,
                executed=False,
                blocked_reason="Nothing was run: "
                + "; ".join(plan_check.problems)
                + ".",
                history=history,
            )

        reason = self.blocked_reason(plan, plan_check)
        if reason is not None:
            return OrchestratorResult(
                plan=plan,
                answer="",
                verification=plan_check,
                executed=False,
                blocked_reason=reason,
                history=history,
            )

        collected: list[str] = []
        async for piece in self.adapter.stream(self.messages(request, history)):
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
