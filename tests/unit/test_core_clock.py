"""The clock is injectable and a fixed clock only moves when a test moves it."""

from datetime import datetime, timedelta, timezone

import pytest

from core import Clock, FixedClock


def test_the_real_clock_is_aware_and_utc():
    now = Clock().now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_the_real_clock_moves_forward():
    clock = Clock()
    assert clock.monotonic() <= clock.monotonic()


def test_the_timestamp_is_iso_text_to_the_second():
    text = Clock().timestamp()
    assert "T" in text
    assert text.endswith("+00:00")
    assert len(text) == 25


def test_a_negative_sleep_is_refused():
    with pytest.raises(ValueError):
        Clock().sleep(-1)


def test_a_fixed_clock_does_not_move_by_itself():
    clock = FixedClock()
    first = clock.now()
    assert clock.now() == first
    assert clock.monotonic() == 0.0


def test_advance_moves_both_counters():
    clock = FixedClock()
    start = clock.now()
    clock.advance(30)
    assert clock.now() == start + timedelta(seconds=30)
    assert clock.monotonic() == 30.0


def test_sleep_on_a_fixed_clock_advances_it():
    clock = FixedClock()
    clock.sleep(5)
    assert clock.monotonic() == 5.0


def test_advance_refuses_a_negative_step():
    with pytest.raises(ValueError):
        FixedClock().advance(-1)


def test_a_fixed_clock_can_be_set_to_a_moment():
    moment = datetime(2030, 5, 4, 12, 0, tzinfo=timezone.utc)
    clock = FixedClock()
    clock.set(moment)
    assert clock.now() == moment


def test_a_naive_start_is_refused():
    with pytest.raises(ValueError):
        FixedClock(start=datetime(2024, 1, 1))


def test_a_naive_moment_is_refused():
    with pytest.raises(ValueError):
        FixedClock().set(datetime(2024, 1, 1))


def test_a_fixed_clock_is_a_clock():
    assert isinstance(FixedClock(), Clock)
