"""Performance smoke test: the simple path must stay cheap."""

import time

from penguin_validator import Validator, integer, mapping, string, validate


def test_one_hundred_thousand_simple_validations_under_two_seconds():
    validator = Validator(string(min_length=1, max_length=64))
    started = time.perf_counter()
    for _ in range(100_000):
        result = validator.validate("hello")
        if not result.ok:  # pragma: no cover - would mean the test is wrong
            raise AssertionError(result.errors)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"100,000 validations took {elapsed:.3f}s"


def test_a_small_composed_payload_stays_cheap():
    rule = mapping(
        required=["name", "age"],
        fields={
            "name": string(min_length=1, max_length=32),
            "age": integer(min_value=0, max_value=120),
        },
    )
    started = time.perf_counter()
    for _ in range(10_000):
        assert validate(rule, {"name": "Ada", "age": 36}).ok
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"10,000 composed validations took {elapsed:.3f}s"
