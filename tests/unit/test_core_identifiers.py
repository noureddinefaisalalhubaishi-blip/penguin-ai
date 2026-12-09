"""Ids carry their kind and are unique."""

import pytest

from core import Identifiers, ValidationError, is_valid_id, kind_of, parse_id


def test_each_kind_gets_its_own_prefix():
    ids = Identifiers()
    assert ids.new_conversation().startswith("conv_")
    assert ids.new_task().startswith("task_")
    assert ids.new_approval().startswith("appr_")
    assert ids.new_event().startswith("evt_")
    assert ids.new_request().startswith("req_")


def test_a_generated_id_is_valid_and_parses_back():
    value = Identifiers().new_task()
    assert is_valid_id(value)
    kind, token = parse_id(value)
    assert kind == "task"
    assert len(token) == 16
    assert kind_of(value) == "task"


def test_generated_ids_are_unique():
    ids = Identifiers()
    values = {ids.new_conversation() for _ in range(500)}
    assert len(values) == 500


def test_the_token_source_can_be_injected():
    ids = Identifiers(token_factory=lambda: "0123456789abcdef")
    assert ids.new_task() == "task_0123456789abcdef"
    assert ids.new_task() == ids.new_task()


def test_an_unknown_kind_is_refused():
    with pytest.raises(ValidationError):
        Identifiers().new("unknown")


def test_a_bad_token_is_refused():
    with pytest.raises(ValidationError):
        Identifiers(token_factory=lambda: "not-hex").new_task()


def test_an_uppercase_token_is_refused():
    with pytest.raises(ValidationError):
        Identifiers(token_factory=lambda: "0123456789ABCDEF").new_task()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "task",
        "task_",
        "task_short",
        "unknown_0123456789abcdef",
        "task_0123456789abcdeZ",
        "task_0123456789abcdef0",
        "conv_0123456789abcdef_extra",
        None,
        42,
    ],
)
def test_a_malformed_id_is_not_valid(value):
    assert is_valid_id(value) is False
    assert parse_id(value) is None
    assert kind_of(value) is None


def test_a_very_long_value_is_not_valid():
    assert is_valid_id("task_" + "0" * 100) is False
