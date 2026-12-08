"""Tests for RTI Online portal sanitising."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from legal import rules
from legal.portal import OVERFLOW_NOTE, portal_ready

ALLOWED = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    + rules.PORTAL_ALLOWED_PUNCTUATION
    + "\n"
)


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("Copies of the \u201cfile notings\u201d", "Copies of the file notings"),
        ("pages 1\u20135 \u2014 all", "pages 1-5 - all"),
        ("and so on\u2026", "and so on..."),
        ("Fee\u00a0paid: \u20b9 10", "Fee paid: Rs 10"),
        ("Caf\u00e9 on M.G.\tRoad", "Cafe on M.G. Road"),
        (
            "Section 6(1) & 7(5)? 100% sure @ office/desk",
            "Section 6(1) & 7(5)? 100% sure @ office/desk",
        ),
        ("C:\\files\\notes_v2", "C:\\files\\notes_v2"),
    ],
)
def test_transliterates_then_strips(raw: str, clean: str) -> None:
    assert portal_ready(raw).text == clean


def test_reports_each_removed_character_once() -> None:
    result = portal_ready("Say \u201chi\u201d! #1 #2 \u0928\u092e\u0938\u094d\u0924\u0947")

    assert result.removed_chars[:3] == ('"', "!", "#")
    assert result.text == "Say hi 1 2"


def test_keeps_line_breaks_and_tidies_whitespace() -> None:
    result = portal_ready("1. First   item  \r\n\r\n\r\n\r\n2. Second item\r")

    assert result.text == "1. First item\n\n2. Second item"
    assert result.needs_pdf_attachment is False
    assert result.length == len(result.text)


def test_long_text_is_cut_at_a_line_boundary_with_a_note() -> None:
    lines = [
        f"{index}. Certified copy of record number {index:04d} of the office"
        for index in range(1, 200)
    ]

    result = portal_ready("\n".join(lines))

    assert result.needs_pdf_attachment is True
    assert result.length <= rules.PORTAL_TEXT_LIMIT
    assert result.text.endswith(OVERFLOW_NOTE)
    body = result.text.removesuffix(OVERFLOW_NOTE).rstrip()
    assert body.split("\n")[-1] in lines, "the cut never splits a line"


def test_one_long_line_is_cut_at_a_word_boundary() -> None:
    result = portal_ready("word " * 1000)

    assert result.needs_pdf_attachment is True
    assert result.text.split("\n")[0].endswith("word")


def test_text_without_spaces_is_cut_hard() -> None:
    result = portal_ready("x" * 5000)

    assert result.text.startswith("x" * 100)
    assert result.length <= rules.PORTAL_TEXT_LIMIT


def test_tiny_limits_drop_the_note() -> None:
    result = portal_ready("abcdefghij", limit=5)

    assert result.text == "abcde"
    assert result.needs_pdf_attachment is True


def test_exactly_at_the_limit_is_untouched() -> None:
    text = "a" * rules.PORTAL_TEXT_LIMIT

    assert portal_ready(text).text == text


@settings(max_examples=300)
@given(st.text(max_size=8000))
def test_any_unicode_becomes_portal_safe(raw: str) -> None:
    result = portal_ready(raw)

    assert result.length == len(result.text) <= rules.PORTAL_TEXT_LIMIT
    assert set(result.text) <= ALLOWED


@given(st.text(alphabet="abc \n", min_size=3000, max_size=6000))
def test_long_allowed_text_always_fits_and_flags_the_pdf(raw: str) -> None:
    result = portal_ready(raw)

    assert result.length <= rules.PORTAL_TEXT_LIMIT
    if len(" ".join(raw.split())) > rules.PORTAL_TEXT_LIMIT:
        assert result.needs_pdf_attachment
