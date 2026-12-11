"""Tests for speech-to-text and text-to-speech orchestration and adapters."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from google.genai import errors
from pytest_django.fixtures import Settings

from ai.audio import silence_wav
from ai.base import Providers, SpeechResult, get_providers
from ai.errors import AllProvidersFailedError, ProviderError, UsageLimitError
from ai.fakes import FakeEmbedder, FakeLLM, FakeSpeech, FakeTTS
from ai.gemini import GeminiSpeech, GeminiTTS
from ai.groq import GROQ_BASE_URL, GroqWhisper
from ai.speech import transcribe
from ai.tts import speak
from legal import data as legal_data

WAV = silence_wav(1)


class ScriptedSpeech:
    def __init__(self, name: str, result: SpeechResult | ProviderError) -> None:
        self.name = name
        self.result = result

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        if isinstance(self.result, ProviderError):
            raise self.result
        return self.result


def chain(*speech: Any, live: bool = False, tts: Any = None) -> Providers:
    return Providers(
        llm=(FakeLLM(),), embedder=FakeEmbedder(), live=live, speech=tuple(speech), tts=tts
    )


class TestTranscribe:
    def test_fake_mode_hears_the_scripted_hindi(self) -> None:
        result = transcribe(WAV, "hi", providers=get_providers())

        assert "पेंशन" in result.transcript
        assert result.english.startswith("My family pension")
        assert result.provider == "fake"

    def test_gemini_failure_falls_back_to_whisper_then_translates(self) -> None:
        gemini = ScriptedSpeech("gemini", ProviderError("gemini", "HTTP 429", retryable=True))
        whisper = ScriptedSpeech("groq", SpeechResult("मेरी पेंशन बंद है", None, "hi", "groq"))

        result = transcribe(WAV, "hi", providers=chain(gemini, whisper))

        assert result.provider == "groq"
        assert result.transcript == "मेरी पेंशन बंद है"
        assert result.english == "(English) मेरी पेंशन बंद है"

    def test_english_needs_no_translation(self) -> None:
        whisper = ScriptedSpeech("groq", SpeechResult("My road is broken", None, "en", "groq"))

        assert transcribe(WAV, "en", providers=chain(whisper)).english == "My road is broken"

    def test_every_provider_failing_is_a_typed_error(self) -> None:
        broken = ScriptedSpeech("gemini", ProviderError("gemini", "HTTP 500", retryable=True))

        with pytest.raises(AllProvidersFailedError):
            transcribe(WAV, "ta", providers=chain(broken))

    def test_live_transcription_counts_against_the_quota(self, settings: Settings) -> None:
        settings.DAILY_AI_CALLS_PER_USER = 1
        fake = chain(FakeSpeech(), live=True)

        transcribe(WAV, "hi", uid="u", providers=fake)
        with pytest.raises(UsageLimitError):
            transcribe(WAV, "hi", uid="u", providers=fake)

    def test_fake_speech_records_size_and_language_only(self) -> None:
        speech = FakeSpeech()

        speech.transcribe(WAV, "xx", "Unknown")

        assert speech.calls == [(len(WAV), "xx")]


class TestSpeak:
    def test_unprobed_languages_use_the_browser(self) -> None:
        result = speak("नमस्ते", "hi", providers=chain(tts=FakeTTS()))

        assert result.audio is None
        assert result.fallback == "browser"

    def test_unknown_language_uses_the_browser(self) -> None:
        assert speak("x", "zz", providers=chain(tts=FakeTTS())).fallback == "browser"

    def test_supported_language_returns_wav(self, monkeypatch: pytest.MonkeyPatch) -> None:
        supported = legal_data.find_language("hi")
        assert supported is not None
        monkeypatch.setattr(
            "ai.tts.find_language",
            lambda _code: supported.model_copy(update={"gemini_tts_supported": True}),
        )

        result = speak("नमस्ते", "hi", providers=chain(tts=FakeTTS()))

        assert result.audio is not None
        assert result.audio[:4] == b"RIFF"

    def test_tts_failure_falls_back_to_the_browser(self, monkeypatch: pytest.MonkeyPatch) -> None:
        supported = legal_data.find_language("hi")
        assert supported is not None
        monkeypatch.setattr(
            "ai.tts.find_language",
            lambda _code: supported.model_copy(update={"gemini_tts_supported": True}),
        )

        class BrokenTTS:
            name = "gemini"

            def synthesize(self, text: str, language_code: str) -> bytes:
                raise ProviderError("gemini", "HTTP 503", retryable=True)

        assert speak("नमस्ते", "hi", providers=chain(tts=BrokenTTS())).fallback == "browser"

    def test_bhashini_speaks_languages_gemini_does_not(self) -> None:
        class BhashiniVoice:
            name = "bhashini"

            def synthesize(self, text: str, language_code: str) -> bytes:
                return FakeTTS().synthesize(text, language_code)

        result = speak("नमस्ते", "hi", providers=chain(tts=BhashiniVoice()))

        assert result.audio is not None

    def test_no_tts_provider_uses_the_browser(self) -> None:
        assert speak("hello", "en", providers=chain(tts=None)).fallback == "browser"


class StubModels:
    def __init__(self, result: Any = None, error: BaseException | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


def client(models: StubModels) -> SimpleNamespace:
    return SimpleNamespace(models=models)


class TestGeminiSpeech:
    def test_one_call_returns_transcript_and_english(self) -> None:
        models = StubModels(
            SimpleNamespace(text='{"transcript": "வணக்கம்", "english": "Hello", "language": "ta"}')
        )

        result = GeminiSpeech(client(models), "flash").transcribe(WAV, "ta", "Tamil")

        assert (result.transcript, result.english, result.provider) == ("வணக்கம்", "Hello", "gemini")
        contents = models.calls[0]["contents"]
        assert contents[0].inline_data.mime_type == "audio/wav"
        assert "spoken in Tamil" in contents[1]

    def test_invalid_json_is_a_non_retryable_failure(self) -> None:
        models = StubModels(SimpleNamespace(text="no json"))

        with pytest.raises(ProviderError) as caught:
            GeminiSpeech(client(models), "flash").transcribe(WAV, "ta", "Tamil")

        assert caught.value.retryable is False

    def test_api_errors_are_mapped(self) -> None:
        models = StubModels(
            error=errors.APIError(429, {"error": {"code": 429, "message": "x", "status": "X"}})
        )

        with pytest.raises(ProviderError) as caught:
            GeminiSpeech(client(models), "flash").transcribe(WAV, "ta", "Tamil")

        assert caught.value.retryable is True


class TestGeminiTTS:
    def blob_response(
        self, data: bytes | None, mime: str = "audio/L16;codec=pcm;rate=24000"
    ) -> SimpleNamespace:
        part = SimpleNamespace(
            inline_data=SimpleNamespace(data=data, mime_type=mime) if data is not None else None
        )
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    def test_wraps_pcm_as_wav_with_the_right_rate(self) -> None:
        models = StubModels(self.blob_response(b"\x00\x00" * 2400))

        audio = GeminiTTS(client(models), "tts-model").synthesize("नमस्ते", "hi")

        assert audio[:4] == b"RIFF"
        assert int.from_bytes(audio[24:28], "little") == 24_000
        config = models.calls[0]["config"]
        assert config.response_modalities == ["AUDIO"]
        assert config.speech_config.voice_config.prebuilt_voice_config.voice_name == "Kore"

    @pytest.mark.parametrize(
        "response", [SimpleNamespace(candidates=[]), SimpleNamespace(candidates=None)]
    )
    def test_missing_audio_is_an_error(self, response: SimpleNamespace) -> None:
        with pytest.raises(ProviderError, match="no audio"):
            GeminiTTS(client(StubModels(response)), "tts").synthesize("x", "hi")

    def test_empty_blob_is_an_error(self) -> None:
        with pytest.raises(ProviderError, match="no audio"):
            GeminiTTS(client(StubModels(self.blob_response(None))), "tts").synthesize("x", "hi")

    def test_api_errors_are_mapped(self) -> None:
        models = StubModels(
            error=errors.APIError(500, {"error": {"code": 500, "message": "x", "status": "X"}})
        )

        with pytest.raises(ProviderError):
            GeminiTTS(client(models), "tts").synthesize("x", "hi")


TRANSCRIBE_URL = f"{GROQ_BASE_URL}/audio/transcriptions"


class TestGroqWhisper:
    @respx.mock
    def test_uploads_the_wav_and_returns_text(self) -> None:
        route = respx.post(TRANSCRIBE_URL).mock(
            return_value=httpx.Response(200, json={"text": " मेरी पेंशन "})
        )

        result = GroqWhisper("key", "whisper-large-v3").transcribe(WAV, "hi", "Hindi")

        assert result.transcript == "मेरी पेंशन"
        assert result.english is None
        body = route.calls[0].request.content
        assert b"whisper-large-v3" in body
        assert b'name="language"' in body
        assert b"audio/wav" in body

    @respx.mock
    @pytest.mark.parametrize(("status", "retryable"), [(429, True), (502, True), (400, False)])
    def test_http_errors(self, status: int, retryable: bool) -> None:
        respx.post(TRANSCRIBE_URL).mock(return_value=httpx.Response(status, json={}))

        with pytest.raises(ProviderError) as caught:
            GroqWhisper("key", "w").transcribe(WAV, "hi", "Hindi")

        assert caught.value.retryable is retryable

    @respx.mock
    def test_timeouts_and_malformed_bodies(self) -> None:
        respx.post(TRANSCRIBE_URL).mock(side_effect=httpx.ReadTimeout("slow"))
        with pytest.raises(ProviderError) as timeout:
            GroqWhisper("key", "w").transcribe(WAV, "hi", "Hindi")
        assert timeout.value.retryable is True

        respx.post(TRANSCRIBE_URL).mock(return_value=httpx.Response(200, json={"no": "text"}))
        with pytest.raises(ProviderError) as malformed:
            GroqWhisper("key", "w").transcribe(WAV, "hi", "Hindi")
        assert malformed.value.retryable is False
