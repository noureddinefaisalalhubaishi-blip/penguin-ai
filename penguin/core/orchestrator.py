"""The central intelligence: request → plan → retrieve → answer → verified result.

Nothing here talks to a model API directly; it receives a ``ModelAdapter``, a set
of registered tool names and, optionally, the owner's knowledge library and the
tool engine. That is what keeps the core replaceable and testable.

Three rules live here and are not negotiable:

- an answer built from documents must carry the label of each source it used;
- a tool result is labelled [T1] and nothing else is claimed as an action;
- a plan whose step needs approval is refused before anything executes.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from penguin.knowledge import KnowledgeLibrary, Source
from penguin.model import ChatMessage, ModelAdapter
from penguin.planning import Plan, StepKind, build_plan
from penguin.reasoning import Verification, verify_answer, verify_plan
from penguin.tools import ToolEngine


@dataclass(frozen=True)
class OrchestratorResult:
    plan: Plan
    answer: str
    verification: Verification
    executed: bool
    blocked_reason: str | None = None
    history: list[ChatMessage] = field(default_factory=list)
    sources: list[dict[str, object]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "plan": self.plan.as_dict(),
            "answer": self.answer,
            "verification": self.verification.as_dict(),
            "executed": self.executed,
            "blocked_reason": self.blocked_reason,
            "sources": self.sources,
        }


class Orchestrator:
    def __init__(
        self,
        adapter: ModelAdapter,
        available_tools: set[str] | None = None,
        system_prompt: str | None = None,
        library: KnowledgeLibrary | None = None,
        engine: ToolEngine | None = None,
    ) -> None:
        self.adapter = adapter
        self.available_tools = available_tools or set()
        self.library = library
        self.engine = engine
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
            if self.engine is None:
                return f"This plan needs the tool engine, which is not wired yet ({named})."
            return (
                f"This plan cannot run yet: it names {named}, and the planner does "
                "not fill a tool's arguments, so nothing was run."
            )
        return None

    def run_tools(self, plan: Plan) -> tuple[list[dict[str, object]], str | None]:
        """Execute the plan's tool steps, or say why none of them ran.

        Only tools that are registered, enabled and inside their scope reach a
        handler; a step that needs approval is refused before anything runs.
        """
        steps = [step for step in plan.steps if step.kind is StepKind.TOOL]
        if not steps:
            return [], None
        if plan.needs_approval:
            named = ", ".join(step.tool for step in steps if step.tool)
            return [], f"This plan needs the owner's approval before it can run ({named})."
        if self.engine is None:
            named = ", ".join(step.tool for step in steps if step.tool)
            return [], (
                "This plan needs the tool engine, which is not wired yet "
                f"({named})."
            )
        results: list[dict[str, object]] = []
        for step in steps:
            result = self.engine.call(step.tool or "", step.arguments)
            if not result.ok:
                return [], f"The tool '{step.tool}' was not run: {result.reason}."
            results.append(result.as_dict())
        return results, None

    def gather(self, request: str, limit: int = 4) -> list[Source]:
        """The owner's own documents that bear on this request, or none."""
        if self.library is None:
            return []
        return self.library.search(request, limit=limit)

    @staticmethod
    def labels(count: int) -> list[str]:
        return [f"[S{index + 1}]" for index in range(count)]

    def knowledge_message(self, sources: list[Source]) -> ChatMessage | None:
        """The context that keeps a retrieved fact apart from a guess."""
        if self.library is None:
            return None
        if not sources:
            return ChatMessage(
                "system",
                "No source matched in the owner's own documents. Do not claim "
                "the documents say anything; say plainly that you found no "
                "source for this.",
            )
        labels = self.labels(len(sources))
        blocks = [
            f"{label} {source.citation}\n{source.text[:1200]}"
            for label, source in zip(labels, sources, strict=True)
        ]
        return ChatMessage(
            "system",
            "The owner's own documents, retrieved locally. Every fact you state "
            "from them must carry its label, for example [S1]. Anything you "
            "cannot cite is an assumption, and must be said to be one. Do not "
            "add anything the sources do not say.\n\n" + "\n\n".join(blocks),
        )

    def tool_message(self, results: list[dict[str, object]]) -> ChatMessage | None:
        """What the tools actually returned, labelled, and never embellished."""
        if not results:
            return None
        blocks = [
            f"[T{index + 1}] {result['name']}\n{str(result.get('output', ''))[:2000]}"
            for index, result in enumerate(results)
        ]
        return ChatMessage(
            "system",
            "Results of tools that ran locally. These are the only actions that "
            "happened; do not claim any other. Quote them as [T1], [T2].\n\n"
            + "\n\n".join(blocks),
        )

    def messages(
        self,
        request: str,
        history: list[ChatMessage] | None = None,
        sources: list[Source] | None = None,
        tool_results: list[dict[str, object]] | None = None,
    ) -> list[ChatMessage]:
        """The context sent to the adapter: system prompt, knowledge, tools,
        history, question. History is passed in order and never rewritten."""
        messages: list[ChatMessage] = []
        if self.system_prompt:
            messages.append(ChatMessage("system", self.system_prompt))
        knowledge = self.knowledge_message(list(sources or []))
        if knowledge is not None:
            messages.append(knowledge)
        tool_context = self.tool_message(list(tool_results or []))
        if tool_context is not None:
            messages.append(tool_context)
        messages.extend(history or [])
        messages.append(ChatMessage("user", request))
        return messages

    async def stream(
        self, request: str, history: list[ChatMessage] | None = None
    ) -> AsyncIterator[dict[str, object]]:
        """One turn as events: plan, tool, sources, token, refused, verification.

        A plan that cannot run is refused with its reason before generation, so
        nothing is answered as if it had happened.
        """
        history = list(history or [])
        plan = await self.plan(request)
        check = verify_plan(plan, self.available_tools)
        yield {"event": "plan", "plan": plan.as_dict(), "verification": check.as_dict()}

        sources = self.gather(request)
        labels: list[str] | None = None
        if self.library is not None:
            labels = self.labels(len(sources))
            yield {"event": "sources", "sources": [source.as_dict() for source in sources]}

        if not check.ok:
            yield {"event": "refused", "reason": self.blocked_reason(plan, check)}
            yield {"event": "done", "executed": False}
            return

        tool_results, tool_problem = self.run_tools(plan)
        if tool_problem is not None:
            yield {"event": "refused", "reason": tool_problem}
            yield {"event": "done", "executed": False}
            return
        if tool_results:
            yield {"event": "tool", "results": tool_results}

        collected: list[str] = []
        context = self.messages(request, history, sources, tool_results)
        async for piece in self.adapter.stream(context):
            collected.append(piece)
            yield {"event": "token", "text": piece}
        answer = "".join(collected).strip()
        answer_check = verify_answer(
            request, answer, had_tools=bool(tool_results), sources=labels
        )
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

        tool_results, tool_problem = self.run_tools(plan)
        if tool_problem is not None:
            return OrchestratorResult(
                plan=plan,
                answer="",
                verification=plan_check,
                executed=False,
                blocked_reason=tool_problem,
                history=history,
            )

        sources = self.gather(request)
        labels = self.labels(len(sources)) if self.library is not None else None
        collected: list[str] = []
        context = self.messages(request, history, sources, tool_results)
        async for piece in self.adapter.stream(context):
            collected.append(piece)
        answer = "".join(collected).strip()
        answer_check = verify_answer(
            request, answer, had_tools=bool(tool_results), sources=labels
        )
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
            sources=[source.as_dict() for source in sources],
        )
