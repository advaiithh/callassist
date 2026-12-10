"""Contract tests for the self-hosted model clients (the service is mocked with respx)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx

from ai.audio import silence_wav
from ai.base import LiveConfig, build_live_providers
from ai.errors import AllProvidersFailedError, ProviderError
from ai.local import LocalNames, LocalSpeech
from ai.speech import transcribe
from cases.repository import InMemoryCaseRepository
from conversation.engine import analyze
from conversation.privacy import mask_people, reset_name_service
from tests.ai.conftest import fake_providers

URL = "http://models.test:9000"


@pytest.fixture
def service() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=URL, assert_all_called=False) as router:
        yield router


class TestLocalSpeech:
    def test_transcribes_then_translates_with_the_key(self, service: respx.MockRouter) -> None:
        asr = service.post("/asr").respond(
            json={"transcript": "मेरी पेंशन बंद है", "language": "hi", "latency_ms": 900}
        )
        translate = service.post("/translate").respond(
            json={"text": "My pension has stopped", "latency_ms": 300}
        )

        result = LocalSpeech(URL, "k").transcribe(silence_wav(1.0), "hi", "Hindi")

        assert (result.transcript, result.english, result.provider) == (
            "मेरी पेंशन बंद है",
            "My pension has stopped",
            "local",
        )
        sent = asr.calls.last.request
        assert sent.headers["X-Local-Models-Key"] == "k"
        assert b'name="language"\r\n\r\nhi' in sent.content
        assert json.loads(translate.calls.last.request.content) == {
            "text": "मेरी पेंशन बंद है",
            "source": "hi",
            "target": "en",
        }

    def test_english_needs_no_translation(self, service: respx.MockRouter) -> None:
        service.post("/asr").respond(json={"transcript": "My pension stopped"})
        translate = service.post("/translate")

        result = LocalSpeech(URL).transcribe(silence_wav(1.0), "en", "English")

        assert result.english == "My pension stopped"
        assert not translate.called

    def test_silence_is_not_translated(self, service: respx.MockRouter) -> None:
        service.post("/asr").respond(json={"transcript": "  "})
        translate = service.post("/translate")

        result = LocalSpeech(URL).transcribe(silence_wav(1.0), "ta", "Tamil")

        assert (result.transcript, result.english) == ("", None)
        assert not translate.called

    @pytest.mark.parametrize(
        ("response", "retryable"),
        [
            (httpx.Response(503, json={"detail": "loading"}), True),
            (httpx.Response(422, json={"detail": "unsupported language"}), False),
            (httpx.Response(200, text="not json"), False),
        ],
    )
    def test_errors(
        self, service: respx.MockRouter, response: httpx.Response, retryable: bool
    ) -> None:
        service.post("/asr").mock(return_value=response)

        with pytest.raises(ProviderError) as caught:
            LocalSpeech(URL).transcribe(silence_wav(1.0), "hi", "Hindi")

        assert caught.value.retryable is retryable

    def test_network_errors_are_retryable(self, service: respx.MockRouter) -> None:
        service.post("/asr").mock(side_effect=httpx.ConnectError("refused"))

        with pytest.raises(ProviderError) as caught:
            LocalSpeech(URL).transcribe(silence_wav(1.0), "hi", "Hindi")

        assert caught.value.retryable is True


class TestLocalNames:
    def test_people_only_unique_longest_first(self, service: respx.MockRouter) -> None:
        service.post("/ner").respond(
            json={
                "entities": [
                    {"start": 0, "end": 4, "label": "PER", "text": "Ravi"},
                    {"start": 9, "end": 21, "label": "PER", "text": "Suresh Patil"},
                    {"start": 25, "end": 29, "label": "LOC", "text": "Pune"},
                    {"start": 30, "end": 34, "label": "PER", "text": "Ravi"},
                ],
                "latency_ms": 40,
            }
        )

        assert LocalNames(URL).people("Ravi met Suresh Patil in Pune Ravi") == [
            "Suresh Patil",
            "Ravi",
        ]

    def test_blank_text_makes_no_call(self, service: respx.MockRouter) -> None:
        route = service.post("/ner")

        assert LocalNames(URL).people("   ") == []
        assert not route.called


class TestProviderSelection:
    def config(self, provider: str) -> LiveConfig:
        return LiveConfig(
            gemini_key="g", gemini_model="m", groq_key="q", groq_model="l",
            groq_asr_model="whisper", speech_provider=provider, local_url=URL,
        )  # fmt: skip

    def test_local_speech_is_the_only_speech_provider(self) -> None:
        providers = build_live_providers(self.config("local"))

        assert [type(provider).__name__ for provider in providers.speech] == ["LocalSpeech"]

    def test_groq_first_when_asked(self) -> None:
        providers = build_live_providers(self.config("groq"))

        assert [provider.name for provider in providers.speech] == ["groq", "gemini"]

    def test_gemini_first_by_default(self) -> None:
        providers = build_live_providers(self.config("gemini"))

        assert [provider.name for provider in providers.speech] == ["gemini", "groq"]

    def test_the_speech_task_runs_through_the_local_service(
        self, service: respx.MockRouter
    ) -> None:
        service.post("/asr").respond(json={"transcript": "வணக்கம்"})
        service.post("/translate").respond(json={"text": "Hello"})
        providers = build_live_providers(self.config("local"))
        chosen = type(providers)(
            llm=providers.llm, embedder=None, live=False, speech=providers.speech
        )

        result = transcribe(silence_wav(1.0), "ta", providers=chosen)

        assert (result.transcript, result.english, result.provider) == ("வணக்கம்", "Hello", "local")


@pytest.fixture
def ner_on(settings: Any) -> Iterator[None]:
    settings.NER_PROVIDER = "local"
    settings.LOCAL_MODELS_URL = URL
    settings.LOCAL_MODELS_KEY = "k"
    reset_name_service()
    yield
    reset_name_service()


class TestMaskPeople:
    def test_off_by_default(self, service: respx.MockRouter) -> None:
        route = service.post("/ner")

        assert mask_people("Suresh Patil said no", {}) == ("Suresh Patil said no", {})
        assert not route.called

    @pytest.mark.usefixtures("ner_on")
    def test_masks_every_person_found(self, service: respx.MockRouter) -> None:
        service.post("/ner").respond(
            json={"entities": [{"start": 0, "end": 12, "label": "PER", "text": "Suresh Patil"}]}
        )

        masked, vault = mask_people("Suresh Patil, the clerk, refused. Patil laughed.", {})

        assert masked == "[NAME_0], the clerk, refused. [NAME_1] laughed."
        assert vault == {"[NAME_0]": "Suresh Patil", "[NAME_1]": "Patil"}

    @pytest.mark.usefixtures("ner_on")
    def test_the_conversation_never_sends_the_names(self, service: respx.MockRouter) -> None:
        service.post("/ner").respond(
            json={"entities": [{"start": 0, "end": 12, "label": "PER", "text": "Suresh Patil"}]}
        )
        providers, llm = fake_providers()
        repo = InMemoryCaseRepository()

        result = analyze(
            "u", "Suresh Patil, the pension clerk, stopped my family pension.", "en",
            repository=repo, providers=providers,
        )  # fmt: skip

        prompts = " ".join(call.prompt for call in llm.calls)
        assert "Suresh" not in prompts
        assert "Patil" not in prompts
        assert "[NAME_0]" in prompts
        assert repo.get_vault("u", result.session.id)["[NAME_0]"] == "Suresh Patil"

    @pytest.mark.usefixtures("ner_on")
    def test_fails_closed(self, service: respx.MockRouter) -> None:
        service.post("/ner").respond(status_code=503)

        with pytest.raises(AllProvidersFailedError, match="name-masking"):
            mask_people("Suresh Patil refused.", {})
