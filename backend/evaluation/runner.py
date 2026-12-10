"""Run the datasets through the same AI tasks the app uses, and time every call.

- **Text items** take the typed path: the citizen's own words (masked exactly
  as the engine masks them) go to ``extract``; non-English items are also
  translated into English (the speech fallback's ``to_english`` prompt) and the
  English reference is translated back (the ``translate`` prompt that words
  follow-up questions and letters).
- **Closure cases** go through ``check_closure`` after masking.
- **Audio clips** are transcribed by each configured speech provider on its own,
  so WER can be compared per provider.
- **The pipeline** runs ``analyze`` and then ``draft`` with an in-memory store,
  for a few items per language: that is the "message (or end of speech) to
  first draft" latency the quality bar sets a target for.

A provider failure on one item is recorded and the run continues.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from django.conf import settings

from ai.audio import InvalidAudioError, validate_wav
from ai.base import Providers
from ai.checks import check_closure
from ai.errors import AIError
from ai.llm import complete_json
from ai.redact import redact
from ai.schemas import Extraction, Translation
from ai.speech import transcribe
from ai.tasks import extract, translate
from cases.repository import InMemoryCaseRepository
from conversation.engine import ConversationError, analyze, draft, language_name
from conversation.privacy import mask_people
from evaluation.datasets import ClosureCase, EvalItem, ExpectedExtraction, Value
from legal.data import find_state
from legal.router import Route, RouteRequest, route

Clock = Callable[[], float]
Sleep = Callable[[float], None]
Progress = Callable[[str], None]

#: The user id the harness acts as; it never reaches a real store.
EVAL_UID = "evaluation"


def _quiet(_message: str) -> None:
    """The default progress sink: say nothing."""


@dataclass(frozen=True)
class Services:
    """The providers plus everything time-related, injectable for tests."""

    providers: Providers
    clock: Clock = time.perf_counter
    sleep: Sleep = time.sleep
    #: Seconds to wait between items (free-tier requests-per-minute limits).
    pause_s: float = 0.0
    progress: Progress = _quiet

    def timed[T](self, seconds: dict[str, float], stage: str, call: Callable[[], T]) -> T:
        """Run ``call`` and store its duration under ``stage``."""
        started = self.clock()
        result = call()
        seconds[stage] = self.clock() - started
        return result

    def between_items(self) -> None:
        """Respect the configured pause."""
        if self.pause_s > 0:
            self.sleep(self.pause_s)


@dataclass
class TextOutcome:
    """What the models made of one text item."""

    item: EvalItem
    predicted: dict[str, Value] = field(default_factory=dict)
    ranked: list[str] = field(default_factory=list)
    route_ok: bool = False
    to_english: str | None = None
    from_english: str | None = None
    seconds: dict[str, float] = field(default_factory=dict)
    error: str | None = None


@dataclass
class ClosureOutcome:
    """The verdict given to one closure reply."""

    case: ClosureCase
    verdict: str | None = None
    seconds: float | None = None
    error: str | None = None


@dataclass
class SpeechOutcome:
    """One provider's transcript of one clip."""

    item: EvalItem
    provider: str
    transcript: str | None = None
    seconds: float | None = None
    error: str | None = None


@dataclass
class PipelineOutcome:
    """Message (typed) or end of speech (spoken) to first draft, for one item."""

    item_id: str
    language: str
    path: Literal["typed", "spoken"]
    seconds: float | None = None
    error: str | None = None


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


def predicted_fields(extraction: Extraction) -> dict[str, Value]:
    """The scored fields of a model's extraction ("unknown" level counts as empty)."""
    state = find_state(extraction.state)
    level = extraction.government_level
    return {
        "request_type": extraction.request_type,
        "exclusion_reason": extraction.exclusion_reason,
        "government_level": None if level == "unknown" else level,
        "state": state.name if state else extraction.state,
        "authority": (
            extraction.authority_candidates[0].name if extraction.authority_candidates else None
        ),
        "life_or_liberty": extraction.life_or_liberty,
    }


def _route_key(chosen: Route) -> tuple[str, str | None]:
    return chosen.channel.value, chosen.portal_url


def same_route(expected: ExpectedExtraction, extraction: Extraction) -> bool:
    """True when the deterministic router sends both to the same channel and portal.

    States without a verified portal all fall back to CPGRAMS, so naming the
    wrong one of them is not a routing miss; the ``state`` field score shows it.
    """
    wanted = route(
        RouteRequest(
            request_type=expected.request_type,
            government_level=expected.government_level or "unknown",
            state=expected.state,
            exclusion_reason=expected.exclusion_reason,
        )
    )
    got = route(
        RouteRequest(
            request_type=extraction.request_type,
            government_level=extraction.government_level,
            state=extraction.state,
            exclusion_reason=extraction.exclusion_reason,
        )
    )
    return _route_key(wanted) == _route_key(got)


def _text_item(item: EvalItem, services: Services, *, translations: bool) -> TextOutcome:
    outcome = TextOutcome(item=item)
    name = language_name(item.language)
    providers = services.providers
    try:
        masked, vault = redact(item.reference_transcript)
        masked, _vault = mask_people(masked, vault)
        extraction = services.timed(
            outcome.seconds, "extract", lambda: extract(masked, name, providers=providers)
        )
        outcome.predicted = predicted_fields(extraction)
        outcome.ranked = [pick.name for pick in extraction.authority_candidates]
        outcome.route_ok = same_route(item.expected_extraction, extraction)
        if translations and item.language != "en":
            outcome.to_english = services.timed(
                outcome.seconds,
                "to_english",
                lambda: (
                    complete_json(
                        "to_english",
                        {"source_language": name, "text": masked},
                        Translation,
                        providers=providers,
                    ).text
                ),
            )
            english, _ = redact(item.reference_english)
            outcome.from_english = services.timed(
                outcome.seconds, "translate", lambda: translate(english, name, providers=providers)
            )
    except AIError as exc:
        outcome.error = _describe(exc)
    return outcome


def evaluate_text(
    items: Sequence[EvalItem], services: Services, *, translations: bool = True
) -> list[TextOutcome]:
    """Extraction (and translation) for every text item."""
    outcomes: list[TextOutcome] = []
    for index, item in enumerate(items, 1):
        if index > 1:
            services.between_items()
        outcome = _text_item(item, services, translations=translations)
        outcomes.append(outcome)
        services.progress(f"text {index}/{len(items)} {item.id}{' ERROR' if outcome.error else ''}")
    return outcomes


def evaluate_closure(cases: Sequence[ClosureCase], services: Services) -> list[ClosureOutcome]:
    """A verdict for every closure reply."""
    outcomes: list[ClosureOutcome] = []
    for index, case in enumerate(cases, 1):
        if index > 1:
            services.between_items()
        outcome = ClosureOutcome(case=case)
        reply, vault = redact(case.reply)
        points: list[str] = []
        for point in case.points:
            masked, vault = redact(point, vault)
            points.append(masked)
        started = services.clock()
        try:
            outcome.verdict = check_closure(reply, points, providers=services.providers).verdict
            outcome.seconds = services.clock() - started
        except AIError as exc:
            outcome.error = _describe(exc)
        outcomes.append(outcome)
        services.progress(f"closure {index}/{len(cases)} {case.id}")
    return outcomes


def _read_clip(item: EvalItem) -> bytes | None:
    """The clip's bytes, or ``None`` when it has not been recorded yet."""
    if item.audio_path is None or not item.audio_path.is_file():
        return None
    return item.audio_path.read_bytes()


def _valid_wav(data: bytes) -> None:
    validate_wav(data, max_seconds=settings.MAX_AUDIO_SECONDS, max_bytes=settings.MAX_UPLOAD_BYTES)


def evaluate_speech(items: Sequence[EvalItem], services: Services) -> list[SpeechOutcome]:
    """Each recorded clip through each speech provider; unrecorded clips are skipped."""
    outcomes: list[SpeechOutcome] = []
    recorded = [(item, data) for item in items if (data := _read_clip(item)) is not None]
    for index, (item, data) in enumerate(recorded, 1):
        try:
            _valid_wav(data)
        except InvalidAudioError as exc:
            outcomes.append(SpeechOutcome(item=item, provider="-", error=_describe(exc)))
            continue
        for provider in services.providers.speech:
            services.between_items()
            outcome = SpeechOutcome(item=item, provider=provider.name)
            started = services.clock()
            try:
                heard = provider.transcribe(data, item.language, language_name(item.language))
                outcome.transcript = heard.transcript
                outcome.seconds = services.clock() - started
            except AIError as exc:
                outcome.error = _describe(exc)
            outcomes.append(outcome)
        services.progress(f"speech {index}/{len(recorded)} {item.id}")
    return outcomes


def _first_per_language(items: Sequence[EvalItem], count: int) -> list[EvalItem]:
    """The first ``count`` draftable items of each language (excluded matters have no draft)."""
    taken: dict[str, int] = {}
    chosen: list[EvalItem] = []
    for item in items:
        if item.expected_extraction.request_type == "excluded":
            continue
        if taken.get(item.language, 0) < count:
            taken[item.language] = taken.get(item.language, 0) + 1
            chosen.append(item)
    return chosen


def _pipeline_item(item: EvalItem, services: Services, data: bytes | None) -> PipelineOutcome:
    providers = services.providers
    repository = InMemoryCaseRepository()
    outcome = PipelineOutcome(
        item_id=item.id, language=item.language, path="spoken" if data is not None else "typed"
    )
    started = services.clock()
    try:
        if data is not None:
            _valid_wav(data)
            heard = transcribe(data, item.language, providers=providers)
            text, english = heard.transcript, heard.english
        else:
            text, english = item.reference_transcript, None
        result = analyze(
            EVAL_UID,
            text,
            item.language,
            english=english,
            repository=repository,
            providers=providers,
        )
        if not result.excluded:
            draft(EVAL_UID, result.session.id, repository=repository, providers=providers)
        outcome.seconds = services.clock() - started
    except (AIError, ConversationError, InvalidAudioError) as exc:
        outcome.error = _describe(exc)
    return outcome


def evaluate_pipeline(
    text_items: Sequence[EvalItem],
    audio_items: Sequence[EvalItem],
    services: Services,
    *,
    per_language: int,
) -> list[PipelineOutcome]:
    """Typed and spoken journeys from the first words to the first draft."""
    outcomes: list[PipelineOutcome] = []
    recorded = [item for item in audio_items if _read_clip(item) is not None]
    for item in _first_per_language(text_items, per_language):
        services.between_items()
        outcomes.append(_pipeline_item(item, services, None))
    for item in _first_per_language(recorded, per_language):
        services.between_items()
        outcomes.append(_pipeline_item(item, services, _read_clip(item)))
    services.progress(f"pipeline {len(outcomes)} journeys")
    return outcomes
