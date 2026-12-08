"""Tests for /api/transcribe/, /api/speak/ and /api/languages/."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from pytest_django.fixtures import Settings
from rest_framework.test import APIClient

from ai.audio import pcm_to_wav, silence_wav
from ai.errors import AllProvidersFailedError, UsageLimitError
from ai.tts import SpeakResult


def upload(data: bytes, name: str = "note.wav") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type="audio/wav")


def post_audio(client: APIClient, data: bytes, language: str = "hi") -> Any:
    return client.post(
        "/api/transcribe/", {"audio": upload(data), "language": language}, format="multipart"
    )


class TestTranscribe:
    def test_fake_transcription_end_to_end(self, alice: APIClient) -> None:
        response = post_audio(alice, silence_wav(2))

        assert response.status_code == 200
        body = response.json()
        assert "पेंशन" in body["transcript"]
        assert body["english"].startswith("My family pension")
        assert body == {**body, "language": "hi", "provider": "fake"}

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert post_audio(anonymous, silence_wav(1)).status_code == 401

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            (b"definitely not a wav file", "not a WAV"),
            (pcm_to_wav(b"\x00\x00" * 44_100, sample_rate=44_100), "unexpected format"),
            (silence_wav(61), "longer than 60 seconds"),
        ],
    )
    def test_rejects_bad_audio(self, alice: APIClient, data: bytes, message: str) -> None:
        response = post_audio(alice, data)

        assert response.status_code == 400
        assert message in response.json()["detail"]

    def test_rejects_oversized_uploads_with_413(self, alice: APIClient, settings: Settings) -> None:
        settings.MAX_UPLOAD_BYTES = 10_000

        response = post_audio(alice, silence_wav(1) + b"\x00" * 100_000)

        assert response.status_code == 413

    def test_rejects_files_over_the_limit_that_slip_under_the_envelope(
        self, alice: APIClient, settings: Settings
    ) -> None:
        settings.MAX_UPLOAD_BYTES = 20_000

        response = post_audio(alice, silence_wav(1))

        assert response.status_code == 400
        assert "too large" in response.json()["detail"]

    def test_missing_audio(self, alice: APIClient) -> None:
        response = alice.post("/api/transcribe/", {"language": "hi"}, format="multipart")

        assert response.status_code == 400

    @pytest.mark.parametrize("language", ["", "xx", "Hindi"])
    def test_unsupported_language(self, alice: APIClient, language: str) -> None:
        assert post_audio(alice, silence_wav(1), language).status_code == 400

    def test_ai_outage_is_a_friendly_503(
        self, alice: APIClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.views.transcribe", down)

        response = post_audio(alice, silence_wav(1))

        assert response.status_code == 503
        assert "type a few more details" in response.json()["detail"]

    def test_quota_exhausted_is_429(
        self, alice: APIClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def limited(*_args: Any, **_kwargs: Any) -> Any:
            msg = "You have used today's AI help."
            raise UsageLimitError(msg)

        monkeypatch.setattr("conversation.views.transcribe", limited)

        response = post_audio(alice, silence_wav(1))

        assert response.status_code == 429
        assert "today's AI help" in response.json()["detail"]


class TestSpeak:
    def test_browser_fallback_for_unprobed_languages(self, alice: APIClient) -> None:
        response = alice.post("/api/speak/", {"text": "नमस्ते", "language": "hi"}, format="json")

        assert response.status_code == 200
        assert response.json() == {"fallback": "browser"}

    def test_returns_wav_audio_when_available(
        self, alice: APIClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "conversation.views.speak",
            lambda *_a, **_k: SpeakResult(audio=silence_wav(0.1), fallback=None),
        )

        response = alice.post("/api/speak/", {"text": "Hello", "language": "en"}, format="json")

        assert response.status_code == 200
        assert response["Content-Type"] == "audio/wav"
        assert response.content[:4] == b"RIFF"

    @pytest.mark.parametrize(
        "body", [{"text": "", "language": "hi"}, {"text": "x"}, {"text": "x", "language": "zz"}]
    )
    def test_invalid_bodies(self, alice: APIClient, body: dict[str, str]) -> None:
        assert alice.post("/api/speak/", body, format="json").status_code == 400

    def test_ai_errors_are_mapped(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        def limited(*_args: Any, **_kwargs: Any) -> Any:
            msg = "limit"
            raise UsageLimitError(msg)

        monkeypatch.setattr("conversation.views.speak", limited)

        assert (
            alice.post("/api/speak/", {"text": "x", "language": "hi"}, format="json").status_code
            == 429
        )

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert (
            anonymous.post(
                "/api/speak/", {"text": "x", "language": "hi"}, format="json"
            ).status_code
            == 401
        )


class TestLanguages:
    def test_public_list_with_voice_flags(self, anonymous: APIClient) -> None:
        response = anonymous.get("/api/languages/")

        assert response.status_code == 200
        languages = {language["code"]: language for language in response.json()["languages"]}
        assert len(languages) == 23
        assert languages["ta"]["native_name"] == "தமிழ்"
        assert languages["ur"]["direction"] == "rtl"
        assert languages["hi"]["voice_input"] is True, "fake mode can always 'hear'"
        assert languages["hi"]["voice_output"] is False

    def test_live_mode_trusts_only_probed_languages(
        self, anonymous: APIClient, settings: Settings
    ) -> None:
        settings.AI_MODE = "live"

        languages = anonymous.get("/api/languages/").json()["languages"]

        assert all(language["voice_input"] is False for language in languages)
