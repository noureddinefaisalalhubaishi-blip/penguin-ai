"""Events are data, and one bad handler cannot break the publisher."""

from datetime import datetime, timezone

import pytest

from core import (
    CoreError,
    Event,
    EventBus,
    EventKind,
    FixedClock,
    ValidationError,
)
from core.constants import MAX_EVENT_PAYLOAD_BYTES, MAX_SUBSCRIBERS_PER_KIND


def make_event(kind=EventKind.PLAN, name="plan.ready", **overrides):
    values = {"kind": kind, "name": name}
    values.update(overrides)
    return Event(**values)


def test_the_four_kinds_exist():
    assert {kind.value for kind in EventKind} == {
        "plan",
        "tool",
        "token",
        "validation",
    }


def test_an_event_carries_its_kind_name_and_payload():
    event = make_event(payload={"steps": 2})
    assert event.kind is EventKind.PLAN
    assert event.name == "plan.ready"
    assert dict(event.payload) == {"steps": 2}
    assert event.at.tzinfo is not None


def test_the_payload_cannot_be_changed_after_creation():
    event = make_event(payload={"steps": 2})
    with pytest.raises(TypeError):
        event.payload["steps"] = 3  # type: ignore[index]


def test_an_unknown_kind_is_refused():
    with pytest.raises(ValidationError):
        Event(kind="plan", name="x")  # type: ignore[arg-type]


def test_an_empty_name_is_refused():
    with pytest.raises(ValidationError):
        make_event(name="")


def test_a_payload_that_is_too_big_is_refused():
    with pytest.raises(ValidationError):
        make_event(payload={"text": "x" * (MAX_EVENT_PAYLOAD_BYTES + 1)})


def test_a_payload_that_cannot_be_encoded_is_refused():
    with pytest.raises(ValidationError):
        make_event(payload={"value": object()})


def test_a_naive_time_is_refused():
    with pytest.raises(ValidationError):
        make_event(at=datetime(2024, 1, 1))


def test_to_dict_has_the_expected_fields():
    event = make_event(payload={"steps": 2}, request_id="req_0123456789abcdef")
    data = event.to_dict()
    assert data["kind"] == "plan"
    assert data["name"] == "plan.ready"
    assert data["payload"] == {"steps": 2}
    assert data["request_id"] == "req_0123456789abcdef"
    assert data["at"].endswith("+00:00")


def test_the_bus_delivers_to_the_subscribed_kind_only():
    bus = EventBus()
    seen: list[str] = []
    bus.subscribe(EventKind.PLAN, lambda event: seen.append("plan"))
    bus.subscribe(EventKind.TOOL, lambda event: seen.append("tool"))
    bus.publish(make_event())
    assert seen == ["plan"]


def test_handlers_run_in_subscription_order():
    bus = EventBus()
    order: list[int] = []
    bus.subscribe(EventKind.TOKEN, lambda event: order.append(1))
    bus.subscribe(EventKind.TOKEN, lambda event: order.append(2))
    bus.publish(make_event(kind=EventKind.TOKEN, name="token.delta"))
    assert order == [1, 2]


def test_publish_returns_one_result_per_handler():
    bus = EventBus()
    bus.subscribe(EventKind.PLAN, lambda event: "first")
    bus.subscribe(EventKind.PLAN, lambda event: "second")
    results = bus.publish(make_event())
    assert [result.value for result in results] == ["first", "second"]
    assert all(result.ok for result in results)


def test_a_handler_that_raises_becomes_a_failure():
    bus = EventBus()
    bus.subscribe(EventKind.PLAN, lambda event: 1 / 0)
    bus.subscribe(EventKind.PLAN, lambda event: "after")
    results = bus.publish(make_event())
    assert results[0].failed
    assert results[0].error.code == "core_error"
    assert results[1].value == "after"


def test_a_handler_that_raises_a_core_error_keeps_its_code():
    def refuse(event):
        raise ValidationError("not allowed")

    bus = EventBus()
    bus.subscribe(EventKind.VALIDATION, refuse)
    results = bus.publish(make_event(kind=EventKind.VALIDATION, name="check"))
    assert results[0].error.code == "validation_error"


def test_unsubscribe_removes_the_handler():
    bus = EventBus()
    seen: list[str] = []
    token = bus.subscribe(EventKind.PLAN, lambda event: seen.append("x"))
    assert bus.unsubscribe(token) is True
    bus.publish(make_event())
    assert seen == []
    assert bus.unsubscribe(token) is False


def test_the_subscriber_count_is_bounded():
    bus = EventBus()
    for _ in range(MAX_SUBSCRIBERS_PER_KIND):
        bus.subscribe(EventKind.PLAN, lambda event: None)
    with pytest.raises(ValidationError):
        bus.subscribe(EventKind.PLAN, lambda event: None)


def test_an_unknown_kind_cannot_be_subscribed():
    with pytest.raises(ValidationError):
        EventBus().subscribe("plan", lambda event: None)  # type: ignore[arg-type]


def test_publish_refuses_another_type():
    with pytest.raises(TypeError):
        EventBus().publish("not an event")  # type: ignore[arg-type]


def test_the_bus_reports_the_time_from_its_clock():
    clock = FixedClock()
    bus = EventBus(clock=clock)
    assert bus.now() == clock.now()


def test_a_core_error_from_a_handler_is_not_raised():
    bus = EventBus()
    bus.subscribe(EventKind.PLAN, lambda event: (_ for _ in ()).throw(CoreError("x")))
    results = bus.publish(make_event())
    assert results[0].error.message == "x"
