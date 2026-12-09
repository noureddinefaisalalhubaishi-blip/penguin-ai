"""The request context is immutable, validated and current only inside its block."""

from datetime import datetime, timezone

import pytest

from core import (
    Identifiers,
    RequestContext,
    ValidationError,
    current_context,
    use_context,
)
from core.constants import MAX_CONTEXT_METADATA, MAX_ROUTE_LENGTH

IDS = Identifiers(token_factory=lambda: "0123456789abcdef")


def make_context(**overrides):
    values = {"request_id": IDS.new_request(), "route": "/api/v1/chat"}
    values.update(overrides)
    return RequestContext(**values)


def test_a_context_names_its_request_and_route():
    context = make_context()
    assert context.route == "/api/v1/chat"
    assert context.conversation_id is None
    assert context.started_at.tzinfo is not None


def test_a_context_can_name_its_conversation_task_and_tool_call():
    context = make_context(
        conversation_id=IDS.new_conversation(),
        task_id=IDS.new_task(),
        tool_call_id=IDS.new_approval(),
    )
    assert context.conversation_id.startswith("conv_")
    assert context.task_id.startswith("task_")
    assert context.tool_call_id.startswith("appr_")


def test_each_with_method_returns_a_new_context():
    context = make_context()
    changed = context.with_route("/api/v1/plan")
    assert changed.route == "/api/v1/plan"
    assert context.route == "/api/v1/chat"
    assert changed.request_id == context.request_id


def test_the_with_methods_set_the_related_ids():
    context = make_context()
    conversation = IDS.new_conversation()
    task = IDS.new_task()
    call = IDS.new_approval()
    assert context.with_conversation(conversation).conversation_id == conversation
    assert context.with_task(task).task_id == task
    assert context.with_tool_call(call).tool_call_id == call


def test_metadata_is_added_without_changing_the_original():
    context = make_context()
    changed = context.with_metadata(step="plan")
    assert changed.metadata == {"step": "plan"}
    assert dict(context.metadata) == {}


def test_metadata_cannot_be_changed_after_creation():
    context = make_context(metadata={"step": "plan"})
    with pytest.raises(TypeError):
        context.metadata["step"] = "other"  # type: ignore[index]


def test_a_bad_request_id_is_refused():
    with pytest.raises(ValidationError):
        RequestContext(request_id="not-an-id")


def test_a_bad_conversation_id_is_refused():
    with pytest.raises(ValidationError):
        make_context(conversation_id="conv_short")


def test_a_long_route_is_refused():
    with pytest.raises(ValidationError):
        make_context(route="r" * (MAX_ROUTE_LENGTH + 1))


def test_too_much_metadata_is_refused():
    with pytest.raises(ValidationError):
        make_context(metadata={f"k{index}": "v" for index in range(MAX_CONTEXT_METADATA + 1)})


def test_a_naive_start_time_is_refused():
    with pytest.raises(ValidationError):
        make_context(started_at=datetime(2024, 1, 1))


def test_to_dict_has_the_expected_fields():
    context = make_context(metadata={"step": "plan"})
    data = context.to_dict()
    assert data["request_id"] == context.request_id
    assert data["route"] == "/api/v1/chat"
    assert data["metadata"] == {"step": "plan"}
    assert data["started_at"].endswith("+00:00")


def test_there_is_no_current_context_by_default():
    assert current_context() is None


def test_use_context_makes_the_context_current_and_restores_it():
    context = make_context()
    with use_context(context) as current:
        assert current is context
        assert current_context() is context
    assert current_context() is None


def test_nested_contexts_restore_in_order():
    outer = make_context(route="/outer")
    inner = make_context(route="/inner")
    with use_context(outer):
        with use_context(inner):
            assert current_context() is inner
        assert current_context() is outer
    assert current_context() is None


def test_the_context_is_restored_after_an_error():
    context = make_context()
    with pytest.raises(RuntimeError):
        with use_context(context):
            raise RuntimeError("boom")
    assert current_context() is None


def test_use_context_refuses_another_type():
    with pytest.raises(TypeError):
        with use_context("not a context"):  # type: ignore[arg-type]
            pass


def test_the_start_time_is_utc():
    context = make_context(started_at=datetime(2024, 1, 1, tzinfo=timezone.utc))
    assert context.started_at.year == 2024
