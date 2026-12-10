"""Which deadline reminders are due today. Pure rules: the daily job only sends them.

A deadline is reminded in four bands: a week before, 3 days before, the day
before, and on the day. A reminder belongs to the first day of its band, so a
daily run sends exactly on days 7, 3, 1 and 0; if a run is missed, the next
run still sends that band (with the true number of days left) instead of
skipping it. Each reminder has a stable id, so it is never sent twice.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Final

from legal.deadlines import Actor, DeadlineSet
from legal.escalation import Stage

#: Days before the deadline that start each reminder band, nearest first.
BANDS: Final[tuple[int, ...]] = (0, 1, 3, 7)

#: The deadlines worth a reminder at each stage. Later rungs make earlier ones moot:
#: once a first appeal is filed, the first-appeal deadline needs no more reminders.
RELEVANT: Final[dict[Stage, tuple[str, ...]]] = {
    Stage.GRIEVANCE_FILED: ("resolution_due",),
    Stage.CLOSURE_CHECKED: ("appeal_last_day",),
    Stage.CPGRAMS_APPEAL_FILED: ("appeal_decision_due",),
    Stage.RTI_FILED: ("reply_due", "first_appeal_last_day"),
    Stage.FIRST_APPEAL_FILED: ("faa_decision_due", "second_appeal_last_day"),
}


@dataclass(frozen=True)
class Reminder:
    """One reminder to send about one deadline."""

    key: str
    due: date
    days_left: int
    band: int
    actor: Actor
    verified: bool

    @property
    def id(self) -> str:
        """Stable across runs; changes if the deadline itself moves."""
        return f"{self.key}:{self.due.isoformat()}:{self.band}"


def band_for(days_left: int) -> int | None:
    """The reminder band ``days_left`` falls in, or ``None`` (too early, or already past)."""
    return next((band for band in BANDS if 0 <= days_left <= band), None)


def due_reminders(
    stage: Stage,
    deadlines: DeadlineSet,
    today: date,
    *,
    reply_received: bool = False,
    faa_order_received: bool = False,
) -> Iterator[Reminder]:
    """Every reminder the case's stage and deadlines call for today."""
    keys = RELEVANT.get(stage, ())
    for deadline in deadlines:
        if deadline.key not in keys:
            continue
        if (deadline.key == "reply_due" and reply_received) or (
            deadline.key == "faa_decision_due" and faa_order_received
        ):
            continue
        days_left = (deadline.due - today).days
        band = band_for(days_left)
        if band is not None:
            yield Reminder(
                key=deadline.key,
                due=deadline.due,
                days_left=days_left,
                band=band,
                actor=deadline.actor,
                verified=deadline.verified,
            )
