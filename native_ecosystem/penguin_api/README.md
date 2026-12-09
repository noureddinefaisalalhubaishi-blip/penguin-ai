# penguin_api

Native request/response vocabulary for PENGUIN AI: the shapes a caller sends,
the shapes that come back, and the rules for both. No storage, no sockets, no
model calls, and no import of another native tool.

## Purpose

- Define requests: method, path, query, headers, body bytes, limits.
- Define responses: status, headers, body, and one JSON path.
- Define one error shape with a stable code and its HTTP status.
- Match method plus path pattern, with build-time checks on the route table.

## Standard library only

`http`, `json`, `typing`, `dataclasses`, `enum`, `re`, `urllib.parse`. No
FastAPI, Uvicorn, Pydantic, HTTPX or other package. The code is deterministic:
no clock, no randomness, no filesystem, no network.

## Public API

```python
from penguin_api import Request, Response, Route, Router, Method, ErrorCode
from penguin_api import error, json_dumps, json_loads

built = Request.build("GET", "/items/3?tag=a&tag=b")
request = built.request          # None when built.ok is False
request.path                     # "/items/3"
request.query.get_all("tag")     # ("a", "b")
request.headers.get("content-type")
```

A route table, with validation injected as a callable:

```python
def validate_item(payload):
    if isinstance(payload, dict) and isinstance(payload.get("title"), str):
        return True
    return False

def create(request, params, body):
    return Response.json({"item": body}, status=201)

router = Router.empty()
router.add(Route(Method.POST, "/items", name="create_item",
                 expects="a task item", validator=validate_item,
                 handler=create))

built = Request.build("POST", "/items",
                      [("Content-Type", "application/json")],
                      b'{"title": "Write tests"}')
response = router.handle(built.request)
response.status                  # 201
response.to_bytes()              # complete HTTP/1.1 message
```

The router answers with data, never an exception, for a missing route, a wrong
method, a bad body, or a route that declares a body but has no validator. A
handler that raises is a programmer bug and propagates.

Errors all share one shape:

```python
failure = error(ErrorCode.NOT_FOUND, "no route matches this path")
failure.to_dict()
# {"code": "not_found", "message": "...", "path": None, "status": 404}
Response.error(failure).body
# {"error": {"code": "not_found", "message": "...", "path": null, "status": 404}}
```

JSON helpers are deterministic: sorted keys, fixed separators, no non-finite
numbers. `json_loads` caps size before parsing and reports bad input as data.

Validation is never imported. The router calls `validator(payload)` and accepts
either a boolean or any object with `ok`, `value` and `errors` (each error with
`path`, `code`, `message`). A failed validation becomes a `422` with code
`validation_failed` and the field path.

## Limits

| Limit | Default | Where |
|---|---|---|
| body size | 1 MiB | `RequestLimits.max_body_bytes`, checked before parsing |
| headers | 64 entries, 8 KiB | `RequestLimits` |
| header value | visible text only | CR, LF, NUL refused |
| query parameters | 64, 8 KiB | `RequestLimits` |
| path | 2048 bytes | `RequestLimits.max_path_bytes` |
| route segments | 16 | build time |
| JSON body | 1 MiB, 64 levels | `json_loads` |
| response body | 8 MiB | `Response` |

Percent escapes are checked for shape; a bad escape is an error. Invalid UTF-8
becomes U+FFFD and never raises. An encoded slash may not create a path
segment, and `.`/`..` segments are refused before routing, so traversal cannot
match a route.

## Deliberately not here

- No socket, no listener, no request parsing from a raw HTTP stream; that is
  `penguin_server`.
- No HTTP client; that is `penguin_network`.
- No validation rules; the validator is injected, not imported.
- No storage, no model calls, no logging, no authentication scheme.
- No file uploads, streaming bodies, multipart forms, cookies, compression,
  CORS, or content negotiation.
- No middleware chain: a handler returns one response.

## Modules and tests

`errors.py` (codes and error shape), `status.py` (status vocabulary),
`method.py`, `headers.py`, `query.py`, `jsonio.py`, `request.py`,
`response.py`, `routing.py`.

```
python -m pytest native_ecosystem/penguin_api/tests -q
```

The suite covers every public type at its limits, an end-to-end route table,
invalid and hostile input, and a performance smoke test of 100,000 matches and
100,000 request builds.
