"""Integration: one small route table, from request bytes to response bytes."""

import json

from penguin_api import (
    ErrorCode,
    Method,
    Request,
    Response,
    Route,
    Router,
    Status,
    error,
    status,
)


class Failure:
    def __init__(self, path, message):
        self.path = path
        self.message = message
        self.code = "test_rule"


class Verdict:
    def __init__(self, ok, value=None, errors=()):
        self.ok = ok
        self.value = value
        self.errors = tuple(errors)


def validate_item(payload):
    problems = []
    if not isinstance(payload, dict):
        return Verdict(False, errors=[Failure("", "must be a JSON object")])
    if not isinstance(payload.get("title"), str) or not payload["title"]:
        problems.append(Failure("title", "must be a non-empty string"))
    if not isinstance(payload.get("done"), bool):
        problems.append(Failure("done", "must be a boolean"))
    if problems:
        return Verdict(False, errors=problems)
    return Verdict(True, value={"title": payload["title"], "done": payload["done"]})


def health(request, params, body):
    return Response.json({"status": "ok"})


def create_item(request, params, body):
    return Response.json({"item": body}, status=int(Status.CREATED))


def read_item(request, params, body):
    return Response.json({"id": params["id"], "verbose": request.query.get("verbose")})


def tag_item(request, params, body):
    return Response.json(
        {"id": params["id"], "tags": list(request.query.get_all("tag"))}
    )


def build_app():
    router = Router.empty()
    router.add(Route(Method.GET, "/health", handler=health))
    router.add(
        Route(
            Method.POST,
            "/items",
            name="create_item",
            expects="a task item",
            validator=validate_item,
            handler=create_item,
        )
    )
    router.add(Route(Method.GET, "/items/{id}", handler=read_item))
    router.add(Route(Method.GET, "/items/{id}/tags", handler=tag_item))
    return router


def call(router, method, target, body=b"", headers=()):
    built = Request.build(method, target, headers, body)
    assert built.ok, built.errors
    assert built.request is not None
    return parse_response(router.handle(built.request).to_bytes())


def parse_response(wire):
    head, _, body = wire.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    version, code, reason = lines[0].split(" ", 2)
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(": ")
        headers[name.lower()] = value
    return {
        "version": version,
        "status": int(code),
        "reason": reason,
        "headers": headers,
        "body": json.loads(body) if body else None,
        "wire": wire,
    }


def test_health_route_end_to_end():
    response = call(build_app(), "GET", "/health")
    assert response["status"] == 200
    assert response["reason"] == "OK"
    assert response["body"] == {"status": "ok"}
    assert response["headers"]["content-type"].startswith("application/json")
    assert response["headers"]["content-length"] == str(
        len(b'{"status":"ok"}')
    )


def test_create_then_read_end_to_end():
    router = build_app()
    created = call(
        router,
        "POST",
        "/items",
        body=b'{"title": "Write tests", "done": false}',
        headers=((("Content-Type", "application/json")),),
    )
    assert created["status"] == 201
    assert created["body"] == {
        "item": {"title": "Write tests", "done": False}
    }
    read = call(router, "GET", "/items/7?verbose=yes")
    assert read["status"] == 200
    assert read["body"] == {"id": "7", "verbose": "yes"}


def test_multi_value_query_reaches_the_handler():
    response = call(build_app(), "GET", "/items/9/tags?tag=a&tag=b")
    assert response["status"] == 200
    assert response["body"] == {"id": "9", "tags": ["a", "b"]}


def test_unicode_path_parameter_is_decoded():
    request = Request.build("GET", "/items/%E4%BB%8A%E6%97%A5/tags")
    assert request.request is not None
    response = parse_response(build_app().handle(request.request).to_bytes())
    assert response["status"] == 200
    assert response["body"]["id"] == "今日"


def test_unknown_route_returns_the_error_shape():
    response = call(build_app(), "GET", "/missing")
    assert response["status"] == 404
    assert set(response["body"]["error"]) == {"code", "message", "path", "status"}
    assert response["body"]["error"]["code"] == "not_found"


def test_wrong_method_returns_405():
    response = call(build_app(), "DELETE", "/health")
    assert response["status"] == 405
    assert response["body"]["error"]["code"] == "method_not_allowed"


def test_invalid_body_returns_422_with_a_field_path():
    response = call(
        build_app(),
        "POST",
        "/items",
        body=b'{"title": "", "done": "no"}',
        headers=((("Content-Type", "application/json")),),
    )
    assert response["status"] == 422
    assert response["body"]["error"]["code"] == "validation_failed"
    assert response["body"]["error"]["path"] == "title"


def test_invalid_json_returns_400():
    response = call(
        build_app(),
        "POST",
        "/items",
        body=b"{bad",
        headers=((("Content-Type", "application/json")),),
    )
    assert response["status"] == 400
    assert response["body"]["error"]["code"] == "invalid_json"


def test_bad_request_target_is_refused_before_routing():
    built = Request.build("GET", "no-leading-slash")
    assert built.ok is False
    assert built.first_error is not None
    response = parse_response(Response.error(built.first_error).to_bytes())
    assert response["status"] == 400
    assert response["body"]["error"]["code"] == "invalid_target"


def test_status_helpers_agree_with_the_wire():
    response = call(build_app(), "GET", "/health")
    assert status.is_success(response["status"])
    assert response["reason"] == status.phrase(response["status"])


def test_error_constructor_and_response_agree():
    failure = error(ErrorCode.NOT_FOUND, "no route matches this path")
    assert failure.status == 404
    assert Response.error(failure).status == failure.status
