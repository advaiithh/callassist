"""Pydantic contracts for every AI input and output (BUILD_PROMPT section 7).

Model output is never trusted: it must parse as JSON and pass these schemas,
including the closed list of authorities, or it is rejected. Raw model text
never reaches the UI.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from legal.data import authority_names

RequestType = Literal[
    "grievance",
    "rti_application",
    "first_appeal",
    "second_appeal",
    "cpgrams_appeal",
    "excluded",
]
ExclusionReason = Literal["court", "religious", "service_matter"]
GovernmentLevel = Literal["central", "state", "unknown"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AuthorityPick(_Strict):
    """One candidate authority. ``name`` must come from ``legal/data/authorities.json``."""

    name: str
    score: float = Field(ge=0, le=1)
    reason: str = Field(max_length=300)

    @field_validator("name")
    @classmethod
    def _known_authority(cls, value: str) -> str:
        if value not in authority_names():
            msg = "not one of the allowed authority names"
            raise ValueError(msg)
        return value


class Entities(_Strict):
    """Facts mentioned by the citizen (placeholders such as [PHONE_0] stay as they are)."""

    locations: list[str] = Field(default_factory=list, max_length=20)
    dates: list[str] = Field(default_factory=list, max_length=20)
    reference_numbers: list[str] = Field(default_factory=list, max_length=20)
    offices: list[str] = Field(default_factory=list, max_length=20)


class Subject(_Strict):
    """One subject of an RTI request. Unrelated subjects become separate applications."""

    title: str = Field(min_length=1, max_length=200)
    information_sought: list[str] = Field(min_length=1, max_length=20)


class Extraction(_Strict):
    """Classification and facts extracted from the citizen's (redacted) words."""

    request_type: RequestType
    exclusion_reason: ExclusionReason | None = None
    summary_en: str = Field(min_length=1, max_length=600)
    government_level: GovernmentLevel
    state: str | None = Field(default=None, max_length=60)
    authority_candidates: list[AuthorityPick] = Field(default_factory=list, max_length=3)
    entities: Entities = Field(default_factory=Entities)
    information_sought: list[str] = Field(default_factory=list, max_length=20)
    #: RTI only: set when the citizen asks about more than one unrelated subject.
    subjects: list[Subject] = Field(default_factory=list, max_length=5)
    grievance_facts: list[str] = Field(default_factory=list, max_length=20)
    missing_fields: list[str] = Field(default_factory=list, max_length=10)
    life_or_liberty: bool = False
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _consistent(self) -> Extraction:
        if (self.request_type == "excluded") != (self.exclusion_reason is not None):
            msg = "exclusion_reason must be set exactly when request_type is 'excluded'"
            raise ValueError(msg)
        names = [pick.name for pick in self.authority_candidates]
        if len(names) != len(set(names)):
            msg = "authority_candidates must not repeat an authority"
            raise ValueError(msg)
        self.authority_candidates.sort(key=lambda pick: pick.score, reverse=True)
        return self


class FollowUpQuestion(_Strict):
    """One clarifying question, asked about one missing field."""

    field: str = Field(min_length=1, max_length=60)
    question_en: str = Field(min_length=5, max_length=300)


class DraftItems(_Strict):
    """The numbered items the LLM writes; everything else comes from fixed templates."""

    items: list[str] = Field(min_length=1, max_length=20)
    subject: str = Field(default="", max_length=200)
    relief: str = Field(default="", max_length=600)

    @field_validator("items")
    @classmethod
    def _no_blank_items(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            msg = "at least one non-empty item is required"
            raise ValueError(msg)
        return cleaned


class Translation(_Strict):
    """A translated text."""

    text: str = Field(min_length=1)


class PointCheck(_Strict):
    """Whether a closure reply addresses one point of the original grievance."""

    point: str = Field(max_length=300)
    addressed: bool
    quote: str = Field(default="", max_length=500)


class ClosureVerdict(_Strict):
    """The model's reading of a closure reply. The legal layer decides the next step."""

    verdict: Literal[
        "resolved",
        "partially_resolved",
        "transferred",
        "generic_reply",
        "rejected_with_reason",
        "unclear",
    ]
    addresses_points: list[PointCheck] = Field(default_factory=list, max_length=20)
    reasons: list[str] = Field(default_factory=list, max_length=10)
    recommended_next_step: Literal["none", "cpgrams_appeal", "rti", "first_appeal", "second_appeal"]
    confidence: float = Field(ge=0, le=1)


class RtiReplyAssessment(_Strict):
    """The model's reading of a PIO's reply. ``legal.rti_reply`` turns it into flags."""

    refusal: bool
    gives_reasons: bool
    faa_details_present: bool
    sections_cited: list[str] = Field(default_factory=list, max_length=10)
    addresses_items: list[PointCheck] = Field(default_factory=list, max_length=20)
    summary: str = Field(default="", max_length=600)


class DocumentText(_Strict):
    """The text read from a photo or screenshot of a letter."""

    text: str = Field(max_length=20_000)
    readable: bool = True


class Transcription(_Strict):
    """Speech-to-text result: verbatim transcript plus a faithful English translation."""

    transcript: str
    english: str | None = None
    language: str = Field(min_length=2, max_length=12)
