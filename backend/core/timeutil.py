"""Timestamps that sort correctly everywhere.

* ``UtcDateTime`` always serialises to a fixed-width UTC string
  (``2026-12-08T08:30:04.000123Z``), so comparing the stored strings (as
  Firestore ``order_by`` does) gives the same order as comparing the datetimes.
* ``utc_now()`` never returns the same value twice in one process, so two
  records created in the same clock tick still have a strict order. Windows'
  system clock can be as coarse as about 15 ms.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import PlainSerializer

_ISO_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def format_utc(value: datetime) -> str:
    """Format an aware datetime as fixed-width ISO-8601 UTC."""
    return value.astimezone(UTC).strftime(_ISO_FORMAT)


UtcDateTime = Annotated[datetime, PlainSerializer(format_utc, return_type=str, when_used="json")]


class _MonotonicUtcClock:
    """Wall-clock UTC time, nudged forward by a microsecond whenever it would repeat."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = datetime.min.replace(tzinfo=UTC)

    def now(self) -> datetime:
        with self._lock:
            current = datetime.now(UTC)
            if current <= self._last:
                current = self._last + timedelta(microseconds=1)
            self._last = current
            return current

    def reset(self) -> None:
        """Forget the last time handed out (tests that freeze time far ahead call this)."""
        with self._lock:
            self._last = datetime.min.replace(tzinfo=UTC)


_clock = _MonotonicUtcClock()


def utc_now() -> datetime:
    """Return the current UTC time, strictly later than any earlier call in this process."""
    return _clock.now()


def reset_clock() -> None:
    """Let ``utc_now()`` follow real (or frozen) time again; for test isolation only."""
    _clock.reset()
