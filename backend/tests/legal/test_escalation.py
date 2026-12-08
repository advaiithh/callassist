"""Tests for the escalation state machine and next-step suggestions."""

from __future__ import annotations

from collections import deque
from datetime import date

import pytest

from legal.deadlines import grievance_deadlines, rti_deadlines
from legal.escalation import (
    TRANSITIONS,
    Action,
    InvalidTransitionError,
    Stage,
    allowed_actions,
    apply_action,
    next_steps,
)


def test_the_documented_ladder() -> None:
    stage = Stage.DRAFT
    for action, expected in [
        (Action.FILE_GRIEVANCE, Stage.GRIEVANCE_FILED),
        (Action.RECORD_CLOSURE, Stage.CLOSURE_CHECKED),
        (Action.FILE_CPGRAMS_APPEAL, Stage.CPGRAMS_APPEAL_FILED),
        (Action.FILE_RTI, Stage.RTI_FILED),
        (Action.FILE_FIRST_APPEAL, Stage.FIRST_APPEAL_FILED),
        (Action.FILE_SECOND_APPEAL, Stage.SECOND_APPEAL_FILED),
        (Action.MARK_RESOLVED, Stage.DONE),
    ]:
        stage = apply_action(stage, action)
        assert stage is expected


@pytest.mark.parametrize(
    ("stage", "action"),
    [
        (Stage.DRAFT, Action.RECORD_CLOSURE),
        (Stage.DRAFT, Action.MARK_RESOLVED),
        (Stage.GRIEVANCE_FILED, Action.FILE_FIRST_APPEAL),
        (Stage.RTI_FILED, Action.FILE_GRIEVANCE),
        (Stage.FIRST_APPEAL_FILED, Action.FILE_RTI),
        (Stage.DONE, Action.FILE_RTI),
        (Stage.DONE, Action.CLOSE),
    ],
)
def test_invalid_transitions_raise(stage: Stage, action: Action) -> None:
    with pytest.raises(InvalidTransitionError, match=stage.value):
        apply_action(stage, action)


def test_every_reachable_stage_can_reach_done() -> None:
    reachable = {Stage.DRAFT}
    queue = deque([Stage.DRAFT])
    while queue:
        current = queue.popleft()
        for action in allowed_actions(current):
            target = apply_action(current, action)
            if target not in reachable:
                reachable.add(target)
                queue.append(target)

    assert reachable == set(Stage)
    for stage in reachable - {Stage.DONE}:
        assert Stage.DONE in _reachable_from(stage), stage


def _reachable_from(start: Stage) -> set[Stage]:
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for (source, _action), target in TRANSITIONS.items():
            if source == current and target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def test_done_is_final() -> None:
    assert allowed_actions(Stage.DONE) == []


def test_rti_is_always_open_after_a_closure() -> None:
    assert Action.FILE_RTI in allowed_actions(Stage.CLOSURE_CHECKED)


class TestNextSteps:
    def test_grievance_filed_waits_for_closure(self) -> None:
        steps = next_steps(Stage.GRIEVANCE_FILED, grievance_deadlines(date(2026, 3, 1)))

        assert [step.action for step in steps] == [Action.RECORD_CLOSURE]

    def test_closure_checked_offers_appeal_then_rti(self) -> None:
        deadlines = grievance_deadlines(date(2026, 3, 1), closed_on=date(2026, 3, 10))

        steps = next_steps(Stage.CLOSURE_CHECKED, deadlines)

        assert [step.action for step in steps] == [Action.FILE_CPGRAMS_APPEAL, Action.FILE_RTI]
        assert steps[0].last_day is None
        assert steps[0].verified is False

    def test_closure_checked_with_a_configured_window(self) -> None:
        deadlines = grievance_deadlines(
            date(2026, 3, 1), closed_on=date(2026, 3, 10), appeal_window_days=30
        )

        appeal = next_steps(Stage.CLOSURE_CHECKED, deadlines)[0]

        assert appeal.last_day == date(2026, 4, 9)

    def test_cpgrams_appeal_then_rti_after_the_decision_date(self) -> None:
        deadlines = grievance_deadlines(
            date(2026, 3, 1), closed_on=date(2026, 3, 10), appeal_on=date(2026, 3, 12)
        )

        (step,) = next_steps(Stage.CPGRAMS_APPEAL_FILED, deadlines)

        assert step.action is Action.FILE_RTI
        assert step.earliest == date(2026, 4, 11)

    def test_rti_filed_suggests_first_appeal_with_dates(self) -> None:
        (step,) = next_steps(Stage.RTI_FILED, rti_deadlines(date(2026, 3, 1)))

        assert step.action is Action.FILE_FIRST_APPEAL
        assert step.earliest == date(2026, 3, 31)
        assert step.last_day == date(2026, 4, 30)
        assert step.missed(date(2026, 5, 1)) is True
        assert step.missed(date(2026, 4, 30)) is False

    def test_first_appeal_filed_uses_the_cic_early_date(self) -> None:
        deadlines = rti_deadlines(date(2026, 3, 1), first_appeal_on=date(2026, 5, 1))

        (step,) = next_steps(Stage.FIRST_APPEAL_FILED, deadlines)

        assert step.action is Action.FILE_SECOND_APPEAL
        assert step.earliest == date(2026, 6, 15)
        assert step.last_day == date(2026, 8, 29)

    def test_state_first_appeal_falls_back_to_the_faa_due_date(self) -> None:
        deadlines = rti_deadlines(date(2026, 3, 1), first_appeal_on=date(2026, 5, 1), level="state")

        (step,) = next_steps(Stage.FIRST_APPEAL_FILED, deadlines)

        assert step.earliest == date(2026, 5, 31)

    def test_second_appeal_waits_for_the_commission(self) -> None:
        (step,) = next_steps(Stage.SECOND_APPEAL_FILED, rti_deadlines(date(2026, 3, 1)))

        assert step.action is Action.MARK_RESOLVED
        assert step.missed(date(2030, 1, 1)) is False

    @pytest.mark.parametrize("stage", [Stage.DRAFT, Stage.DONE])
    def test_nothing_to_suggest(self, stage: Stage) -> None:
        assert next_steps(stage, rti_deadlines(date(2026, 3, 1))) == []
