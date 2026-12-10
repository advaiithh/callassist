"""Tests for the deterministic next step after a closure reply, and the RTI reply flags."""

from __future__ import annotations

from datetime import date

import pytest

from legal.closure import VERDICTS, decide_after_closure
from legal.deadlines import DeadlineSet, grievance_deadlines
from legal.escalation import Action, InvalidTransitionError, Stage
from legal.rti_reply import ReplyFacts, review_reply

TODAY = date(2026, 12, 10)
FILED = date(2026, 11, 1)
CLOSED = date(2026, 11, 20)

WINDOWS = {
    # The CPGRAMS appeal window is not confirmed: no appeal_last_day at all.
    "unknown": grievance_deadlines(FILED, closed_on=CLOSED),
    "open": grievance_deadlines(
        FILED, closed_on=CLOSED, appeal_window_days=30, appeal_window_verified=True
    ),
    "passed": grievance_deadlines(
        FILED, closed_on=CLOSED, appeal_window_days=10, appeal_window_verified=True
    ),
}

EXPECTED: dict[tuple[str, Stage, str], tuple[Action | None, tuple[Action, ...]]] = {}
for _verdict in VERDICTS:
    for _window in WINDOWS:
        for _stage in (Stage.GRIEVANCE_FILED, Stage.CLOSURE_CHECKED):
            if _verdict == "unclear":
                EXPECTED[_verdict, _stage, _window] = (None, ())
            elif _verdict == "resolved":
                EXPECTED[_verdict, _stage, _window] = (Action.MARK_RESOLVED, ())
            elif _window == "passed":
                EXPECTED[_verdict, _stage, _window] = (Action.FILE_RTI, ())
            else:
                EXPECTED[_verdict, _stage, _window] = (
                    Action.FILE_CPGRAMS_APPEAL,
                    (Action.FILE_RTI,),
                )
        if _verdict == "unclear":
            EXPECTED[_verdict, Stage.CPGRAMS_APPEAL_FILED, _window] = (None, ())
        elif _verdict == "resolved":
            EXPECTED[_verdict, Stage.CPGRAMS_APPEAL_FILED, _window] = (Action.MARK_RESOLVED, ())
        else:
            EXPECTED[_verdict, Stage.CPGRAMS_APPEAL_FILED, _window] = (Action.FILE_RTI, ())


class TestDecideAfterClosure:
    @pytest.mark.parametrize(("verdict", "stage", "window"), sorted(EXPECTED, key=str))
    def test_every_verdict_stage_and_window(self, verdict: str, stage: Stage, window: str) -> None:
        decision = decide_after_closure(
            verdict,  # type: ignore[arg-type]
            stage=stage,
            deadlines=WINDOWS[window],
            today=TODAY,
        )

        assert (decision.primary, decision.alternatives) == EXPECTED[verdict, stage, window]
        assert decision.verdict == verdict
        assert decision.rule

    def test_an_open_window_gives_the_last_day(self) -> None:
        decision = decide_after_closure(
            "transferred", stage=Stage.GRIEVANCE_FILED, deadlines=WINDOWS["open"], today=TODAY
        )

        assert decision.last_day == date(2026, 12, 20)
        assert decision.verified is True

    def test_an_unknown_window_is_marked_unverified(self) -> None:
        decision = decide_after_closure(
            "generic_reply",
            stage=Stage.GRIEVANCE_FILED,
            deadlines=WINDOWS["unknown"],
            today=TODAY,
        )

        assert decision.last_day is None
        assert decision.verified is False
        assert "not confirmed" in decision.rule

    @pytest.mark.parametrize(
        "stage", [Stage.DRAFT, Stage.RTI_FILED, Stage.FIRST_APPEAL_FILED, Stage.DONE]
    )
    def test_other_stages_cannot_check_a_closure(self, stage: Stage) -> None:
        with pytest.raises(InvalidTransitionError):
            decide_after_closure("resolved", stage=stage, deadlines=DeadlineSet(()), today=TODAY)


DUE = date(2026, 12, 1)
FAA = "If not satisfied, appeal to the First Appellate Authority, Director (Admin)."


def review(
    text: str, facts: ReplyFacts | None = None, reply_on: date | None = None
) -> tuple[str, ...]:
    return review_reply(
        text, facts or ReplyFacts(faa_details_present=True), reply_on=reply_on, reply_due=DUE,
        today=TODAY,
    ).codes  # fmt: skip


class TestReviewReply:
    def test_a_complete_reply_on_time_has_no_grounds(self) -> None:
        result = review_reply(
            f"Copies enclosed. {FAA}",
            ReplyFacts(faa_details_present=True, items_answered=(True, True)),
            reply_on=date(2026, 11, 20),
            reply_due=DUE,
            today=TODAY,
        )

        assert result.codes == ()
        assert result.appeal_advised is False

    @pytest.mark.parametrize(
        "text",
        [
            "Exempt under Section 8 of the Act.",
            "Denied u/s 8.",
            "Refused under Sec. 8.",
            "Exempt under 8(1) of the RTI Act.",
        ],
    )
    def test_section_8_without_a_clause(self, text: str) -> None:
        codes = review(f"{text} {FAA}", ReplyFacts(refusal=True, gives_reasons=True))

        assert codes == ("refusal_without_clause",)

    @pytest.mark.parametrize("clause", ["8(1)(j)", "8 (1) (d)", "Section 8(1)(e)"])
    def test_a_named_clause_is_accepted(self, clause: str) -> None:
        codes = review(f"Exempt under {clause}: personal information. {FAA}",
                       ReplyFacts(refusal=True, gives_reasons=True))  # fmt: skip

        assert codes == ()

    def test_a_refusal_without_reasons(self) -> None:
        codes = review(f"The information cannot be given. {FAA}",
                       ReplyFacts(refusal=True, gives_reasons=False))  # fmt: skip

        assert codes == ("refusal_without_reasons",)

    def test_unanswered_items_are_numbered(self) -> None:
        result = review_reply(
            f"Items 1 and 3 enclosed. {FAA}",
            ReplyFacts(items_answered=(True, False, True, False)),
            reply_on=None,
            reply_due=DUE,
            today=TODAY,
        )

        assert result.codes == ("partial_reply",)
        assert "item(s) 2, 4" in result.flags[0].ground

    def test_an_outright_refusal_is_not_also_partial(self) -> None:
        facts = ReplyFacts(refusal=True, gives_reasons=True, items_answered=(False, False))

        codes = review(f"Refused. {FAA}", facts)

        assert "partial_reply" not in codes

    def test_missing_appellate_details(self) -> None:
        codes = review("Copies enclosed.", ReplyFacts(faa_details_present=False))

        assert codes == ("missing_faa_details",)
        assert review("Copies enclosed.", ReplyFacts(faa_details_present=True)) == ()

    def test_a_late_reply_cites_section_7_6(self) -> None:
        result = review_reply(
            f"Copies enclosed. {FAA}",
            ReplyFacts(),
            reply_on=date(2026, 12, 5),
            reply_due=DUE,
            today=TODAY,
        )

        assert result.codes == ("late_reply",)
        assert "Section 7(6)" in result.flags[0].ground
        assert "05-12-2026" in result.flags[0].ground

    def test_no_reply_after_the_due_date_is_a_deemed_refusal(self) -> None:
        result = review_reply("", ReplyFacts(), reply_on=None, reply_due=DUE, today=TODAY)

        assert result.codes == ("no_reply",)
        assert "Section 7(2)" in result.flags[0].ground

    def test_no_reply_before_the_due_date_is_not_a_ground(self) -> None:
        assert (
            review_reply(
                "  ", ReplyFacts(), reply_on=None, reply_due=DUE, today=date(2026, 11, 20)
            ).codes
            == ()
        )

    def test_grounds_cite_the_act(self) -> None:
        result = review_reply(
            "Exempt under Section 8.",
            ReplyFacts(refusal=True, gives_reasons=False),
            reply_on=None,
            reply_due=DUE,
            today=TODAY,
        )

        assert result.codes == (
            "refusal_without_clause",
            "refusal_without_reasons",
            "missing_faa_details",
        )
        assert all(
            flag.section.startswith("Right to Information Act, 2005") for flag in result.flags
        )
