from intelligence.reasoning import build_plan
from intelligence.reasoning import verify_answer, verify_plan


def test_an_unregistered_tool_makes_the_plan_invalid():
    plan = build_plan("delete the old file")
    check = verify_plan(plan, available_tools=set())
    assert check.ok is False
    assert any("files.delete" in problem for problem in check.problems)


def test_a_registered_tool_makes_the_plan_valid():
    plan = build_plan("delete the old file")
    check = verify_plan(plan, available_tools={"files.delete"})
    assert check.ok is True


def test_an_empty_answer_fails():
    check = verify_answer("hi", "   ", had_tools=False)
    assert check.ok is False
    assert "empty" in check.problems[0]


def test_an_echoed_request_fails():
    check = verify_answer("say hello", "say hello", had_tools=False)
    assert check.ok is False


def test_claiming_an_action_without_a_tool_fails():
    check = verify_answer("delete it", "I deleted the file for you.", had_tools=False)
    assert check.ok is False
    assert "claims a completed action" in check.problems[0]


def test_the_same_claim_is_allowed_when_a_tool_ran():
    check = verify_answer("delete it", "I deleted the file.", had_tools=True)
    assert check.ok is True
