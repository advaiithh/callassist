"""Tests for personal-data masking (40+ cases, mixed scripts, exact round trip)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ai.redact import (
    normalise_digits,
    redact,
    restore,
    verhoeff_check_digit,
    verhoeff_valid,
)


def aadhaar(prefix: str) -> str:
    """A checksum-valid 12-digit number from an 11-digit prefix (not a real Aadhaar)."""
    return prefix + verhoeff_check_digit(prefix)


VALID_AADHAAR = aadhaar("23456789012")
INVALID_AADHAAR = VALID_AADHAAR[:-1] + str((int(VALID_AADHAAR[-1]) + 1) % 10)
DEVANAGARI = str.maketrans("0123456789", "०१२३४५६७८९")
TAMIL = str.maketrans("0123456789", "௦௧௨௩௪௫௬௭௮௯")


@pytest.mark.parametrize(
    ("text", "label"),
    [
        # Aadhaar (checksum-valid only)
        (f"My Aadhaar is {VALID_AADHAAR}", "AADHAAR"),
        (f"Aadhaar {VALID_AADHAAR[:4]} {VALID_AADHAAR[4:8]} {VALID_AADHAAR[8:]}", "AADHAAR"),
        (f"Aadhaar {VALID_AADHAAR[:4]}-{VALID_AADHAAR[4:8]}-{VALID_AADHAAR[8:]}", "AADHAAR"),
        (f"आधार {VALID_AADHAAR.translate(DEVANAGARI)} है", "AADHAAR"),
        (f"ஆதார் {VALID_AADHAAR.translate(TAMIL)}", "AADHAAR"),
        # PAN
        ("PAN ABCDE1234F please", "PAN"),
        ("pan abcde1234f", "PAN"),
        ("(BNZPM2501F)", "PAN"),
        # Phones
        ("call 9876543210", "PHONE"),
        ("call +91 9876543210", "PHONE"),
        ("call +91-98765-43210", "PHONE"),
        ("call 91 98765 43210", "PHONE"),
        ("call 098765 43210", "PHONE"),
        ("call 0091 9876543210", "PHONE"),
        ("फ़ोन ९८७६५४३२१० पर", "PHONE"),
        ("தொலைபேசி ௯௮௭௬௫௪௩௨௧௦", "PHONE"),
        ("mobile:6000000001.", "PHONE"),
        # Emails
        ("mail asha.devi@example.org now", "EMAIL"),
        ("ASHA_99+rti@mail.co.in", "EMAIL"),
        ("मेल a.b@c.in", "EMAIL"),
        # Accounts and unchecked long numbers
        ("account 123456789", "ACCOUNT"),
        ("account 001234567890123", "ACCOUNT"),
        (f"number {INVALID_AADHAAR}", "ACCOUNT"),
        ("A/c no. 5011 is short but 50110012345678 is not", "ACCOUNT"),
        ("खाता १२३४५६७८९०१२३", "ACCOUNT"),
        # PIN codes
        ("Madurai 625001", "PIN"),
        ("Madurai - 625 001", "PIN"),
        ("पिन ११०००१", "PIN"),
        ("PIN:400001,", "PIN"),
    ],
)
def test_masks_each_kind(text: str, label: str) -> None:
    masked, vault = redact(text)

    assert f"[{label}_0]" in masked
    assert list(vault) == [f"[{label}_0]"]
    assert restore(masked, vault) == text


@pytest.mark.parametrize(
    "text",
    [
        "The order is dated 12/03/2025.",
        "Dates: 12-03-2025, 12.03.2025 and 2025-03-12.",
        "Financial year 2024-25 and 2025-2026.",
        "Meeting at 10:30 on 1 April.",
        "Rs 150000 was sanctioned.",
        "₹ 250000 was spent and INR 300000 approved.",
        "rupees 100000 only",
        "Amount 1,50,000 paid.",
        "Section 6(1) and Section 19(3) of the RTI Act, 2005.",
        "Grievance DARPG/E/2026/0004567 was closed.",
        "Ward 12, house 45, 3rd cross.",
        "20250312 is not a number we mask (8 digits).",
        "मार्च २०२६ से पेंशन बंद है",
    ],
)
def test_no_false_positives(text: str) -> None:
    masked, vault = redact(text)

    assert vault == {}
    assert masked == text


def test_several_values_in_one_text() -> None:
    text = f"Ph 9876543210, alt 9123456789, mail a@b.in, Aadhaar {VALID_AADHAAR}, PIN 625001"

    masked, vault = redact(text)

    assert masked == "Ph [PHONE_0], alt [PHONE_1], mail [EMAIL_0], Aadhaar [AADHAAR_0], PIN [PIN_0]"
    assert restore(masked, vault) == text


def test_same_value_reuses_its_placeholder() -> None:
    masked, vault = redact("9876543210 and again 9876543210")

    assert masked == "[PHONE_0] and again [PHONE_0]"
    assert len(vault) == 1


def test_vault_carries_across_conversation_turns() -> None:
    first, vault = redact("my number is 9876543210")
    second, vault = redact("second number 9123456789, first was 9876543210", vault)

    assert first == "my number is [PHONE_0]"
    assert second == "second number [PHONE_1], first was [PHONE_0]"


def test_input_vault_is_not_modified() -> None:
    original = {"[PHONE_0]": "9876543210"}

    redact("new 9123456789", original)

    assert original == {"[PHONE_0]": "9876543210"}


def test_restore_leaves_unknown_placeholders() -> None:
    assert restore("call [PHONE_7] or [NAME_0]", {"[PHONE_0]": "x"}) == "call [PHONE_7] or [NAME_0]"


def test_original_script_digits_come_back_exactly() -> None:
    text = "नंबर ९८७६५४३२१० है"

    masked, vault = redact(text)

    assert masked == "नंबर [PHONE_0] है"
    assert vault["[PHONE_0]"] == "९८७६५४३२१०"


def test_normalise_digits_keeps_length() -> None:
    text = "१२३ ௧௨௩ ১২৩ abc"

    assert normalise_digits(text) == "123 123 123 abc"
    assert len(normalise_digits(text)) == len(text)


def test_verhoeff() -> None:
    assert verhoeff_valid("2363")  # textbook example: 236 -> check digit 3
    assert verhoeff_check_digit("236") == "3"
    assert not verhoeff_valid("2364")
    assert verhoeff_valid(VALID_AADHAAR)
    assert not verhoeff_valid(INVALID_AADHAAR)


@given(st.text(max_size=300))
def test_round_trip_is_exact_for_any_text(text: str) -> None:
    masked, vault = redact(text)

    assert restore(masked, vault) == text


@given(
    st.lists(
        st.sampled_from(
            ["9876543210", "a@b.in", "ABCDE1234F", "625001", "words", " ", "\n", "पेंशन"]
        ),
        max_size=20,
    )
)
def test_round_trip_with_many_values(parts: list[str]) -> None:
    text = " ".join(parts)

    masked, vault = redact(text)

    assert restore(masked, vault) == text
    for value in ("9876543210", "a@b.in", "ABCDE1234F"):
        assert value not in masked
