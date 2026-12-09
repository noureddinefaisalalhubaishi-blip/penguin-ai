"""Integration tests for composed validators that look like real payloads."""

from penguin_validator import (
    Validator,
    codes,
    all_of,
    any_of,
    boolean,
    enum,
    integer,
    list_of,
    mapping,
    number,
    optional,
    relative_path,
    string,
    validate,
)

TASK = mapping(
    required=["id", "title", "priority"],
    fields={
        "id": string(min_length=1, max_length=64, pattern=r"[a-z0-9-]+"),
        "title": string(min_length=1, max_length=200, allow_empty=False),
        "priority": enum(["low", "normal", "high"]),
        "done": optional(boolean(), default=False),
        "estimate": optional(number(min_value=0, max_value=100), default=0),
        "tags": optional(list_of(string(max_length=24), max_items=5), default=[]),
    },
)


def test_a_full_task_payload_passes():
    result = validate(
        TASK,
        {
            "id": "task-1",
            "title": "Write the validator",
            "priority": "high",
            "done": False,
            "estimate": 2.5,
            "tags": ["python", "native"],
        },
    )
    assert result.ok
    assert result.value["title"] == "Write the validator"


def test_defaults_fill_absent_optional_keys():
    result = validate(TASK, {"id": "task-1", "title": "T", "priority": "low"})
    assert result.ok
    assert result.value == {
        "id": "task-1",
        "title": "T",
        "priority": "low",
        "done": False,
        "estimate": 0,
        "tags": [],
    }


def test_several_errors_are_reported_together():
    result = validate(
        TASK,
        {
            "id": "TASK 1",
            "title": "",
            "priority": "urgent",
            "tags": ["ok", 7],
        },
    )
    assert set(result.error_paths) == {"id", "title", "priority", "tags[1]"}
    assert {error.code for error in result.errors} == {
        codes.PATTERN_MISMATCH,
        codes.EMPTY,
        codes.NOT_ALLOWED_VALUE,
        codes.WRONG_TYPE,
    }


def test_list_of_objects_keeps_indexed_paths():
    rule = list_of(
        mapping(required=["name"], fields={"name": string(min_length=2)}),
        max_items=3,
    )
    result = validate(rule, [{"name": "Ada"}, {"name": "A"}])
    assert result.error_paths == ("[1].name",)
    assert result.first_error.code == codes.TOO_SHORT


def test_nested_object_three_levels_deep():
    rule = mapping(
        fields={
            "account": mapping(
                fields={
                    "profile": mapping(
                        fields={"email": string(pattern=r"[^@]+@[^@]+")},
                    )
                }
            )
        },
    )
    result = validate(rule, {"account": {"profile": {"email": "bad"}}})
    assert result.error_paths == ("account.profile.email",)


def test_all_of_combines_a_length_rule_and_a_pattern():
    rule = all_of(
        string(min_length=8, max_length=64),
        string(pattern=r"[A-Za-z0-9]+"),
    )
    assert validate(rule, "abc12345").ok
    assert validate(rule, "abc").first_error.code == codes.TOO_SHORT
    assert validate(rule, "abc-12345").first_error.code == codes.PATTERN_MISMATCH


def test_any_of_models_a_union_of_shapes():
    rule = any_of(
        mapping(required=["path"], fields={"path": relative_path()}),
        mapping(required=["url"], fields={"url": string(pattern=r"https://.+")}),
    )
    assert validate(rule, {"path": "files/a.txt"}).ok
    assert validate(rule, {"url": "https://example.org"}).ok
    assert validate(rule, {"path": "../etc/passwd"}).ok is False


def test_validator_is_reusable_between_calls():
    validator = Validator(integer(min_value=0, max_value=255))
    assert validator(7).ok
    assert validator(-1).ok is False
    assert validator(7).ok


def test_validator_validate_json_parses_then_validates():
    validator = Validator(mapping(required=["n"], fields={"n": integer()}), max_bytes=100)
    assert validator.validate_json('{"n": 3}').value == {"n": 3}
    assert validator.validate_json('{"n": "3"}').first_error.code == codes.WRONG_TYPE


def test_validate_accepts_a_validator_too():
    validator = Validator(string(max_length=3))
    assert validate(validator, "abc").ok
    assert validate(validator, "abcd").first_error.code == codes.TOO_LONG


def test_custom_limits_apply_to_one_call():
    result = validate(string(), "x" * 100, max_bytes=10)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_optional_field_may_be_absent_but_not_invalid():
    result = validate(TASK, {"id": "x", "title": "T", "priority": "low", "done": "yes"})
    assert result.first_error.code == codes.WRONG_TYPE
    assert result.first_error.path == "done"
