"""The escalation ladder as a strict state machine (BUILD_PROMPT section 6)::

    GRIEVANCE_FILED -> (closed) -> CLOSURE_CHECKED
       |- resolved -> DONE
       '- not resolved / transferred / generic -> CPGRAMS_APPEAL_FILED
             |- resolved -> DONE
             '- not resolved -> RTI_FILED  (file notings and action taken on grievance no. X)
                   -> FIRST_APPEAL_FILED -> SECOND_APPEAL_FILED -> DONE

A case may also start partway up the ladder: a citizen who comes with an RTI
in mind starts at ``RTI_FILED``. A citizen can mark the case resolved, or close
it, at any stage. Every other move raises ``InvalidTransitionError``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from legal.deadlines import DeadlineSet


class Stage(StrEnum):
    """Where a case stands."""

    DRAFT = "DRAFT"
    GRIEVANCE_FILED = "GRIEVANCE_FILED"
    CLOSURE_CHECKED = "CLOSURE_CHECKED"
    CPGRAMS_APPEAL_FILED = "CPGRAMS_APPEAL_FILED"
    RTI_FILED = "RTI_FILED"
    FIRST_APPEAL_FILED = "FIRST_APPEAL_FILED"
    SECOND_APPEAL_FILED = "SECOND_APPEAL_FILED"
    DONE = "DONE"


class Action(StrEnum):
    """What the citizen records."""

    FILE_GRIEVANCE = "file_grievance"
    RECORD_CLOSURE = "record_closure"
    FILE_CPGRAMS_APPEAL = "file_cpgrams_appeal"
    FILE_RTI = "file_rti"
    FILE_FIRST_APPEAL = "file_first_appeal"
    FILE_SECOND_APPEAL = "file_second_appeal"
    MARK_RESOLVED = "mark_resolved"
    CLOSE = "close"


class InvalidTransitionError(ValueError):
    """The action is not allowed from the current stage."""


_FILED_STAGES = (
    Stage.GRIEVANCE_FILED,
    Stage.CLOSURE_CHECKED,
    Stage.CPGRAMS_APPEAL_FILED,
    Stage.RTI_FILED,
    Stage.FIRST_APPEAL_FILED,
    Stage.SECOND_APPEAL_FILED,
)

TRANSITIONS: dict[tuple[Stage, Action], Stage] = {
    # Entry points: a case can start at any rung.
    (Stage.DRAFT, Action.FILE_GRIEVANCE): Stage.GRIEVANCE_FILED,
    (Stage.DRAFT, Action.FILE_CPGRAMS_APPEAL): Stage.CPGRAMS_APPEAL_FILED,
    (Stage.DRAFT, Action.FILE_RTI): Stage.RTI_FILED,
    (Stage.DRAFT, Action.FILE_FIRST_APPEAL): Stage.FIRST_APPEAL_FILED,
    (Stage.DRAFT, Action.FILE_SECOND_APPEAL): Stage.SECOND_APPEAL_FILED,
    (Stage.DRAFT, Action.CLOSE): Stage.DONE,
    # The ladder.
    (Stage.GRIEVANCE_FILED, Action.RECORD_CLOSURE): Stage.CLOSURE_CHECKED,
    (Stage.CLOSURE_CHECKED, Action.FILE_CPGRAMS_APPEAL): Stage.CPGRAMS_APPEAL_FILED,
    # RTI is always open, even when the CPGRAMS appeal window is unknown or over.
    (Stage.CLOSURE_CHECKED, Action.FILE_RTI): Stage.RTI_FILED,
    (Stage.CPGRAMS_APPEAL_FILED, Action.FILE_RTI): Stage.RTI_FILED,
    (Stage.RTI_FILED, Action.FILE_FIRST_APPEAL): Stage.FIRST_APPEAL_FILED,
    (Stage.FIRST_APPEAL_FILED, Action.FILE_SECOND_APPEAL): Stage.SECOND_APPEAL_FILED,
    # Leaving the ladder from any filed stage.
    **{(stage, Action.MARK_RESOLVED): Stage.DONE for stage in _FILED_STAGES},
    **{(stage, Action.CLOSE): Stage.DONE for stage in _FILED_STAGES},
}


def apply_action(stage: Stage, action: Action) -> Stage:
    """Return the stage after ``action``, or raise ``InvalidTransitionError``."""
    try:
        return TRANSITIONS[(stage, action)]
    except KeyError:
        msg = f"Cannot {action.value.replace('_', ' ')} when the case is {stage.value}."
        raise InvalidTransitionError(msg) from None


def allowed_actions(stage: Stage) -> list[Action]:
    """Actions allowed from ``stage``, in ladder order."""
    return [action for (from_stage, action) in TRANSITIONS if from_stage == stage]


@dataclass(frozen=True)
class NextStep:
    """A suggested next action with the dates that bound it."""

    action: Action
    rule: str
    earliest: date | None = None
    last_day: date | None = None
    verified: bool = True

    def missed(self, today: date) -> bool:
        """True when the last valid day has passed."""
        return self.last_day is not None and today > self.last_day


def _due(deadlines: DeadlineSet, key: str) -> date | None:
    deadline = deadlines.get(key)
    return deadline.due if deadline else None


def _after_grievance(_deadlines: DeadlineSet) -> list[NextStep]:
    return [
        NextStep(
            Action.RECORD_CLOSURE,
            "When the grievance is closed, check whether the reply really solves it.",
        )
    ]


def _after_closure(deadlines: DeadlineSet) -> list[NextStep]:
    appeal = deadlines.get("appeal_last_day")
    return [
        NextStep(
            Action.FILE_CPGRAMS_APPEAL,
            "If the closure did not solve the problem, appeal to the Nodal Appellate "
            "Authority. Check the time limit with the authority.",
            last_day=appeal.due if appeal else None,
            verified=appeal.verified if appeal else False,
        ),
        NextStep(
            Action.FILE_RTI,
            "Ask under RTI for the file notings and the action taken on your grievance.",
        ),
    ]


def _after_cpgrams_appeal(deadlines: DeadlineSet) -> list[NextStep]:
    return [
        NextStep(
            Action.FILE_RTI,
            "If the appeal is not decided in 30 days, or does not solve the problem, ask "
            "under RTI for the action taken on your grievance.",
            earliest=_due(deadlines, "appeal_decision_due"),
        )
    ]


def _after_rti(deadlines: DeadlineSet) -> list[NextStep]:
    return [
        NextStep(
            Action.FILE_FIRST_APPEAL,
            "If the reply is late, incomplete or refuses information, file a first appeal.",
            earliest=_due(deadlines, "reply_due"),
            last_day=_due(deadlines, "first_appeal_last_day"),
        )
    ]


def _after_first_appeal(deadlines: DeadlineSet) -> list[NextStep]:
    earliest = _due(deadlines, "second_appeal_earliest_without_order") or _due(
        deadlines, "faa_decision_due"
    )
    return [
        NextStep(
            Action.FILE_SECOND_APPEAL,
            "If the First Appellate Authority does not decide, or its order does not help, "
            "file a second appeal to the Information Commission.",
            earliest=earliest,
            last_day=_due(deadlines, "second_appeal_last_day"),
        )
    ]


def _after_second_appeal(_deadlines: DeadlineSet) -> list[NextStep]:
    return [
        NextStep(
            Action.MARK_RESOLVED,
            "Wait for the Information Commission's hearing and decision.",
        )
    ]


_NEXT_STEPS: dict[Stage, Callable[[DeadlineSet], list[NextStep]]] = {
    Stage.GRIEVANCE_FILED: _after_grievance,
    Stage.CLOSURE_CHECKED: _after_closure,
    Stage.CPGRAMS_APPEAL_FILED: _after_cpgrams_appeal,
    Stage.RTI_FILED: _after_rti,
    Stage.FIRST_APPEAL_FILED: _after_first_appeal,
    Stage.SECOND_APPEAL_FILED: _after_second_appeal,
}


def next_steps(stage: Stage, deadlines: DeadlineSet) -> list[NextStep]:
    """Suggest what the citizen can do next, most important first."""
    builder = _NEXT_STEPS.get(stage)
    return builder(deadlines) if builder else []
