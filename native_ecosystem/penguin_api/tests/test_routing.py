"""Unit tests for routes, the route table and dispatch."""

import pytest

from penguin_api import (
    APIError,
    ErrorCode,
    Method,
    Request,
    Response,
    Route,
    Router,
    Status,
    routes_for,
)


class Failure:
    def __init__(self, path="body", message="is not allowed"):
        self.path = path
        self.message = message
        self.code = "test_code"


class Verdict:
    def __init__(self, ok, value=None, errors=()):
        self.ok = ok
        self.value = value
        self.errors = tuple(errors)


def echo(request, params, body):
    return Response.json({"params": dict(params), "body": body})


def route(method="GET", pattern="/", **kwargs):
    kwargs.setdefault("handler", echo)
    return Route(method, pattern, **kwargs)


def router_with(*routes):
    return routes_for(routes)


def test_route_defaults_and_properties():
    entry = route("post", "/items/{id}", name="create", expects="an item")
    assert entry.method is Method.POST
    assert entry.name == "create"
    assert entry.parameters == ("id",)
    assert entry.declares_body is True
    assert str(entry) == "POST /items/{id}"


def test_route_name_defaults_to_method_and_pattern():
    assert route("GET", "/health").name == "GET /health"


def test_route_refuses_an_unknown_method():
    with pytest.raises(ValueError):
        Route("TRACE", "/")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "pattern",
    [
        "items",
        "",
        "/a//b",
        "/a/",
        "/a/{1}",
        "/a/{x}/{x}",
        "/a/{}",
        "/a/{x",
        "/a/b c",
        "/a/b\\c",
        "/a\x00b",
    ],
)
def test_invalid_patterns_are_refused_at_build_time(pattern):
    with pytest.raises(ValueError):
        Route("GET", pattern)


def test_a_pattern_may_not_have_too_many_segments():
    with pytest.raises(ValueError):
        Route("GET", "/" + "/".join(["a"] * 17))


def test_duplicate_pattern_is_refused():
    router = router_with(route("GET", "/items"))
    with pytest.raises(ValueError):
        router.add(route("GET", "/items"))


def test_same_pattern_for_two_methods_is_allowed():
    router = router_with(route("GET", "/items"), route("POST", "/items"))
    assert len(router.routes) == 2


@pytest.mark.parametrize(
    "second",
    ["/items/{id}", "/items/{name}", "/{kind}/3", "/{a}/{b}"],
)
def test_ambiguous_patterns_are_refused(second):
    router = router_with(route("GET", "/items/3"))
    with pytest.raises(ValueError) as failure:
        router.add(route("GET", second))
    assert "ambiguous" in str(failure.value)


def test_different_literals_are_not_ambiguous():
    router = router_with(route("GET", "/items/3"), route("GET", "/items/4"))
    assert len(router.routes) == 2


def test_different_lengths_are_not_ambiguous():
    router = router_with(route("GET", "/items"), route("GET", "/items/{id}"))
    assert len(router.routes) == 2


def test_match_returns_params():
    router = router_with(route("GET", "/items/{id}/tags/{tag}"))
    match = router.match("GET", "/items/3/tags/python")
    assert match.get("id") == "3"
    assert match.get("tag") == "python"
    assert match.route.parameters == ("id", "tag")


def test_match_root_path():
    router = router_with(route("GET", "/"))
    assert not isinstance(router.match("GET", "/"), APIError)


def test_unknown_path_is_not_found():
    router = router_with(route("GET", "/items"))
    result = router.match("GET", "/missing")
    assert isinstance(result, APIError)
    assert result.code is ErrorCode.NOT_FOUND
    assert result.status == 404


@pytest.mark.parametrize(
    "path", ["/items/../secret", "/items/..", "/./items", "items", "", "/a//b", "/a/"]
)
def test_odd_paths_never_match(path):
    router = router_with(route("GET", "/items"))
    result = router.match("GET", path)
    assert isinstance(result, APIError)
    assert result.code is ErrorCode.NOT_FOUND


def test_method_mismatch_is_method_not_allowed():
    router = router_with(route("GET", "/items"), route("DELETE", "/items"))
    result = router.match("POST", "/items")
    assert isinstance(result, APIError)
    assert result.code is ErrorCode.METHOD_NOT_ALLOWED
    assert result.status == 405
    assert "GET" in result.message and "DELETE" in result.message


def test_invalid_method_in_match_is_reported():
    result = router_with(route()).match("TRACE", "/")
    assert isinstance(result, APIError)
    assert result.code is ErrorCode.INVALID_METHOD


def test_add_refuses_a_non_route():
    with pytest.raises(ValueError):
        Router.empty().add("/")  # type: ignore[arg-type]


def test_routes_for_builds_the_table():
    router = routes_for([route("GET", "/a"), route("GET", "/b")])
    assert len(router.routes) == 2


def test_handler_must_return_a_response():
    router = router_with(Route("GET", "/", handler=lambda *_: "no"))
    request = Request.build("GET", "/").request
    assert request is not None
    with pytest.raises(TypeError):
        router.handle(request)


def test_a_route_without_a_handler_answers_501():
    router = router_with(Route("GET", "/"))
    request = Request.build("GET", "/").request
    assert request is not None
    response = router.handle(request)
    assert response.status == int(Status.NOT_IMPLEMENTED)
    assert b'"code":"no_handler"' in response.body


def test_a_body_route_without_a_validator_says_so():
    router = router_with(route("POST", "/items", expects="an item"))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b"{}"
    ).request
    assert request is not None
    response = router.handle(request)
    assert response.status == 501
    assert b'"code":"no_validator"' in response.body


def test_a_body_route_requires_json_content_type():
    validator = lambda payload: True
    router = router_with(route("POST", "/items", validator=validator))
    request = Request.build("POST", "/items", [("Content-Type", "text/plain")], b"{}")
    assert request.request is not None
    response = router.handle(request.request)
    assert response.status == 415
    assert b'"code":"unsupported_media_type"' in response.body


def test_a_body_route_requires_a_body():
    router = router_with(route("POST", "/items", validator=lambda payload: True))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b""
    ).request
    assert request is not None
    response = router.handle(request)
    assert response.status == 400
    assert b'"code":"missing_body"' in response.body


def test_invalid_json_is_refused_as_data():
    router = router_with(route("POST", "/items", validator=lambda payload: True))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b"{oops"
    ).request
    assert request is not None
    response = router.handle(request)
    assert response.status == 400
    assert b'"code":"invalid_json"' in response.body


def test_a_boolean_validator_accepts_or_refuses():
    router = router_with(route("POST", "/items", validator=lambda payload: True))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b"{}"
    ).request
    assert request is not None
    assert router.handle(request).status == 200

    refusing = router_with(route("POST", "/items", validator=lambda payload: False))
    response = refusing.handle(request)
    assert response.status == 422
    assert b'"code":"validation_failed"' in response.body


def test_a_duck_typed_validator_result_is_mapped():
    verdict = Verdict(False, errors=[Failure("items[2].name", "must be text")])
    router = router_with(route("POST", "/items", validator=lambda payload: verdict))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b"{}"
    ).request
    assert request is not None
    response = router.handle(request)
    assert response.status == 422
    assert b'"path":"items[2].name"' in response.body
    assert b'"message":"must be text"' in response.body


def test_a_duck_typed_validator_result_passes_its_value():
    verdict = Verdict(True, value={"clean": True})
    router = router_with(route("POST", "/items", validator=lambda payload: verdict))
    request = Request.build(
        "POST", "/items", [("Content-Type", "application/json")], b"{}"
    ).request
    assert request is not None
    response = router.handle(request)
    assert response.status == 200
    assert b'"clean":true' in response.body


def test_a_route_without_a_body_passes_none_to_the_handler():
    seen = {}

    def handler(request, params, body):
        seen["body"] = body
        return Response.json({"ok": True})

    router = router_with(Route("GET", "/", handler=handler))
    request = Request.build("GET", "/").request
    assert request is not None
    assert router.handle(request).status == 200
    assert seen["body"] is None
