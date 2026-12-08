"""Case lifecycle: record what happened, then recompute deadlines and next steps.

The citizen records events ("I filed it on 3 December", "the reply came").
``legal.escalation`` decides whether a move up the ladder is allowed, and
``legal.deadlines`` turns the recorded dates into statutory deadlines. Nothing
here is typed in by hand or decided by an AI.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from cases.models import Case, CaseEvent, CaseFacts, CaseKind, GovernmentLevel
from legal.data import load_cpgrams_config
from legal.deadlines import (
    Deadline,
    DeadlineSet,
    InconsistentDatesError,
    cpgrams_appeal_deadlines,
    first_appeal_deadlines,
    grievance_deadlines,
    rti_deadlines,
)
from legal.escalation import (
    Action,
    InvalidTransitionError,
    NextStep,
    Stage,
    allowed_actions,
    apply_action,
    next_steps,
)


class RecordedFact(StrEnum):
    """Things that happen without moving the case up the ladder."""

    RECORD_TRANSFER = "record_transfer"
    RECORD_REPLY = "record_reply"
    RECORD_FAA_ORDER = "record_faa_order"


#: The stage in which each fact can be recorded.
FACT_STAGE: dict[RecordedFact, Stage] = {
    RecordedFact.RECORD_TRANSFER: Stage.RTI_FILED,
    RecordedFact.RECORD_REPLY: Stage.RTI_FILED,
    RecordedFact.RECORD_FAA_ORDER: Stage.FIRST_APPEAL_FILED,
}

#: The document a filing action files.
KIND_FOR_ACTION: dict[Action, CaseKind] = {
    Action.FILE_GRIEVANCE: "grievance",
    Action.FILE_CPGRAMS_APPEAL: "cpgrams_appeal",
    Action.FILE_RTI: "rti_application",
    Action.FILE_FIRST_APPEAL: "first_appeal",
    Action.FILE_SECOND_APPEAL: "second_appeal",
}

_KIND_NAME: dict[str, str] = {
    "grievance": "grievance",
    "cpgrams_appeal": "CPGRAMS appeal",
    "rti_application": "RTI application",
    "first_appeal": "first appeal",
    "second_appeal": "second appeal",
}


class CaseEventError(ValueError):
    """The event cannot be recorded as given. The message is safe to show the citizen."""


class CaseEventCreate(BaseModel):
    """Body of ``POST /api/cases/{id}/events/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: Action | RecordedFact
    #: The day it happened, in India.
    on: date
    registration_no: str | None = Field(default=None, min_length=1, max_length=60)
    #: RTI only: submitted through an Assistant PIO (5 more days for the reply).
    via_apio: bool = False
    #: RTI only: the information concerns someone's life or liberty (48-hour reply).
    life_or_liberty: bool = False
    note: str = Field(default="", max_length=300)


def compute_deadlines(facts: CaseFacts, level: GovernmentLevel) -> DeadlineSet:
    """Every deadline the recorded dates make possible."""
    found: list[Deadline] = []
    if facts.grievance_filed_on is not None:
        config = load_cpgrams_config()
        found += grievance_deadlines(
            facts.grievance_filed_on,
            closed_on=facts.closed_on,
            appeal_on=facts.cpgrams_appeal_on,
            appeal_window_days=config.appeal_filing_window_days,
            appeal_window_verified=config.verified,
        )
    elif facts.cpgrams_appeal_on is not None:
        found += cpgrams_appeal_deadlines(facts.cpgrams_appeal_on)
    if facts.rti_filed_on is not None:
        found += rti_deadlines(
            facts.rti_filed_on,
            via_apio=facts.via_apio,
            life_or_liberty=facts.life_or_liberty,
            transferred_on=facts.transferred_on,
            reply_on=facts.reply_on,
            first_appeal_on=facts.first_appeal_on,
            faa_order_on=facts.faa_order_on,
            level=level,
        )
    elif facts.first_appeal_on is not None:
        found += first_appeal_deadlines(
            facts.first_appeal_on, faa_order_on=facts.faa_order_on, level=level
        )
    return DeadlineSet(tuple(found))


def _known_dates(facts: CaseFacts) -> list[date]:
    return [value for value in facts.model_dump().values() if isinstance(value, date)]


def _apply_filing(facts: CaseFacts, event: CaseEventCreate) -> None:
    on, number = event.on, event.registration_no
    match event.action:
        case Action.FILE_GRIEVANCE:
            facts.grievance_filed_on = on
            facts.grievance_registration_no = number
        case Action.RECORD_CLOSURE:
            facts.closed_on = on
        case Action.FILE_CPGRAMS_APPEAL:
            facts.cpgrams_appeal_on = on
        case Action.FILE_RTI:
            facts.rti_filed_on = on
            facts.rti_registration_no = number
            facts.via_apio = event.via_apio
            facts.life_or_liberty = event.life_or_liberty
        case Action.FILE_FIRST_APPEAL:
            facts.first_appeal_on = on
        case Action.FILE_SECOND_APPEAL:
            facts.second_appeal_on = on
        case _:  # MARK_RESOLVED and CLOSE
            facts.finished_on = on


def _apply_fact(facts: CaseFacts, fact: RecordedFact, on: date) -> None:
    match fact:
        case RecordedFact.RECORD_TRANSFER:
            facts.transferred_on = on
        case RecordedFact.RECORD_REPLY:
            facts.reply_on = on
        case RecordedFact.RECORD_FAA_ORDER:
            facts.faa_order_on = on


def _check_entry(case: Case, action: Action) -> None:
    """A draft must be filed as the document it is."""
    expected = KIND_FOR_ACTION.get(action)
    if Stage(case.status) is Stage.DRAFT and expected is not None and expected != case.kind:
        name = _KIND_NAME[case.kind]
        msg = f"This draft is a {name}. Record it as filed as a {name}."
        raise InvalidTransitionError(msg)


def record_event(case: Case, event: CaseEventCreate, *, now: datetime, today: date) -> Case:
    """Return the case after ``event``, with its deadlines recomputed.

    Raises ``InvalidTransitionError`` when the move is not allowed from the
    case's stage, and ``CaseEventError`` when the date does not fit.
    """
    if event.on > today:
        msg = "That date is in the future. Please check it."
        raise CaseEventError(msg)
    stage = Stage(case.status)
    facts = case.facts.model_copy()
    kind = case.kind
    if isinstance(event.action, RecordedFact):
        if FACT_STAGE[event.action] is not stage:
            msg = f"Cannot {event.action.value.replace('_', ' ')} when the case is {stage.value}."
            raise InvalidTransitionError(msg)
        _apply_fact(facts, event.action, event.on)
        new_stage = stage
    else:
        _check_entry(case, event.action)
        new_stage = apply_action(stage, event.action)
        known = _known_dates(case.facts)
        if known and event.on < max(known):
            msg = "That date is before an earlier step of this case. Please check it."
            raise CaseEventError(msg)
        _apply_filing(facts, event)
        kind = KIND_FOR_ACTION.get(event.action, kind)

    try:
        deadlines = compute_deadlines(facts, case.government_level)
    except InconsistentDatesError as exc:
        msg = "These dates do not fit together. Please check them."
        raise CaseEventError(msg) from exc

    filing = event.action in KIND_FOR_ACTION
    updated = case.model_copy(
        deep=True,
        update={
            "status": new_stage.value,
            "kind": kind,
            "facts": facts,
            "deadlines": deadlines.as_dates(),
            "updated_at": now,
            "filed_on": case.filed_on or (event.on if filing else None),
            "registration_no": event.registration_no or case.registration_no,
            "events": [
                *case.events,
                CaseEvent(at=now, action=event.action.value, detail=event.note, on=event.on),
            ],
        },
    )
    return Case.model_validate(updated.model_dump())


def available_actions(case: Case) -> list[str]:
    """What the citizen can record next, in ladder order."""
    stage = Stage(case.status)
    actions: list[str] = []
    for action in allowed_actions(stage):
        expected = KIND_FOR_ACTION.get(action)
        if stage is Stage.DRAFT and expected is not None and expected != case.kind:
            continue
        actions.append(action.value)
    actions += [fact.value for fact, fact_stage in FACT_STAGE.items() if fact_stage is stage]
    return actions


def _days_left(due: date | None, today: date) -> int | None:
    return (due - today).days if due is not None else None


def _step_json(step: NextStep, today: date) -> dict[str, Any]:
    return {
        "action": step.action.value,
        "rule": step.rule,
        "earliest": step.earliest.isoformat() if step.earliest else None,
        "last_day": step.last_day.isoformat() if step.last_day else None,
        "verified": step.verified,
        "missed": step.missed(today),
        "days_left": _days_left(step.last_day, today),
    }


def case_json(case: Case, today: date) -> dict[str, Any]:
    """The stored case plus everything the dashboard computes from it."""
    deadlines = compute_deadlines(case.facts, case.government_level)
    stage = Stage(case.status)
    return {
        **case.to_store(),
        "deadline_details": [
            {
                "key": deadline.key,
                "due": deadline.due.isoformat(),
                "actor": deadline.actor,
                "rule": deadline.rule,
                "section": deadline.section,
                "verified": deadline.verified,
                "days_left": _days_left(deadline.due, today),
            }
            for deadline in deadlines
        ],
        "next_steps": [_step_json(step, today) for step in next_steps(stage, deadlines)],
        "allowed_actions": available_actions(case),
    }
