"""The runner drives the app's own AI tasks (fake providers here) and survives failures."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from ai.audio import silence_wav
from ai.base import LLMRequest, Providers, SpeechResult, get_providers
from ai.errors import ProviderError
from ai.fakes import FakeEmbedder, FakeLLM, FakeSpeech, default_responder
from ai.prompts import prompt_id
from ai.schemas import Extraction
from evaluation.datasets import EvalItem, ExpectedExtraction, load_closure_cases, load_text_items
from evaluation.runner import (
    Services,
    evaluate_closure,
    evaluate_pipeline,
    evaluate_speech,
    evaluate_text,
    predicted_fields,
    same_route,
)


def ticking_clock() -> Callable[[], float]:
    """Each reading is one second after the last, so every timed call takes 1.0 s."""
    counter = itertools.count()
    return lambda: float(next(counter))


def services(providers: Providers | None = None, **options: object) -> Services:
    return Services(providers=providers or get_providers(), clock=ticking_clock(), **options)  # type: ignore[arg-type]


def failing_providers(prompt: str) -> Providers:
    """Fake providers whose answer to ``prompt`` is never valid JSON."""

    def responder(request: LLMRequest) -> str:
        if prompt_id(request.prompt) == prompt:
            return "not json"
        return default_responder(request)

    return Providers(
        llm=(FakeLLM(responder=responder),),
        embedder=FakeEmbedder(),
        live=False,
        speech=(FakeSpeech(),),
    )


def item(item_id: str) -> EvalItem:
    return next(entry for entry in load_text_items() if entry.id == item_id)


def extraction(**values: object) -> Extraction:
    base: dict[str, object] = {
        "request_type": "grievance",
        "summary_en": "A pension problem.",
        "government_level": "central",
        "confidence": 0.9,
    }
    return Extraction.model_validate(base | values)


class TestPredictedFields:
    def test_top_authority_and_canonical_state(self) -> None:
        picks = [
            {"name": "Ministry of Railways", "score": 0.4, "reason": "trains"},
            {"name": "Department of Posts", "score": 0.9, "reason": "post"},
        ]
        fields = predicted_fields(
            extraction(government_level="state", state="bihar", authority_candidates=picks)
        )

        assert fields["authority"] == "Department of Posts"
        assert fields["state"] == "Bihar"
        assert fields["government_level"] == "state"

    def test_unknown_level_and_no_candidates_count_as_empty(self) -> None:
        fields = predicted_fields(extraction(government_level="unknown", state="Atlantis"))

        assert fields["government_level"] is None
        assert fields["authority"] is None
        assert fields["state"] == "Atlantis"


class TestSameRoute:
    def test_same_channel_and_portal(self) -> None:
        expected = ExpectedExtraction(request_type="grievance", government_level="central")
        assert same_route(expected, extraction())

    def test_a_state_with_its_own_portal(self) -> None:
        expected = ExpectedExtraction(
            request_type="grievance", government_level="state", state="Uttar Pradesh"
        )
        assert same_route(expected, extraction(government_level="state", state="Uttar Pradesh"))
        assert not same_route(expected, extraction(government_level="state", state="Bihar"))
        assert not same_route(expected, extraction())

    def test_states_without_a_verified_portal_share_the_cpgrams_route(self) -> None:
        # A wrong state then shows in the `state` field score, not in route accuracy.
        expected = ExpectedExtraction(
            request_type="grievance", government_level="state", state="Bihar"
        )
        assert same_route(expected, extraction(government_level="state", state="Kerala"))


class TestText:
    def test_english_item_is_only_extracted(self) -> None:
        (outcome,) = evaluate_text([item("e01-en")], services())

        assert outcome.error is None
        assert outcome.predicted["request_type"] == "grievance"
        assert outcome.seconds == {"extract": 1.0}
        assert outcome.to_english is None

    def test_other_languages_are_translated_both_ways(self) -> None:
        (outcome,) = evaluate_text([item("e02-hi")], services())

        assert set(outcome.seconds) == {"extract", "to_english", "translate"}
        assert outcome.to_english
        assert outcome.from_english
        assert outcome.ranked == [name for name in outcome.ranked if name]

    def test_translations_can_be_skipped(self) -> None:
        (outcome,) = evaluate_text([item("e02-hi")], services(), translations=False)
        assert set(outcome.seconds) == {"extract"}

    def test_a_failure_is_recorded_and_the_run_continues(self) -> None:
        outcomes = evaluate_text(
            [item("e01-en"), item("e02-en")], services(failing_providers("extract.v1"))
        )

        assert len(outcomes) == 2
        assert all(outcome.error and "Error" in outcome.error for outcome in outcomes)
        assert all(outcome.predicted == {} for outcome in outcomes)

    def test_pause_and_progress(self) -> None:
        slept: list[float] = []
        said: list[str] = []
        evaluate_text(
            [item("e01-en"), item("e02-en"), item("e03-en")],
            services(pause_s=2.5, sleep=slept.append, progress=said.append),
        )

        assert slept == [2.5, 2.5]
        assert said[-1] == "text 3/3 e03-en"


class TestClosure:
    def test_fixtures_get_their_scripted_verdicts(self) -> None:
        cases = [case for case in load_closure_cases() if case.id in {"blank", "fixed_road"}]

        outcomes = evaluate_closure(cases, services())

        assert [(o.case.id, o.verdict) for o in outcomes] == [
            ("blank", "unclear"),
            ("fixed_road", "resolved"),
        ]
        assert outcomes[1].seconds == 1.0

    def test_failures_are_recorded(self) -> None:
        case = next(case for case in load_closure_cases() if case.id == "fixed_road")

        (outcome,) = evaluate_closure([case], services(failing_providers("closure_check.v1")))

        assert outcome.verdict is None
        assert outcome.error


class _BrokenSpeech:
    name = "broken"

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        raise ProviderError("broken", "down", retryable=True)


def clip(tmp_path: Path, name: str, data: bytes | None, scenario: str = "e01") -> EvalItem:
    path = tmp_path / f"{name}.wav"
    if data is not None:
        path.write_bytes(data)
    return replace(item(f"{scenario}-hi"), id=name, audio_path=path, condition="quiet")


class TestSpeech:
    def test_each_provider_transcribes_each_recorded_clip(self, tmp_path: Path) -> None:
        providers = Providers(
            llm=(FakeLLM(),),
            embedder=FakeEmbedder(),
            live=False,
            speech=(FakeSpeech(), _BrokenSpeech()),
        )
        clips = [
            clip(tmp_path, "a001", silence_wav(1.0)),
            clip(tmp_path, "a002", None),  # not recorded yet
            clip(tmp_path, "a003", b"RIFF....WAVEnot really"),
        ]

        outcomes = evaluate_speech(clips, services(providers))

        assert [(o.item.id, o.provider) for o in outcomes] == [
            ("a001", "fake"),
            ("a001", "broken"),
            ("a003", "-"),
        ]
        fake, broken, invalid = outcomes
        assert fake.transcript
        assert fake.seconds == 1.0
        assert broken.error == "ProviderError: broken: down"
        assert invalid.error
        assert "InvalidAudioError" in invalid.error


class TestPipeline:
    def test_typed_and_spoken_journeys_reach_a_first_draft(self, tmp_path: Path) -> None:
        text = [item("e01-en"), item("e55-en"), item("e02-en"), item("e01-hi")]
        audio = [clip(tmp_path, "a001", silence_wav(1.0)), clip(tmp_path, "a002", None, "e02")]

        outcomes = evaluate_pipeline(text, audio, services(), per_language=1)

        assert [(o.item_id, o.path) for o in outcomes] == [
            ("e01-en", "typed"),
            ("e01-hi", "typed"),
            ("a001", "spoken"),
        ]
        assert all(o.error is None and o.seconds is not None for o in outcomes)

    def test_excluded_answers_skip_the_draft(self) -> None:
        # The scripted model calls this a court matter, so there is nothing to draft.
        court = replace(item("e01-en"), reference_transcript="My case is pending in court.")

        (outcome,) = evaluate_pipeline([court], [], services(), per_language=1)

        assert outcome.error is None

    def test_failures_are_recorded(self) -> None:
        (outcome,) = evaluate_pipeline(
            [item("e01-en")], [], services(failing_providers("extract.v1")), per_language=1
        )

        assert outcome.seconds is None
        assert outcome.error
