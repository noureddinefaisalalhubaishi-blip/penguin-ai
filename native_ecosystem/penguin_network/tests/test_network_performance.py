"""Performance smoke test: the checks in front of a request stay cheap."""

import time

from penguin_network import DestinationPolicy, Request


def test_one_thousand_policy_checks_under_a_second():
    policy = DestinationPolicy(resolver=lambda host, port: ("93.184.216.34",))
    started = time.monotonic()
    for _ in range(1000):
        result = policy.check_url("https://example.com/items?tag=a")
        if not result.allowed:  # pragma: no cover - would be a bug
            raise AssertionError(result.error)
    elapsed = time.monotonic() - started
    assert elapsed < 1.0, f"1,000 policy checks took {elapsed:.3f}s"


def test_one_thousand_request_builds_under_a_second():
    started = time.monotonic()
    for _ in range(1000):
        result = Request.build(
            "POST",
            "https://example.com/items?tag=a",
            [("Content-Type", "application/json")],
            b'{"a":1}',
        )
        if not result.ok:  # pragma: no cover - would be a bug
            raise AssertionError(result.error)
    elapsed = time.monotonic() - started
    assert elapsed < 1.0, f"1,000 request builds took {elapsed:.3f}s"
