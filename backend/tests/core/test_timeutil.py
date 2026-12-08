"""Tests for ``core.timeutil``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from core import timeutil
from core.timeutil import UtcDateTime, format_utc, utc_now


class Stamped(BaseModel):
    at: UtcDateTime


def test_format_is_fixed_width_utc() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))

    assert format_utc(datetime(2026, 12, 8, 14, 0, tzinfo=ist)) == "2026-12-08T08:30:00.000000Z"


def test_json_dump_uses_the_fixed_format() -> None:
    dumped = Stamped(at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)).model_dump(mode="json")

    assert dumped == {"at": "2026-01-02T03:04:05.000000Z"}


def test_string_order_matches_time_order() -> None:
    whole = Stamped(at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)).model_dump(mode="json")["at"]
    later = Stamped(at=datetime(2026, 1, 1, 0, 0, 0, 1, tzinfo=UTC)).model_dump(mode="json")["at"]

    assert whole < later


def test_round_trip() -> None:
    original = Stamped(at=datetime(2026, 5, 6, 7, 8, 9, 123456, tzinfo=UTC))

    assert Stamped.model_validate(original.model_dump(mode="json")) == original


def test_utc_now_never_repeats(monkeypatch: pytest.MonkeyPatch) -> None:
    frozen = datetime(2026, 1, 1, tzinfo=UTC)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> FrozenDatetime:  # noqa: ARG003
            return cls.fromtimestamp(frozen.timestamp(), tz=UTC)

    monkeypatch.setattr(timeutil, "_clock", timeutil._MonotonicUtcClock())
    monkeypatch.setattr(timeutil, "datetime", FrozenDatetime)

    first, second, third = utc_now(), utc_now(), utc_now()

    assert first < second < third
    assert second - first == timedelta(microseconds=1)
