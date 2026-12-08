"""Tests for RTI fee statements."""

from __future__ import annotations

from legal.data import StatePortal, find_state
from legal.fees import fee_info


def test_bpl_applicants_pay_nothing_under_section_7_5() -> None:
    info = fee_info("state", is_bpl=True, state=find_state("Bihar"))

    assert info.amount_rupees == 0
    assert "Section 7(5)" in info.statement
    assert info.verified is True


def test_central_fee_is_rs_10() -> None:
    info = fee_info("central", is_bpl=False)

    assert info.amount_rupees == 10
    assert "Rs 10" in info.statement
    assert "RTI Rules, 2012" in info.statement


def test_unverified_state_fee_names_no_amount() -> None:
    info = fee_info("state", is_bpl=False, state=find_state("Kerala"))

    assert info.amount_rupees is None
    assert info.verified is False
    assert "Kerala" in info.statement


def test_unknown_level_without_a_state() -> None:
    info = fee_info("unknown", is_bpl=False)

    assert info.verified is False
    assert "this public authority" in info.statement


def test_a_verified_state_fee_is_used() -> None:
    kerala = find_state("Kerala")
    assert kerala is not None
    verified = StatePortal.model_validate(
        {**kerala.model_dump(), "rti_fee_rupees": 10, "verified": True}
    )

    info = fee_info("state", is_bpl=False, state=verified)

    assert info.amount_rupees == 10
    assert info.verified is True
    assert "Rs 10 prescribed by Kerala" in info.statement
