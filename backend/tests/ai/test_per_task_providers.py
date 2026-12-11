"""A separate first choice for each AI task, and the translation chain's placeholder guard."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from ai.audio import silence_wav
from ai.base import LiveConfig, Providers, build_live_providers
from ai.errors import ProviderError
from ai.fakes import FakeEmbedder, FakeLLM, FakeSpeech
from ai.local import LocalTranslator
from ai.speech import transcribe
from ai.tasks import language_code, to_english, translate

BHASHINI: dict[str, Any] = {
    "bhashini_user_id": "u",
    "bhashini_api_key": "k",
    "bhashini_pipeline_id": "p",
}


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ai.gemini.make_client", lambda key: SimpleNamespace(key=key))


FULL: dict[str, Any] = {
    "gemini_key": "g",
    "gemini_model": "flash",
    "gemini_tts_model": "tts",
    "groq_key": "q",
    "groq_model": "oss",
    "groq_asr_model": "whisper",
}


@pytest.mark.usefixtures("gemini")
class TestOrdering:
    def test_each_task_has_its_own_first_choice(self) -> None:
        chosen = build_live_providers(
            LiveConfig(
                **FULL,
                **BHASHINI,
                llm_provider="gemini",
                speech_provider="bhashini",
                tts_provider="bhashini",
                translation_provider="bhashini",
            )
        )

        assert [p.name for p in chosen.llm] == ["gemini", "groq"]
        assert [p.name for p in chosen.speech] == ["bhashini", "groq", "gemini"]
        assert chosen.tts is not None
        assert chosen.tts.name == "bhashini"
        assert [t.name for t in chosen.translators] == ["bhashini"]

    def test_defaults_favour_the_largest_free_quotas(self) -> None:
        chosen = build_live_providers(LiveConfig(**FULL))

        assert [p.name for p in chosen.llm] == ["groq", "gemini"]
        assert [p.name for p in chosen.speech] == ["groq", "gemini"]
        assert chosen.tts is not None
        assert chosen.tts.name == "gemini"
        assert chosen.translators == ()

    def test_a_missing_first_choice_falls_back(self) -> None:
        chosen = build_live_providers(LiveConfig(**FULL, tts_provider="bhashini"))

        assert chosen.tts is not None
        assert chosen.tts.name == "gemini"

    def test_local_translation_and_privacy_speech(self) -> None:
        chosen = build_live_providers(
            LiveConfig(
                groq_key="q",
                groq_model="oss",
                groq_asr_model="whisper",
                **BHASHINI,
                speech_provider="local",
                translation_provider="local",
                local_url="http://models.local",
            )
        )

        # Privacy mode: only the self-hosted model hears recordings, even with Bhashini set up.
        assert [p.name for p in chosen.speech] == ["local"]
        assert [t.name for t in chosen.translators] == ["local"]

    def test_no_voice_at_all(self) -> None:
        assert build_live_providers(LiveConfig(groq_key="q", groq_model="oss")).tts is None


class Scripted:
    """A translator with a fixed answer (or failure)."""

    def __init__(self, name: str, answer: str | None) -> None:
        self.name = name
        self.answer = answer
        self.calls: list[tuple[str, str, str]] = []

    def translate(self, text: str, source_code: str, target_code: str) -> str:
        self.calls.append((text, source_code, target_code))
        if self.answer is None:
            raise ProviderError(self.name, "down", retryable=True)
        return self.answer


def providers(*translators: Scripted) -> tuple[Providers, FakeLLM]:
    llm = FakeLLM()
    return (
        Providers(
            llm=(llm,),
            embedder=FakeEmbedder(),
            live=False,
            speech=(FakeSpeech(),),
            translators=translators,
        ),
        llm,
    )


class TestTranslationChain:
    def test_a_dedicated_translator_goes_first(self) -> None:
        machine = Scripted("bhashini", "प्रिय [APPLICANT_NAME], पानी")
        chosen, llm = providers(machine)

        assert translate("Dear [APPLICANT_NAME], water", "Hindi", providers=chosen) == (
            "प्रिय [APPLICANT_NAME], पानी"
        )
        assert machine.calls == [("Dear [APPLICANT_NAME], water", "en", "hi")]
        assert llm.calls == []

    @pytest.mark.parametrize("answer", ["प्रिय आवेदक, पानी", "", None])
    def test_lost_placeholders_empty_or_failed_answers_fall_back(self, answer: str | None) -> None:
        chosen, llm = providers(Scripted("bhashini", answer))

        translated = translate("Dear [APPLICANT_NAME], water", "Hindi", providers=chosen)

        assert translated  # the LLM's own translation
        assert len(llm.calls) == 1

    def test_the_next_translator_is_tried(self) -> None:
        chosen, llm = providers(Scripted("local", None), Scripted("bhashini", "पानी"))

        assert translate("water", "Hindi", providers=chosen) == "पानी"
        assert llm.calls == []

    def test_unknown_language_names_use_the_llm(self) -> None:
        machine = Scripted("bhashini", "x")
        chosen, llm = providers(machine)

        translate("water", "Klingon", providers=chosen)

        assert machine.calls == []
        assert len(llm.calls) == 1

    def test_to_english_uses_the_chain_too(self) -> None:
        machine = Scripted("bhashini", "no water since morning")
        chosen, _ = providers(machine)

        assert to_english("सुबह से पानी नहीं", "hi", "Hindi", providers=chosen) == (
            "no water since morning"
        )
        assert machine.calls == [("सुबह से पानी नहीं", "hi", "en")]

    def test_speech_without_english_gets_it_from_the_chain(self) -> None:
        class Bare:
            name = "bhashini"

            def transcribe(self, wav: bytes, code: str, name: str) -> object:
                from ai.base import SpeechResult  # noqa: PLC0415

                return SpeechResult(
                    transcript="पानी नहीं", english=None, language=code, provider="bhashini"
                )

        machine = Scripted("bhashini", "no water")
        chosen = Providers(
            llm=(FakeLLM(),),
            embedder=None,
            live=False,
            speech=(Bare(),),  # type: ignore[arg-type]
            translators=(machine,),
        )

        result = transcribe(silence_wav(1.0), "hi", providers=chosen)

        assert result.english == "no water"

    def test_language_codes(self) -> None:
        assert language_code("Hindi") == "hi"
        assert language_code("Tamil") == "ta"
        assert language_code("Klingon") is None


class TestLocalTranslator:
    def handler(self, payload: dict[str, str]) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/translate"
            return httpx.Response(200, json=payload)

        return httpx.MockTransport(handle)

    def test_translates(self) -> None:
        local = LocalTranslator("http://models.local", transport=self.handler({"text": "पानी"}))
        assert local.translate("water", "en", "hi") == "पानी"

    def test_an_empty_answer_is_an_error(self) -> None:
        local = LocalTranslator("http://models.local", transport=self.handler({"text": " "}))
        with pytest.raises(ProviderError, match="empty translation"):
            local.translate("water", "en", "hi")
