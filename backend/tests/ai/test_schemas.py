"""Tests for the AI output schemas."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from ai.schemas import ClosureVerdict, DraftItems, Extraction, Transcription

PENSION = "Department of Pension and Pensioners' Welfare"
BANKS = "Department of Financial Services"


def extraction(**overrides: Any) -> dict[str, Any]:
    return {
        "request_type": "grievance",
        "summary_en": "Pension stopped.",
        "government_level": "central",
        "confidence": 0.8,
        **overrides,
    }


def test_minimal_extraction_gets_safe_defaults() -> None:
    result = Extraction.model_validate(extraction())

    assert result.authority_candidates == []
    assert result.entities.locations == []
    assert result.life_or_liberty is False


def test_candidates_are_sorted_best_first() -> None:
    result = Extraction.model_validate(
        extraction(
            authority_candidates=[
                {"name": BANKS, "score": 0.2, "reason": "bank"},
                {"name": PENSION, "score": 0.9, "reason": "pension"},
            ]
        )
    )

    assert [pick.name for pick in result.authority_candidates] == [PENSION, BANKS]


@pytest.mark.parametrize(
    "overrides",
    [
        {"authority_candidates": [{"name": "Ministry of Magic", "score": 0.5, "reason": "x"}]},
        {"authority_candidates": [{"name": PENSION, "score": 1.5, "reason": "x"}]},
        {"authority_candidates": [{"name": PENSION, "score": 0.5, "reason": "x"}] * 2},
        {"authority_candidates": [{"name": PENSION, "score": 0.1, "reason": "x"}] * 4},
        {"request_type": "excluded"},
        {"request_type": "grievance", "exclusion_reason": "court"},
        {"confidence": 2},
        {"government_level": "district"},
        {"summary_en": ""},
        {"unexpected": "field"},
    ],
)
def test_invalid_extractions_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Extraction.model_validate(extraction(**overrides))


def test_excluded_needs_a_reason() -> None:
    result = Extraction.model_validate(
        extraction(request_type="excluded", exclusion_reason="service_matter")
    )

    assert result.exclusion_reason == "service_matter"


def test_draft_items_drop_blanks_but_need_one() -> None:
    assert DraftItems.model_validate({"items": [" a ", "", "b"]}).items == ["a", "b"]
    with pytest.raises(ValidationError):
        DraftItems.model_validate({"items": ["  "]})


def test_closure_verdict_and_transcription() -> None:
    verdict = ClosureVerdict.model_validate(
        {"verdict": "transferred", "recommended_next_step": "cpgrams_appeal", "confidence": 0.7}
    )
    transcription = Transcription.model_validate({"transcript": "नमस्ते", "language": "hi"})

    assert verdict.addresses_points == []
    assert transcription.english is None
