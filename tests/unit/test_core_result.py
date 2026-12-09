"""A result carries a value or an error, never both."""

import pytest

from core import NotFoundError, Result, failed, ok


def test_a_success_carries_its_value():
    result = Result.success(42)
    assert result.ok is True
    assert result.failed is False
    assert result.value == 42
    assert result.error is None
    assert bool(result) is True


def test_a_failure_carries_its_error():
    error = NotFoundError("missing")
    result = Result.failure(error)
    assert result.ok is False
    assert result.failed is True
    assert result.value is None
    assert result.error is error
    assert bool(result) is False


def test_the_short_forms_match_the_class_methods():
    assert ok(1).value == 1
    assert failed(NotFoundError("x")).error.code == "not_found"


def test_unwrap_returns_the_value():
    assert Result.success("value").unwrap() == "value"


def test_unwrap_raises_the_error():
    with pytest.raises(NotFoundError):
        Result.failure(NotFoundError("missing")).unwrap()


def test_unwrap_or_uses_the_default_only_on_failure():
    assert Result.success(1).unwrap_or(2) == 1
    assert Result.failure(NotFoundError("x")).unwrap_or(2) == 2


def test_map_changes_a_success():
    assert Result.success(2).map(lambda value: value * 3).value == 6


def test_map_passes_a_failure_through():
    error = NotFoundError("x")
    result = Result.failure(error).map(lambda value: value)
    assert result.error is error


def test_map_error_changes_a_failure():
    result = Result.failure(NotFoundError("x")).map_error(
        lambda error: NotFoundError(error.message + "!")
    )
    assert result.error.message == "x!"


def test_map_error_passes_a_success_through():
    result = Result.success(1)
    assert result.map_error(lambda error: error) is result


def test_a_value_and_an_error_together_are_refused():
    with pytest.raises(ValueError):
        Result(value=1, error=NotFoundError("x"))


def test_the_error_must_be_a_core_error():
    with pytest.raises(TypeError):
        Result(value=None, error="not an error")  # type: ignore[arg-type]


def test_a_success_may_hold_none():
    result = Result.success(None)
    assert result.ok is True
    assert result.unwrap() is None


def test_the_repr_says_which_side_it_is():
    assert "success" in repr(Result.success(1))
    assert "failure" in repr(Result.failure(NotFoundError("x")))
