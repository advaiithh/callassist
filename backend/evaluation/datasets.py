"""Load and validate the evaluation datasets in ``eval/datasets``.

On disk (one JSON object per line):

- ``text/scenarios.jsonl``: ``id``, ``reference_english``, ``expected_extraction``, ``reviewed``.
- ``text/<language>.jsonl``: ``id``, ``reference_transcript``, ``reviewed``; one per scenario.
- ``audio/manifest.jsonl``: ``id``, ``scenario``, ``language``, ``audio_path``, ``condition``.
  The recordings themselves stay out of git: they are voices, which is personal data.
- ``closure/closure.jsonl``: ``id``, ``points``, ``reply``, ``expected_verdict``, ``reviewed``.

The loaders join these into records of the documented shape: ``id, language,
audio_path?, reference_transcript, reference_english, expected_extraction``.
An English record's transcript is the English reference itself. A text item
counts as reviewed only when both its scenario and its translation are.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ai.schemas import ExclusionReason, GovernmentLevel, RequestType
from legal.closure import VERDICTS
from legal.data import authority_names, find_state

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATASETS = REPO_ROOT / "eval" / "datasets"
REPORTS = REPO_ROOT / "eval" / "reports"

#: English plus four Indian languages from two families (Indo-Aryan and Dravidian).
LANGUAGES: tuple[str, ...] = ("en", "hi", "bn", "mr", "ta")

Value = str | bool | None


class DatasetError(ValueError):
    """A dataset file is missing, malformed or inconsistent."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    id: str


class ExpectedExtraction(BaseModel):
    """What a correct extraction says. A field left out is not scored for that item."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    request_type: RequestType
    exclusion_reason: ExclusionReason | None = None
    government_level: GovernmentLevel | None = None
    state: str | None = None
    authority: str | None = None
    life_or_liberty: bool = False

    @field_validator("authority")
    @classmethod
    def _known_authority(cls, value: str | None) -> str | None:
        if value is not None and value not in authority_names():
            msg = "not one of the allowed authority names"
            raise ValueError(msg)
        return value

    @field_validator("state")
    @classmethod
    def _canonical_state(cls, value: str | None) -> str | None:
        if value is None:
            return value
        found = find_state(value)
        if found is None or found.name != value:
            msg = "use a state's canonical name from legal/data/states.json"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _consistent(self) -> ExpectedExtraction:
        if (self.request_type == "excluded") != (self.exclusion_reason is not None):
            msg = "exclusion_reason must be set exactly when request_type is 'excluded'"
            raise ValueError(msg)
        return self

    def scored(self) -> dict[str, Value]:
        """Only the fields this item is scored on."""
        values: dict[str, Value] = self.model_dump(exclude_unset=True)
        return values


class Scenario(_Record):
    """One problem, in English, with the extraction a correct model gives."""

    id: str = Field(pattern=r"^e\d{2}$")
    reference_english: str = Field(min_length=1)
    expected_extraction: ExpectedExtraction
    reviewed: bool = False


class _Translation(_Record):
    id: str = Field(pattern=r"^e\d{2}$")
    reference_transcript: str = Field(min_length=1)
    reviewed: bool = False


class _AudioEntry(_Record):
    id: str = Field(pattern=r"^a\d{3}$")
    scenario: str = Field(pattern=r"^e\d{2}$")
    language: str
    audio_path: str = Field(pattern=r"^clips/[a-z]{2}/[a-z0-9_]+\.wav$")
    condition: Literal["quiet", "indoor_noise", "outdoor"]


class ClosureCase(_Record):
    """A government reply to a grievance, with the verdict a careful reader gives it."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    points: list[str] = Field(min_length=1)
    reply: str
    expected_verdict: str
    reviewed: bool = False

    @field_validator("expected_verdict")
    @classmethod
    def _known_verdict(cls, value: str) -> str:
        if value not in VERDICTS:
            msg = f"verdict must be one of {', '.join(VERDICTS)}"
            raise ValueError(msg)
        return value


@dataclass(frozen=True)
class EvalItem:
    """One evaluation record in the documented shape."""

    id: str
    scenario: str
    language: str
    reference_transcript: str
    reference_english: str
    expected_extraction: ExpectedExtraction
    reviewed: bool
    audio_path: Path | None = None
    condition: str | None = None


def _read_jsonl[RecordT: _Record](path: Path, schema: type[RecordT]) -> list[RecordT]:
    if not path.is_file():
        msg = f"missing dataset file: {path}"
        raise DatasetError(msg)
    rows: list[RecordT] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(schema.model_validate_json(line))
        except ValidationError as exc:
            msg = f"{path.name} line {number}: {exc}"
            raise DatasetError(msg) from exc
    ids = [row.id for row in rows]
    if len(ids) != len(set(ids)):
        msg = f"{path.name} repeats an id"
        raise DatasetError(msg)
    return rows


def _check_languages(languages: Sequence[str]) -> None:
    unknown = sorted(set(languages) - set(LANGUAGES))
    if unknown:
        msg = f"unknown language(s): {', '.join(unknown)}; choose from {', '.join(LANGUAGES)}"
        raise DatasetError(msg)


def load_scenarios(root: Path = DATASETS) -> list[Scenario]:
    """The English scenarios with their expected extractions."""
    return _read_jsonl(root / "text" / "scenarios.jsonl", Scenario)


def load_translations(root: Path, language: str) -> list[_Translation]:
    """One language's transcripts; they must cover exactly the scenarios."""
    translations = _read_jsonl(root / "text" / f"{language}.jsonl", _Translation)
    wanted = {scenario.id for scenario in load_scenarios(root)}
    found = {translation.id for translation in translations}
    if found != wanted:
        missing, extra = sorted(wanted - found), sorted(found - wanted)
        msg = f"{language}.jsonl does not match scenarios.jsonl (missing {missing}, extra {extra})"
        raise DatasetError(msg)
    return translations


def load_text_items(root: Path = DATASETS, languages: Sequence[str] = LANGUAGES) -> list[EvalItem]:
    """Every scenario in every requested language, language by language."""
    _check_languages(languages)
    scenarios = {scenario.id: scenario for scenario in load_scenarios(root)}
    items: list[EvalItem] = []
    for language in languages:
        if language == "en":
            transcripts = {sid: (s.reference_english, True) for sid, s in scenarios.items()}
        else:
            transcripts = {
                t.id: (t.reference_transcript, t.reviewed)
                for t in load_translations(root, language)
            }
        for sid, scenario in scenarios.items():
            transcript, translation_reviewed = transcripts[sid]
            items.append(
                EvalItem(
                    id=f"{sid}-{language}",
                    scenario=sid,
                    language=language,
                    reference_transcript=transcript,
                    reference_english=scenario.reference_english,
                    expected_extraction=scenario.expected_extraction,
                    reviewed=scenario.reviewed and translation_reviewed,
                )
            )
    return items


def load_audio_items(root: Path = DATASETS, languages: Sequence[str] = LANGUAGES) -> list[EvalItem]:
    """The planned clips (recorded or not) with their reference texts."""
    _check_languages(languages)
    entries = _read_jsonl(root / "audio" / "manifest.jsonl", _AudioEntry)
    _check_languages([entry.language for entry in entries])
    texts = {(item.scenario, item.language): item for item in load_text_items(root, LANGUAGES)}
    items: list[EvalItem] = []
    for entry in entries:
        base = texts.get((entry.scenario, entry.language))
        if base is None:
            msg = f"clip {entry.id} names an unknown scenario {entry.scenario}"
            raise DatasetError(msg)
        if entry.language in languages:
            items.append(
                dataclasses.replace(
                    base,
                    id=entry.id,
                    audio_path=root / "audio" / entry.audio_path,
                    condition=entry.condition,
                )
            )
    return items


def load_closure_cases(root: Path = DATASETS) -> list[ClosureCase]:
    """Closure replies with their expected verdicts."""
    return _read_jsonl(root / "closure" / "closure.jsonl", ClosureCase)


def fingerprint(root: Path = DATASETS) -> str:
    """A short hash of every dataset file, so a report names the data it measured."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.jsonl")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]
