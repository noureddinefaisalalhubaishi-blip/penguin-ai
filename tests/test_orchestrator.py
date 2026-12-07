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
