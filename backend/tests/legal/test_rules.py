"""Every statutory number in ``legal.rules`` matches BUILD_PROMPT section 6."""

from __future__ import annotations

import pytest

from legal import rules


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("RTI_REPLY_DAYS", 30),
        ("RTI_LIFE_OR_LIBERTY_HOURS", 48),
        ("RTI_APIO_EXTRA_DAYS", 5),
        ("RTI_TRANSFER_DAYS", 5),
        ("RTI_CENTRAL_FEE_RUPEES", 10),
        ("RTI_BPL_FEE_RUPEES", 0),
        ("RTI_FIRST_APPEAL_DAYS", 30),
        ("RTI_FAA_DECISION_DAYS", 30),
        ("RTI_FAA_DECISION_MAX_DAYS", 45),
        ("RTI_SECOND_APPEAL_DAYS", 90),
        ("RTI_CIC_EARLY_SECOND_APPEAL_DAYS", 45),
        ("PORTAL_TEXT_LIMIT", 3000),
        ("PORTAL_PDF_LIMIT_BYTES", 1_000_000),
        ("CPGRAMS_RESOLUTION_DAYS", 21),
        ("CPGRAMS_APPEAL_DECISION_DAYS", 30),
    ],
)
def test_statutory_numbers(name: str, expected: int) -> None:
    assert getattr(rules, name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("RTI_APPLICATION_SECTION", "Section 6(1)"),
        ("RTI_NO_REASON_SECTION", "Section 6(2)"),
        ("RTI_TRANSFER_SECTION", "Section 6(3)"),
        ("RTI_BPL_FEE_SECTION", "Section 7(5)"),
        ("RTI_FIRST_APPEAL_SECTION", "Section 19(1)"),
        ("RTI_FAA_DECISION_SECTION", "Section 19(6)"),
        ("RTI_SECOND_APPEAL_SECTION", "Section 19(3)"),
    ],
)
def test_section_citations(name: str, expected: str) -> None:
    assert getattr(rules, name) == expected


def test_apio_route_totals_35_days() -> None:
    assert rules.RTI_REPLY_DAYS + rules.RTI_APIO_EXTRA_DAYS == 35


def test_portal_allows_exactly_the_documented_punctuation() -> None:
    assert set(rules.PORTAL_ALLOWED_PUNCTUATION) == set(",.-_()/@:&?\\% ")


def test_cpgrams_exclusions() -> None:
    assert set(rules.CPGRAMS_EXCLUDED_MATTERS) == {"rti", "court", "religious", "service_matter"}


@pytest.mark.parametrize(
    "url",
    [rules.RTI_ONLINE_URL, rules.CIC_SECOND_APPEAL_URL, rules.CPGRAMS_URL, rules.LEGAL_AID_URL],
)
def test_official_urls_are_https(url: str) -> None:
    assert url.startswith("https://")
