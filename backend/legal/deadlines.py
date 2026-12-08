"""Statutory deadline engine for RTI and CPGRAMS cases.

Every date is computed from rules in ``legal.rules``. The result carries the
plain-language rule and the legal section, so the UI, reminder emails and
drafts can explain each date. Dates are calendar dates in India; the day of
the triggering event is excluded, so ``base + N days`` is the last day.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from legal import rules

Actor = Literal["authority", "citizen"]
"""Who must act by the date: the public authority, or the citizen (a "last day")."""

GovernmentLevel = Literal["central", "state", "unknown"]


class InconsistentDatesError(ValueError):
    """The dates given cannot all be true (for example, a reply before the filing)."""


@dataclass(frozen=True)
class Deadline:
    """One computed date with its legal basis."""

    key: str
    due: date
    actor: Actor
    rule: str
    section: str
    verified: bool = True


@dataclass(frozen=True)
class DeadlineSet:
    """The deadlines for one case, in chronological order of their triggers."""

    deadlines: tuple[Deadline, ...]

    def __iter__(self) -> Iterator[Deadline]:
        return iter(self.deadlines)

    def __contains__(self, key: object) -> bool:
        return any(deadline.key == key for deadline in self.deadlines)

    def __getitem__(self, key: str) -> Deadline:
        for deadline in self.deadlines:
            if deadline.key == key:
                return deadline
        raise KeyError(key)

    def get(self, key: str) -> Deadline | None:
        """Return the deadline called ``key``, or ``None``."""
        return next((deadline for deadline in self.deadlines if deadline.key == key), None)

    def as_dates(self) -> dict[str, date]:
        """``{key: date}``, the form stored on a ``Case``."""
        return {deadline.key: deadline.due for deadline in self.deadlines}


def _days(base: date, count: int) -> date:
    return base + timedelta(days=count)


def _require_not_before(
    later: date | None, earlier: date, later_name: str, earlier_name: str
) -> None:
    if later is not None and later < earlier:
        msg = f"{later_name} ({later}) cannot be before {earlier_name} ({earlier})."
        raise InconsistentDatesError(msg)


def _act(section: str) -> str:
    return f"{rules.RTI_ACT}, {section}"


def rti_deadlines(  # noqa: PLR0913 - each argument is one independent fact about the case
    filed_on: date,
    *,
    via_apio: bool = False,
    life_or_liberty: bool = False,
    transferred_on: date | None = None,
    reply_on: date | None = None,
    first_appeal_on: date | None = None,
    faa_order_on: date | None = None,
    level: GovernmentLevel = "central",
) -> DeadlineSet:
    """Compute every RTI deadline that the known dates make possible.

    ``filed_on`` is the date the public authority received the application.
    ``transferred_on`` is the date the receiving PIO got a Section 6(3) transfer.
    Missing later dates are simply not known yet; deadlines that depend on them
    are left out.
    """
    _require_not_before(transferred_on, filed_on, "transferred_on", "filed_on")
    _require_not_before(reply_on, filed_on, "reply_on", "filed_on")
    _require_not_before(first_appeal_on, filed_on, "first_appeal_on", "filed_on")
    if faa_order_on is not None and first_appeal_on is None:
        msg = "faa_order_on needs first_appeal_on: an order answers a first appeal."
        raise InconsistentDatesError(msg)
    if first_appeal_on is not None:
        _require_not_before(faa_order_on, first_appeal_on, "faa_order_on", "first_appeal_on")

    deadlines: list[Deadline] = []

    if transferred_on is not None:
        deadlines.append(
            Deadline(
                key="transfer_due",
                due=_days(filed_on, rules.RTI_TRANSFER_DAYS),
                actor="authority",
                rule="A PIO who does not hold the information must transfer the application "
                "within 5 days.",
                section=_act(rules.RTI_TRANSFER_SECTION),
            )
        )

    clock_start = transferred_on or filed_on
    apio_days = rules.RTI_APIO_EXTRA_DAYS if via_apio else 0
    if life_or_liberty:
        reply_due = _days(clock_start, rules.RTI_LIFE_OR_LIBERTY_HOURS // 24 + apio_days)
        reply_rule = "Information concerning life or liberty is due within 48 hours."
    else:
        reply_due = _days(clock_start, rules.RTI_REPLY_DAYS + apio_days)
        reply_rule = "The PIO must reply within 30 days of receiving the application."
    if via_apio:
        reply_rule += " 5 days are added because it was submitted through an Assistant PIO."
    if transferred_on is not None:
        reply_rule += " The clock restarted when the receiving PIO got the transfer."
    reply_section = _act(rules.RTI_REPLY_SECTION)
    if via_apio:
        reply_section += f" and {rules.RTI_APIO_SECTION}"
    deadlines.append(
        Deadline(
            key="reply_due",
            due=reply_due,
            actor="authority",
            rule=reply_rule,
            section=reply_section,
        )
    )

    if reply_on is not None:
        appeal_base, appeal_rule = reply_on, "File a first appeal within 30 days of the reply."
    else:
        appeal_base = reply_due
        appeal_rule = (
            "No reply by the due date counts as refusal: file a first appeal within 30 days "
            "of the date the reply was due."
        )
    deadlines.append(
        Deadline(
            key="first_appeal_last_day",
            due=_days(appeal_base, rules.RTI_FIRST_APPEAL_DAYS),
            actor="citizen",
            rule=appeal_rule,
            section=_act(rules.RTI_FIRST_APPEAL_SECTION),
        )
    )

    if first_appeal_on is not None:
        deadlines.extend(_first_appeal_deadlines(first_appeal_on, faa_order_on, level))

    return DeadlineSet(tuple(deadlines))


def first_appeal_deadlines(
    first_appeal_on: date,
    *,
    faa_order_on: date | None = None,
    level: GovernmentLevel = "central",
) -> DeadlineSet:
    """Deadlines for a first appeal when the RTI application's own dates are unknown.

    Used when a citizen starts partway up the ladder, with a first appeal
    already filed.
    """
    _require_not_before(faa_order_on, first_appeal_on, "faa_order_on", "first_appeal_on")
    return DeadlineSet(tuple(_first_appeal_deadlines(first_appeal_on, faa_order_on, level)))


def _first_appeal_deadlines(
    first_appeal_on: date, faa_order_on: date | None, level: GovernmentLevel
) -> list[Deadline]:
    faa_due = _days(first_appeal_on, rules.RTI_FAA_DECISION_DAYS)
    commission = "the State Information Commission" if level == "state" else "the CIC"
    deadlines = [
        Deadline(
            key="faa_decision_due",
            due=faa_due,
            actor="authority",
            rule="The First Appellate Authority must decide within 30 days.",
            section=_act(rules.RTI_FAA_DECISION_SECTION),
        ),
        Deadline(
            key="faa_decision_max",
            due=_days(first_appeal_on, rules.RTI_FAA_DECISION_MAX_DAYS),
            actor="authority",
            rule="With written reasons, the First Appellate Authority may take up to 45 days.",
            section=_act(rules.RTI_FAA_DECISION_SECTION),
        ),
    ]
    if faa_order_on is None and level == "central":
        deadlines.append(
            Deadline(
                key="second_appeal_earliest_without_order",
                due=_days(first_appeal_on, rules.RTI_CIC_EARLY_SECOND_APPEAL_DAYS),
                actor="citizen",
                rule="If the First Appellate Authority has not decided, the CIC accepts a "
                "second appeal from 45 days after the first appeal.",
                section="CIC second-appeal guidelines",
            )
        )
    if faa_order_on is not None:
        base, rule = (
            faa_order_on,
            f"File a second appeal to {commission} within 90 days of the order.",
        )
    else:
        # Counted from the 30-day due date, not the 45-day maximum: the earlier,
        # safer last day for the citizen (docs/DECISIONS.md, D-032).
        base = faa_due
        rule = (
            f"No order by the due date: file a second appeal to {commission} within 90 days "
            "of the date the order was due."
        )
    deadlines.append(
        Deadline(
            key="second_appeal_last_day",
            due=_days(base, rules.RTI_SECOND_APPEAL_DAYS),
            actor="citizen",
            rule=rule,
            section=_act(rules.RTI_SECOND_APPEAL_SECTION),
        )
    )
    return deadlines


def grievance_deadlines(
    filed_on: date,
    *,
    closed_on: date | None = None,
    appeal_on: date | None = None,
    appeal_window_days: int | None = None,
    appeal_window_verified: bool = False,
) -> DeadlineSet:
    """Compute CPGRAMS deadlines.

    The window for filing an appeal is not confirmed (BUILD_PROMPT section 6).
    Pass it from ``legal/data/cpgrams.json``. When it is unknown, no
    ``appeal_last_day`` is produced; the UI says to check with the authority.
    """
    _require_not_before(closed_on, filed_on, "closed_on", "filed_on")
    _require_not_before(appeal_on, filed_on, "appeal_on", "filed_on")
    if closed_on is not None:
        _require_not_before(appeal_on, closed_on, "appeal_on", "closed_on")

    deadlines = [
        Deadline(
            key="resolution_due",
            due=_days(filed_on, rules.CPGRAMS_RESOLUTION_DAYS),
            actor="authority",
            rule="The ministry or department should resolve the grievance within 21 days.",
            section=rules.CPGRAMS_GUIDELINES,
        )
    ]
    if closed_on is not None and appeal_window_days is not None:
        deadlines.append(
            Deadline(
                key="appeal_last_day",
                due=_days(closed_on, appeal_window_days),
                actor="citizen",
                rule=f"Appeal to the Nodal Appellate Authority within {appeal_window_days} days "
                "of the closure.",
                section=rules.CPGRAMS_GUIDELINES,
                verified=appeal_window_verified,
            )
        )
    if appeal_on is not None:
        deadlines.extend(cpgrams_appeal_deadlines(appeal_on))
    return DeadlineSet(tuple(deadlines))


def cpgrams_appeal_deadlines(appeal_on: date) -> DeadlineSet:
    """The decision date for a CPGRAMS appeal (also used when the grievance dates are unknown)."""
    return DeadlineSet(
        (
            Deadline(
                key="appeal_decision_due",
                due=_days(appeal_on, rules.CPGRAMS_APPEAL_DECISION_DAYS),
                actor="authority",
                rule="The Nodal Appellate Authority must decide the appeal within 30 days.",
                section=rules.CPGRAMS_GUIDELINES,
            ),
        )
    )
