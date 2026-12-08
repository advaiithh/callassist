"""Table-driven and property tests for the deadline engine."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from legal.deadlines import (
    DeadlineSet,
    InconsistentDatesError,
    cpgrams_appeal_deadlines,
    first_appeal_deadlines,
    grievance_deadlines,
    rti_deadlines,
)

D = date


class TestRtiReply:
    @pytest.mark.parametrize(
        ("kwargs", "expected"),
        [
            ({}, D(2026, 3, 31)),  # 30 days from 1 March
            ({"via_apio": True}, D(2026, 4, 5)),  # +5 days: 35 in total
            ({"life_or_liberty": True}, D(2026, 3, 3)),  # 48 hours
            ({"life_or_liberty": True, "via_apio": True}, D(2026, 3, 8)),
            ({"transferred_on": D(2026, 3, 4)}, D(2026, 4, 3)),  # clock restarts at new PIO
        ],
    )
    def test_reply_due(self, kwargs: dict[str, object], expected: date) -> None:
        result = rti_deadlines(D(2026, 3, 1), **kwargs)  # type: ignore[arg-type]

        assert result["reply_due"].due == expected
        assert result["reply_due"].actor == "authority"

    def test_reply_cites_section_7_and_mentions_apio(self) -> None:
        plain = rti_deadlines(D(2026, 3, 1))["reply_due"]
        apio = rti_deadlines(D(2026, 3, 1), via_apio=True)["reply_due"]

        assert plain.section.endswith("Section 7(1)")
        assert "Section 5(2)" in apio.section
        assert "Assistant PIO" in apio.rule

    def test_transfer_due_within_five_days(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), transferred_on=D(2026, 3, 4))

        assert result["transfer_due"].due == D(2026, 3, 6)
        assert result["transfer_due"].section.endswith("Section 6(3)")
        assert "restarted" in result["reply_due"].rule

    def test_no_transfer_deadline_without_a_transfer(self) -> None:
        assert "transfer_due" not in rti_deadlines(D(2026, 3, 1))


class TestFirstAppeal:
    def test_counted_from_the_reply(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), reply_on=D(2026, 3, 20))

        assert result["first_appeal_last_day"].due == D(2026, 4, 19)
        assert result["first_appeal_last_day"].actor == "citizen"

    def test_deemed_refusal_counts_from_the_due_date(self) -> None:
        result = rti_deadlines(D(2026, 3, 1))

        assert result["first_appeal_last_day"].due == D(2026, 4, 30)
        assert "refusal" in result["first_appeal_last_day"].rule
        assert result["first_appeal_last_day"].section.endswith("Section 19(1)")


class TestFaaAndSecondAppeal:
    def test_faa_30_and_45_days(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), first_appeal_on=D(2026, 5, 1))

        assert result["faa_decision_due"].due == D(2026, 5, 31)
        assert result["faa_decision_max"].due == D(2026, 6, 15)
        assert result["faa_decision_due"].section.endswith("Section 19(6)")

    def test_second_appeal_90_days_from_the_order(self) -> None:
        result = rti_deadlines(
            D(2026, 3, 1), first_appeal_on=D(2026, 5, 1), faa_order_on=D(2026, 5, 20)
        )

        assert result["second_appeal_last_day"].due == D(2026, 8, 18)
        assert result["second_appeal_last_day"].section.endswith("Section 19(3)")
        assert "second_appeal_earliest_without_order" not in result

    def test_no_order_counts_from_the_30_day_due_date(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), first_appeal_on=D(2026, 5, 1))

        assert result["second_appeal_last_day"].due == D(2026, 5, 31) + timedelta(days=90)
        assert "No order" in result["second_appeal_last_day"].rule

    def test_cic_accepts_a_second_appeal_45_days_after_the_first(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), first_appeal_on=D(2026, 5, 1))

        assert result["second_appeal_earliest_without_order"].due == D(2026, 6, 15)
        assert "CIC" in result["second_appeal_last_day"].rule

    def test_state_cases_use_the_sic_and_have_no_cic_early_rule(self) -> None:
        result = rti_deadlines(D(2026, 3, 1), first_appeal_on=D(2026, 5, 1), level="state")

        assert "second_appeal_earliest_without_order" not in result
        assert "State Information Commission" in result["second_appeal_last_day"].rule


class TestStartingPartwayUp:
    def test_first_appeal_alone_matches_the_full_rti_computation(self) -> None:
        full = rti_deadlines(D(2026, 3, 1), first_appeal_on=D(2026, 5, 1))
        alone = first_appeal_deadlines(D(2026, 5, 1))

        assert alone.as_dates() == {
            key: due for key, due in full.as_dates().items() if key in alone
        }
        assert "reply_due" not in alone

    def test_first_appeal_alone_with_an_order(self) -> None:
        result = first_appeal_deadlines(D(2026, 5, 1), faa_order_on=D(2026, 5, 20), level="state")

        assert result["second_appeal_last_day"].due == D(2026, 8, 18)

    def test_first_appeal_alone_rejects_an_order_before_the_appeal(self) -> None:
        with pytest.raises(InconsistentDatesError):
            first_appeal_deadlines(D(2026, 5, 1), faa_order_on=D(2026, 4, 30))

    def test_cpgrams_appeal_alone(self) -> None:
        assert cpgrams_appeal_deadlines(D(2026, 3, 1)).as_dates() == {
            "appeal_decision_due": D(2026, 3, 31)
        }


class TestCalendarEdges:
    @pytest.mark.parametrize(
        ("filed", "reply_due"),
        [
            (D(2028, 2, 1), D(2028, 3, 2)),  # leap year: February has 29 days
            (D(2027, 2, 1), D(2027, 3, 3)),  # common year
            (D(2026, 1, 31), D(2026, 3, 2)),  # month end
            (D(2026, 12, 15), D(2027, 1, 14)),  # year end
        ],
    )
    def test_reply_due_across_months(self, filed: date, reply_due: date) -> None:
        assert rti_deadlines(filed)["reply_due"].due == reply_due


class TestValidation:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"reply_on": D(2026, 2, 28)},
            {"transferred_on": D(2026, 2, 28)},
            {"first_appeal_on": D(2026, 2, 28)},
            {"faa_order_on": D(2026, 5, 1)},
            {"first_appeal_on": D(2026, 5, 1), "faa_order_on": D(2026, 4, 30)},
        ],
    )
    def test_impossible_dates_are_rejected(self, kwargs: dict[str, date]) -> None:
        with pytest.raises(InconsistentDatesError):
            rti_deadlines(D(2026, 3, 1), **kwargs)  # type: ignore[arg-type]


class TestDeadlineSet:
    def test_lookup_helpers(self) -> None:
        result = rti_deadlines(D(2026, 3, 1))

        assert "reply_due" in result
        assert result.get("missing") is None
        with pytest.raises(KeyError):
            result["missing"]
        assert [deadline.key for deadline in result] == ["reply_due", "first_appeal_last_day"]
        assert result.as_dates() == {
            "reply_due": D(2026, 3, 31),
            "first_appeal_last_day": D(2026, 4, 30),
        }


class TestGrievance:
    def test_resolution_due_in_21_days(self) -> None:
        result = grievance_deadlines(D(2026, 3, 1))

        assert result["resolution_due"].due == D(2026, 3, 22)
        assert "August 2024" in result["resolution_due"].section

    def test_appeal_window_is_omitted_while_unknown(self) -> None:
        result = grievance_deadlines(D(2026, 3, 1), closed_on=D(2026, 3, 15))

        assert "appeal_last_day" not in result

    def test_configured_appeal_window_is_marked_unverified(self) -> None:
        result = grievance_deadlines(D(2026, 3, 1), closed_on=D(2026, 3, 15), appeal_window_days=30)

        assert result["appeal_last_day"].due == D(2026, 4, 14)
        assert result["appeal_last_day"].verified is False

    def test_appeal_decision_due_in_30_days(self) -> None:
        result = grievance_deadlines(
            D(2026, 3, 1), closed_on=D(2026, 3, 15), appeal_on=D(2026, 3, 20)
        )

        assert result["appeal_decision_due"].due == D(2026, 4, 19)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"closed_on": D(2026, 2, 1)},
            {"appeal_on": D(2026, 2, 1)},
            {"closed_on": D(2026, 3, 10), "appeal_on": D(2026, 3, 5)},
        ],
    )
    def test_impossible_dates_are_rejected(self, kwargs: dict[str, date]) -> None:
        with pytest.raises(InconsistentDatesError):
            grievance_deadlines(D(2026, 3, 1), **kwargs)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- properties

dates = st.dates(min_value=D(2000, 1, 1), max_value=D(2090, 12, 31))
gaps = st.integers(min_value=0, max_value=400)


@given(filed=dates, apio=st.booleans(), urgent=st.booleans(), reply_gap=st.none() | gaps)
def test_every_rti_deadline_is_after_filing(
    filed: date, apio: bool, urgent: bool, reply_gap: int | None
) -> None:
    reply_on = filed + timedelta(days=reply_gap) if reply_gap is not None else None

    result = rti_deadlines(filed, via_apio=apio, life_or_liberty=urgent, reply_on=reply_on)

    assert all(deadline.due > filed for deadline in result)


@given(filed=dates, appeal_gap=gaps, order_gap=st.none() | gaps, state=st.booleans())
def test_second_appeal_is_always_after_the_first(
    filed: date, appeal_gap: int, order_gap: int | None, state: bool
) -> None:
    first_appeal_on = filed + timedelta(days=appeal_gap)
    faa_order_on = first_appeal_on + timedelta(days=order_gap) if order_gap is not None else None

    result: DeadlineSet = rti_deadlines(
        filed,
        first_appeal_on=first_appeal_on,
        faa_order_on=faa_order_on,
        level="state" if state else "central",
    )

    assert result["second_appeal_last_day"].due > first_appeal_on
    assert result["faa_decision_max"].due > result["faa_decision_due"].due > first_appeal_on


@given(filed=dates, closed_gap=st.none() | gaps, window=st.none() | st.integers(1, 120))
def test_every_grievance_deadline_is_after_filing(
    filed: date, closed_gap: int | None, window: int | None
) -> None:
    closed_on = filed + timedelta(days=closed_gap) if closed_gap is not None else None

    result = grievance_deadlines(filed, closed_on=closed_on, appeal_window_days=window)

    assert all(deadline.due > filed for deadline in result)
