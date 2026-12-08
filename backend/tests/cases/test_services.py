"""Tests for the case lifecycle: events, recomputed deadlines and next steps."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from cases.models import Case, CaseCreate, CaseFacts, CaseKind, build_case
from cases.services import (
    CaseEventCreate,
    CaseEventError,
    available_actions,
    case_json,
    compute_deadlines,
    record_event,
)
from legal.escalation import InvalidTransitionError

NOW = datetime(2026, 12, 20, 5, 0, tzinfo=UTC)
TODAY = date(2026, 12, 20)


def make_case(kind: CaseKind = "rti_application", level: str = "central") -> Case:
    return build_case(
        "alice",
        CaseCreate.model_validate(
            {"kind": kind, "title": "Road repair", "language": "ta", "government_level": level}
        ),
        NOW,
    )


def event(action: str, on: str, **extra: object) -> CaseEventCreate:
    return CaseEventCreate.model_validate({"action": action, "on": on, **extra})


class TestComputeDeadlines:
    def test_nothing_filed_means_no_deadlines(self) -> None:
        assert compute_deadlines(CaseFacts(), "central").as_dates() == {}

    def test_an_rti_through_an_apio_about_life_or_liberty(self) -> None:
        facts = CaseFacts(rti_filed_on=date(2026, 12, 1), via_apio=True, life_or_liberty=True)

        dates = compute_deadlines(facts, "central").as_dates()

        assert dates["reply_due"] == date(2026, 12, 8)  # 48 hours + 5 days

    def test_a_grievance_with_the_appeal_window_unknown(self) -> None:
        facts = CaseFacts(grievance_filed_on=date(2026, 11, 1), closed_on=date(2026, 11, 15))

        dates = compute_deadlines(facts, "central").as_dates()

        assert dates == {"resolution_due": date(2026, 11, 22)}

    def test_a_cpgrams_appeal_without_the_grievance_dates(self) -> None:
        facts = CaseFacts(cpgrams_appeal_on=date(2026, 12, 1))

        assert compute_deadlines(facts, "central").as_dates() == {
            "appeal_decision_due": date(2026, 12, 31)
        }

    def test_a_first_appeal_without_the_rti_dates_at_state_level(self) -> None:
        facts = CaseFacts(first_appeal_on=date(2026, 12, 1))

        deadlines = compute_deadlines(facts, "state")

        assert "second_appeal_earliest_without_order" not in deadlines
        assert "State Information Commission" in deadlines["second_appeal_last_day"].rule

    def test_grievance_and_rti_deadlines_sit_side_by_side(self) -> None:
        facts = CaseFacts(grievance_filed_on=date(2026, 10, 1), rti_filed_on=date(2026, 11, 1))

        assert set(compute_deadlines(facts, "central").as_dates()) == {
            "resolution_due",
            "reply_due",
            "first_appeal_last_day",
        }


class TestRecordEvent:
    def test_filing_moves_the_stage_and_records_the_flags(self) -> None:
        case = record_event(
            make_case(),
            event("file_rti", "2026-12-01", via_apio=True, registration_no="R-9", note="By post"),
            now=NOW,
            today=TODAY,
        )

        assert case.status == "RTI_FILED"
        assert case.facts.via_apio is True
        assert case.facts.rti_registration_no == "R-9"
        assert case.deadlines["reply_due"] == date(2027, 1, 5)
        assert case.events[-1].model_dump() == {
            "at": NOW,
            "action": "file_rti",
            "detail": "By post",
            "on": date(2026, 12, 1),
        }

    def test_the_original_case_is_not_changed(self) -> None:
        original = make_case()

        record_event(original, event("file_rti", "2026-12-01"), now=NOW, today=TODAY)

        assert original.status == "DRAFT"
        assert original.facts == CaseFacts()

    def test_escalating_changes_the_document_kind(self) -> None:
        case = make_case("grievance")
        for action, on in (("file_grievance", "2026-10-01"), ("record_closure", "2026-10-20")):
            case = record_event(case, event(action, on), now=NOW, today=TODAY)
        assert case.kind == "grievance"

        case = record_event(case, event("file_rti", "2026-11-01"), now=NOW, today=TODAY)

        assert case.kind == "rti_application"
        assert case.filed_on == date(2026, 10, 1)

    def test_recording_a_fact_keeps_the_stage(self) -> None:
        case = record_event(make_case(), event("file_rti", "2026-12-01"), now=NOW, today=TODAY)

        case = record_event(case, event("record_transfer", "2026-12-04"), now=NOW, today=TODAY)

        assert case.status == "RTI_FILED"
        assert case.deadlines["transfer_due"] == date(2026, 12, 6)
        assert case.deadlines["reply_due"] == date(2027, 1, 3)

    def test_closing_a_draft_is_allowed(self) -> None:
        case = record_event(make_case(), event("close", "2026-12-20"), now=NOW, today=TODAY)

        assert case.status == "DONE"
        assert case.filed_on is None
        assert case.facts.finished_on == TODAY

    @pytest.mark.parametrize(
        ("action", "on", "error"),
        [
            ("file_rti", "2026-12-21", CaseEventError),
            ("file_grievance", "2026-12-01", InvalidTransitionError),
            ("record_faa_order", "2026-12-01", InvalidTransitionError),
        ],
    )
    def test_refusals(self, action: str, on: str, error: type[Exception]) -> None:
        with pytest.raises(error):
            record_event(make_case(), event(action, on), now=NOW, today=TODAY)


class TestDashboardJson:
    def test_available_actions_follow_the_stage(self) -> None:
        case = record_event(make_case(), event("file_rti", "2026-12-01"), now=NOW, today=TODAY)
        case = record_event(
            case, event("file_first_appeal", "2027-01-10"), now=NOW, today=date(2027, 1, 10)
        )

        assert available_actions(case) == [
            "file_second_appeal",
            "mark_resolved",
            "close",
            "record_faa_order",
        ]

    def test_missed_steps_are_flagged(self) -> None:
        case = record_event(make_case(), event("file_rti", "2026-09-01"), now=NOW, today=TODAY)

        step = case_json(case, TODAY)["next_steps"][0]

        assert step["last_day"] == "2026-10-31"
        assert step["missed"] is True
        assert step["days_left"] == -50

    def test_an_unverified_appeal_window_is_marked(self) -> None:
        case = make_case("grievance")
        for action, on in (("file_grievance", "2026-10-01"), ("record_closure", "2026-10-20")):
            case = record_event(case, event(action, on), now=NOW, today=TODAY)

        steps = case_json(case, TODAY)["next_steps"]

        assert [step["action"] for step in steps] == ["file_cpgrams_appeal", "file_rti"]
        assert steps[0]["verified"] is False
        assert steps[0]["last_day"] is None
        assert steps[0]["days_left"] is None
