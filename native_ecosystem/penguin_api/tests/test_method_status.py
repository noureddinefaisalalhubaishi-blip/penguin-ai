"""Unit tests for the method enum and the status vocabulary."""

import pytest

from penguin_api import (
    SAFE_METHODS,
    Method,
    Status,
    is_client_error,
    is_error,
    is_informational,
    is_redirect,
    is_server_error,
    is_success,
    meaning,
    phrase,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        ("GET", Method.GET),
        ("get", Method.GET),
        ("Post", Method.POST),
        (" put ", Method.PUT),
        ("PATCH", Method.PATCH),
        ("DELETE", Method.DELETE),
        ("HEAD", Method.HEAD),
        ("OPTIONS", Method.OPTIONS),
        (Method.GET, Method.GET),
    ],
)
def test_method_parse_accepts_known_names(value, expected):
    assert Method.parse(value) is expected


@pytest.mark.parametrize("value", ["TRACE", "CONNECT", "", "G ET", None, 3, ["GET"]])
def test_method_parse_refuses_unknown_names(value):
    assert Method.parse(value) is None


def test_method_wire_spelling_and_string_equality():
    assert Method.POST.value == "POST"
    assert Method.POST == "POST"
    assert str(Method.POST) == "Method.POST"


def test_safe_and_body_properties():
    assert Method.GET.is_safe is True
    assert Method.HEAD.is_safe is True
    assert Method.POST.is_safe is False
    assert Method.POST.has_body is True
    assert Method.PUT.has_body is True
    assert Method.DELETE.has_body is False
    assert SAFE_METHODS == (Method.GET, Method.HEAD, Method.OPTIONS)


def test_status_numbers_and_phrases():
    assert Status.OK == 200
    assert Status.CREATED == 201
    assert Status.NO_CONTENT == 204
    assert Status.BAD_REQUEST == 400
    assert Status.NOT_FOUND == 404
    assert Status.METHOD_NOT_ALLOWED == 405
    assert Status.UNSUPPORTED_MEDIA_TYPE == 415
    assert Status.UNPROCESSABLE_ENTITY == 422
    assert Status.REQUEST_HEADER_FIELDS_TOO_LARGE == 431
    assert Status.INTERNAL_SERVER_ERROR == 500
    assert Status.NOT_IMPLEMENTED == 501


@pytest.mark.parametrize(
    "status,expected",
    [
        (200, "OK"),
        (201, "Created"),
        (204, "No Content"),
        (404, "Not Found"),
        (405, "Method Not Allowed"),
        (422, "Unprocessable Entity"),
        (431, "Request Header Fields Too Large"),
    ],
)
def test_phrase_returns_the_standard_text(status, expected):
    assert phrase(status) == expected


def test_phrase_of_unknown_status_is_stable():
    assert phrase(299) == "Unknown"
    assert phrase(999) == "Unknown"


def test_meaning_is_short_text():
    assert "created" in meaning(201)
    assert "no resource" in meaning(404)
    assert meaning(299) == "no meaning is assigned to this status"


@pytest.mark.parametrize(
    "status,expected",
    [
        (99, (False, False, False, False, False)),
        (100, (True, False, False, False, False)),
        (199, (True, False, False, False, False)),
        (200, (False, True, False, False, False)),
        (299, (False, True, False, False, False)),
        (300, (False, False, True, False, False)),
        (399, (False, False, True, False, False)),
        (400, (False, False, False, True, False)),
        (499, (False, False, False, True, False)),
        (500, (False, False, False, False, True)),
        (599, (False, False, False, False, True)),
        (600, (False, False, False, False, False)),
    ],
)
def test_status_class_boundaries(status, expected):
    assert (
        is_informational(status),
        is_success(status),
        is_redirect(status),
        is_client_error(status),
        is_server_error(status),
    ) == expected


def test_is_error_boundary():
    assert is_error(399) is False
    assert is_error(400) is True
    assert is_error(599) is True
