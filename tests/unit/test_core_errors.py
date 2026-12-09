"""Every domain error has one shape and one HTTP status."""

import pytest

from core import (
    AccessDeniedError,
    ConflictError,
    CoreError,
    InvalidStateError,
    NotFoundError,
    RateLimitedError,
    UnavailableError,
    ValidationError,
    error_response,
)
from core.constants import MAX_ERROR_DETAILS


def test_the_base_error_is_an_exception():
    error = CoreError("something failed")
    assert isinstance(error, Exception)
    assert error.code == "core_error"
    assert error.status == 500
    assert error.http_status == 500
    assert "something failed" in str(error)


@pytest.mark.parametrize(
    "error_type,code,status",
    [
        (ValidationError, "validation_error", 422),
        (NotFoundError, "not_found", 404),
        (ConflictError, "conflict", 409),
        (InvalidStateError, "invalid_state", 409),
        (AccessDeniedError, "access_denied", 403),
        (RateLimitedError, "rate_limited", 429),
        (UnavailableError, "unavailable", 503),
    ],
)
def test_each_domain_error_has_its_own_code_and_status(error_type, code, status):
    error = error_type("refused")
    assert isinstance(error, CoreError)
    assert error.code == code
    assert error.status == status
    assert error.to_dict()["code"] == code


def test_the_error_dict_has_one_shape():
    error = NotFoundError("no such conversation")
    assert error.to_dict() == {
        "code": "not_found",
        "message": "no such conversation",
        "details": {},
    }


def test_the_api_response_wraps_the_error():
    error = ValidationError("the message is empty", details={"field": "message"})
    response = error.as_response()
    assert set(response) == {"error"}
    assert response["error"] == {
        "code": "validation_error",
        "message": "the message is empty",
        "details": {"field": "message"},
        "status": 422,
    }


def test_error_response_accepts_any_core_error():
    assert error_response(ConflictError("busy"))["error"]["status"] == 409


def test_error_response_refuses_another_type():
    with pytest.raises(TypeError):
        error_response("not an error")  # type: ignore[arg-type]


def test_details_are_capped_and_stringified():
    error = CoreError("failed", details={f"k{index}": index for index in range(20)})
    assert len(error.details) == MAX_ERROR_DETAILS
    assert all(isinstance(value, str) for value in error.details.values())


def test_details_must_be_a_mapping():
    with pytest.raises(TypeError):
        CoreError("failed", details=["a"])  # type: ignore[arg-type]


def test_a_long_detail_value_is_cut():
    error = CoreError("failed", details={"k": "x" * 500})
    assert len(error.details["k"]) == 200


def test_the_repr_names_the_code_and_status():
    text = repr(NotFoundError("missing"))
    assert "not_found" in text
    assert "404" in text
