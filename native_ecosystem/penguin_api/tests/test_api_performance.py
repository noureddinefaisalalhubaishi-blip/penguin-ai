"""Performance smoke tests: the simple paths must stay cheap."""

import time

from penguin_api import APIError, Method, Request, Response, Route, Router


def build_router():
    router = Router.empty()
    for index in range(8):
        router.add(
            Route(
                Method.GET,
                f"/items{index}/{{id}}",
                handler=lambda request, params, body: Response.json(params),
            )
        )
    return router


def test_one_hundred_thousand_route_matches_under_two_seconds():
    router = build_router()
    started = time.perf_counter()
    for _ in range(100_000):
        match = router.match("GET", "/items7/42")
        if isinstance(match, APIError):  # pragma: no cover - would be a bug
            raise AssertionError(match)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"100,000 matches took {elapsed:.3f}s"


def test_one_hundred_thousand_request_builds_under_two_seconds():
    started = time.perf_counter()
    for _ in range(100_000):
        result = Request.build("GET", "/items/42?tag=a&tag=b")
        if not result.ok:  # pragma: no cover - would be a bug
            raise AssertionError(result.errors)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"100,000 builds took {elapsed:.3f}s"
