import asyncio

from penguin.core import Orchestrator
from penguin.model import ChatMessage, StubModelAdapter


def run(request, history=None, tools=None):
    orchestrator = Orchestrator(StubModelAdapter(), available_tools=tools)
    return asyncio.run(orchestrator.run(request, history))


def test_a_question_is_answered_and_verified():
    result = run("what is a model adapter?")
    assert result.executed is True
    assert "[stub]" in result.answer
    assert result.verification.ok is True


def test_the_answer_is_added_to_the_history():
    result = run("hello")
    assert [m.role for m in result.history] == ["user", "assistant"]
    assert result.history[1].content.startswith("[stub]")


def test_existing_history_is_passed_through():
    history = [ChatMessage("user", "earlier"), ChatMessage("assistant", "reply")]
    result = run("and now?", history)
    assert len(result.history) == 4


def test_a_tool_plan_is_not_executed_and_says_which_tool_is_missing():
    result = run("delete the old file")
    assert result.executed is False
    assert "files.delete" in (result.blocked_reason or "")


def test_a_plan_with_a_registered_tool_still_waits_for_the_tool_engine():
    result = run("delete the old file", tools={"files.delete"})
    assert result.executed is False
    assert "approval" in (result.blocked_reason or "").lower() or "tool" in (
        result.blocked_reason or ""
    ).lower()


def test_the_plan_is_announced_before_any_token():
    orchestrator = Orchestrator(StubModelAdapter())

    async def collect():
        return [event async for event in orchestrator.stream("hello")]

    stream = asyncio.run(collect())
    assert stream[0]["event"] == "plan"
    assert stream[0]["plan"]["intent"] == "request"
    assert [e for e in stream if e["event"] == "token"]
    assert stream[-1]["event"] == "done"


def test_a_tool_plan_is_refused_before_generation():
    orchestrator = Orchestrator(StubModelAdapter())

    async def collect():
        return [event async for event in orchestrator.stream("delete the old file")]

    stream = asyncio.run(collect())
    assert [e["event"] for e in stream] == ["plan", "refused", "done"]
    assert "files.delete" in stream[1]["reason"]


def test_the_context_keeps_history_order():
    orchestrator = Orchestrator(StubModelAdapter())
    history = [ChatMessage("user", "one"), ChatMessage("assistant", "reply")]
    messages = orchestrator.messages("two", history)
    assert [m.role for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[-1].content == "two"


def test_the_blocked_reason_agrees_with_run():
    orchestrator = Orchestrator(StubModelAdapter())
    result = asyncio.run(orchestrator.run("read the notes"))
    assert result.executed is False
    assert "files.read" in (result.blocked_reason or "")
