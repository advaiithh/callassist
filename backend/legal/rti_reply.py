"""Checking a PIO's reply against the RTI Act. The flags are rules, not AI opinions.

The AI reports what the reply says (whether it refuses, gives reasons, and
which items it answers). This module combines that with the reply's own
words and the case's dates, and turns each problem into a ground of appeal
that cites the section it rests on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Final

from legal import rules

#: Section 8 cited in any common form: "Section 8", "Sec. 8", "u/s 8", "8(1)".
_SECTION_8: Final = re.compile(
    r"\b(?:section|sec\.?|u/s\.?)\s*8\b|\b8\s*\(\s*1\s*\)", re.IGNORECASE
)
#: A specific clause of Section 8(1), such as 8(1)(j).
_SECTION_8_CLAUSE: Final = re.compile(r"\b8\s*\(\s*1\s*\)\s*\(\s*[a-j]\s*\)", re.IGNORECASE)
#: The First Appellate Authority's particulars (Section 7(8)(iii)).
_APPELLATE: Final = re.compile(r"appellate\s+authority|first\s+appeal|\bFAA\b", re.IGNORECASE)


def _act(section: str) -> str:
    return f"{rules.RTI_ACT}, {section}"


@dataclass(frozen=True)
class ReplyFacts:
    """What the AI read in the reply (or what a citizen confirmed)."""

    refusal: bool = False
    gives_reasons: bool = True
    faa_details_present: bool = False
    #: One flag per item of the application, in order: was it answered?
    items_answered: tuple[bool, ...] = ()


@dataclass(frozen=True)
class ReplyFlag:
    """One problem with the reply, worded as a ground of appeal."""

    code: str
    ground: str
    section: str


@dataclass(frozen=True)
class ReplyReview:
    """Every problem found, and whether a first appeal is advisable."""

    flags: tuple[ReplyFlag, ...] = field(default_factory=tuple)

    @property
    def appeal_advised(self) -> bool:
        """True when there is at least one ground of appeal."""
        return bool(self.flags)

    @property
    def codes(self) -> tuple[str, ...]:
        """The flag codes, in order."""
        return tuple(flag.code for flag in self.flags)


def _timing_flags(
    reply_text: str, reply_on: date | None, reply_due: date | None, today: date
) -> list[ReplyFlag]:
    if not reply_text.strip():
        if reply_due is not None and today > reply_due:
            return [
                ReplyFlag(
                    "no_reply",
                    "No reply was received within the time allowed by Section 7(1). Under "
                    "Section 7(2) this is deemed a refusal of the request.",
                    _act("Sections 7(1) and 7(2)"),
                )
            ]
        return []
    if reply_on is not None and reply_due is not None and reply_on > reply_due:
        return [
            ReplyFlag(
                "late_reply",
                f"The reply was given on {reply_on:%d-%m-%Y}, after the last day allowed by "
                f"Section 7(1) ({reply_due:%d-%m-%Y}). Under Section 7(6), information supplied "
                "late must be given free of charge.",
                _act("Sections 7(1) and 7(6)"),
            )
        ]
    return []


def review_reply(
    reply_text: str,
    facts: ReplyFacts,
    *,
    reply_on: date | None,
    reply_due: date | None,
    today: date,
) -> ReplyReview:
    """Every ground of appeal the reply gives, most serious first."""
    flags = _timing_flags(reply_text, reply_on, reply_due, today)
    if not reply_text.strip():
        return ReplyReview(tuple(flags))

    cites_section_8 = bool(_SECTION_8.search(reply_text))
    if cites_section_8 and not _SECTION_8_CLAUSE.search(reply_text):
        flags.append(
            ReplyFlag(
                "refusal_without_clause",
                "The information was refused under Section 8 without naming the specific clause "
                "of Section 8(1) that is said to apply.",
                _act("Section 8(1)"),
            )
        )
    if (facts.refusal or cites_section_8) and not facts.gives_reasons:
        flags.append(
            ReplyFlag(
                "refusal_without_reasons",
                "No reasons were given for refusing the information, as Section 7(8)(i) requires.",
                _act("Section 7(8)(i)"),
            )
        )
    unanswered = [
        number for number, answered in enumerate(facts.items_answered, start=1) if not answered
    ]
    refused_outright = facts.refusal and len(unanswered) == len(facts.items_answered)
    if unanswered and not refused_outright:
        items = ", ".join(str(number) for number in unanswered)
        flags.append(
            ReplyFlag(
                "partial_reply",
                f"No information was given for item(s) {items} of the application.",
                _act("Section 7(1)"),
            )
        )
    if not facts.faa_details_present and not _APPELLATE.search(reply_text):
        flags.append(
            ReplyFlag(
                "missing_faa_details",
                "The reply does not give the particulars of the First Appellate Authority, as "
                "Section 7(8)(iii) requires.",
                _act("Section 7(8)(iii)"),
            )
        )
    return ReplyReview(tuple(flags))
