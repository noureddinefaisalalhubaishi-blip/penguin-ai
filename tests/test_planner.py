from intelligence.reasoning import StepKind, build_plan
from intelligence.reasoning.planner import detect_intent, split_steps


def test_a_question_is_one_answer_step():
    plan = build_plan("What is a local model?")
    assert plan.intent == "question"
    assert len(plan.steps) == 1
    assert plan.steps[0].kind is StepKind.ANSWER


def test_an_arabic_question_is_recognised():
    assert detect_intent("هل يعمل بدون إنترنت؟") == "question"


def test_sequenced_requests_are_split():
    pieces = split_steps("read the notes then summarise them")
    assert pieces == ["read the notes", "summarise them"]


def test_an_action_names_its_tool():
    plan = build_plan("read the notes then search the web")
    tools = [s.tool for s in plan.steps if s.kind is StepKind.TOOL]
    assert tools == ["files.read", "search.web"]


def test_a_destructive_action_requires_owner_approval():
    plan = build_plan("delete the old file")
    assert plan.needs_approval is True
    assert [s.kind for s in plan.steps] == [StepKind.TOOL, StepKind.APPROVAL]


def test_steps_are_numbered_without_gaps():
    plan = build_plan("read it then delete it then search")
    assert [s.index for s in plan.steps] == list(range(len(plan.steps)))


def test_a_plain_request_stays_one_step():
    plan = build_plan("write me a short poem about rain")
    assert plan.intent == "request"
    assert len(plan.steps) == 1
