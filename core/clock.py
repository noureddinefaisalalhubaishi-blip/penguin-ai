"""One clock object, injectable and fixable in tests.

Nothing else in the code reads the wall clock directly. A component that needs
the time takes a clock, so a test can fix it and a run is reproducible.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone


class Clock:
    """The real clock: UTC wall time and a monotonic counter."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("seconds must not be negative")
        time.sleep(seconds)

    def timestamp(self) -> str:
        """The wall time as ISO text, to the second, in UTC."""
        return self.now().isoformat(timespec="seconds")


class FixedClock(Clock):
    """A clock that only moves when a test moves it."""

    def __init__(self, start: datetime | None = None, monotonic: float = 0.0):
        self._now = start or datetime(2024, 1, 1, tzinfo=timezone.utc)
        if self._now.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        self._monotonic = float(monotonic)

    def now(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._monotonic

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)

    def advance(self, seconds: float) -> datetime:
        if seconds < 0:
            raise ValueError("seconds must not be negative")
        self._now = self._now + timedelta(seconds=seconds)
        self._monotonic += seconds
        return self._now

    def set(self, moment: datetime) -> None:
        if moment.tzinfo is None:
            raise ValueError("moment must be timezone-aware")
        self._now = moment
