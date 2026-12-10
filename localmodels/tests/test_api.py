"""The service's HTTP contract, with fake engines."""

from __future__ import annotations

import io
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from app.audio import AudioError, decode_wav
from app.engines import Engines, fake_engines
from app.languages import ASR_LANGUAGES, FLORES, is_translatable
from app.main import create_app

KEY = {"X-Local-Models-Key": "secret"}


def wav(seconds: float = 1.0, *, rate: int = 16_000, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        frames = int(seconds * rate)
        writer.writeframes(struct.pack(f"<{frames * channels}h", *([1000] * frames * channels)))
    return buffer.getvalue()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(fake_engines(), api_key="secret"))


class TestHealth:
    def test_reports_the_loaded_models_without_a_key(self, client: TestClient) -> None:
        body = client.get("/health").json()

        assert body["status"] == "ok"
        assert body["models"] == {
            "asr": "fake-asr",
            "translate": "fake-translation",
            "ner": "fake-ner",
        }

    def test_missing_models_are_null_and_their_endpoints_503(self) -> None:
        bare = TestClient(create_app(Engines(asr=None, translation=None, ner=None), api_key=""))

        assert bare.get("/health").json()["models"] == {"asr": None, "translate": None, "ner": None}
        assert bare.post("/asr", files={"audio": ("a.wav", wav())},
                         data={"language": "hi"}).status_code == 503  # fmt: skip
        assert bare.post("/translate", json={"text": "x", "source": "hi", "target": "en"}
                         ).status_code == 503  # fmt: skip
        assert bare.post("/ner", json={"text": "x"}).status_code == 503


class TestKey:
    @pytest.mark.parametrize("headers", [{}, {"X-Local-Models-Key": "wrong"}])
    def test_every_model_call_needs_the_key(
        self, client: TestClient, headers: dict[str, str]
    ) -> None:
        assert client.post("/ner", json={"text": "x"}, headers=headers).status_code == 401
        assert client.post("/translate", json={"text": "x", "source": "hi", "target": "en"},
                           headers=headers).status_code == 401  # fmt: skip

    def test_no_key_configured_means_open(self) -> None:
        open_client = TestClient(create_app(fake_engines(), api_key=""))

        assert open_client.post("/ner", json={"text": "Ravi Kumar"}).status_code == 200


class TestAsr:
    def test_transcribes(self, client: TestClient) -> None:
        response = client.post(
            "/asr", files={"audio": ("note.wav", wav(2.5))}, data={"language": "ta"}, headers=KEY
        )

        assert response.status_code == 200
        body = response.json()
        assert body["transcript"] == "[ta] 2.5 seconds of speech"
        assert body["language"] == "ta"
        assert body["latency_ms"] >= 0

    @pytest.mark.parametrize(
        ("audio", "language", "detail"),
        [
            (wav(), "en", "unsupported language"),
            (wav(), "xx", "unsupported language"),
            (b"not audio", "hi", "not a WAV file"),
            (wav(rate=44_100), "hi", "expected 16 kHz mono 16-bit WAV"),
            (wav(channels=2), "hi", "expected 16 kHz mono 16-bit WAV"),
            (wav(0), "hi", "empty recording"),
        ],
    )
    def test_rejects(self, client: TestClient, audio: bytes, language: str, detail: str) -> None:
        response = client.post(
            "/asr", files={"audio": ("a.wav", audio)}, data={"language": language}, headers=KEY
        )

        assert response.status_code == 422
        assert response.json()["detail"] == detail


class TestTranslate:
    @pytest.mark.parametrize(("source", "target"), [("hi", "en"), ("en", "ta")])
    def test_both_directions(self, client: TestClient, source: str, target: str) -> None:
        response = client.post(
            "/translate", json={"text": "[PHONE_0] wrote", "source": source, "target": target},
            headers=KEY,
        )  # fmt: skip

        assert response.json()["text"] == f"({source}→{target}) [PHONE_0] wrote"

    @pytest.mark.parametrize(
        "body",
        [
            {"text": "x", "source": "hi", "target": "ta"},
            {"text": "x", "source": "en", "target": "en"},
            {"text": "x", "source": "xx", "target": "en"},
        ],
    )
    def test_only_english_pairs(self, client: TestClient, body: dict[str, str]) -> None:
        assert client.post("/translate", json=body, headers=KEY).status_code == 422

    @pytest.mark.parametrize(
        "body",
        [{}, {"text": "", "source": "hi", "target": "en"},
         {"text": "x" * 5001, "source": "hi", "target": "en"},
         {"text": "x", "source": "hi", "target": "en", "extra": 1}],
    )  # fmt: skip
    def test_validates_the_body(self, client: TestClient, body: dict[str, object]) -> None:
        assert client.post("/translate", json=body, headers=KEY).status_code == 422


class TestNer:
    def test_finds_people(self, client: TestClient) -> None:
        response = client.post(
            "/ner", json={"text": "The officer met Ravi Kumar today."}, headers=KEY
        )

        assert response.json()["entities"] == [
            {"start": 16, "end": 26, "label": "PER", "text": "Ravi Kumar"}
        ]


class TestAudio:
    def test_decodes_to_unit_floats(self) -> None:
        samples = decode_wav(wav(0.5))

        assert len(samples) == 8000
        assert samples[0] == pytest.approx(1000 / 32768)

    def test_limits(self) -> None:
        with pytest.raises(AudioError, match="longer than 1 seconds"):
            decode_wav(wav(2), max_seconds=1)
        with pytest.raises(AudioError, match="too large"):
            decode_wav(b"\0" * 2_000_001)
        with pytest.raises(AudioError, match="empty"):
            decode_wav(b"")


class TestLanguages:
    def test_twenty_two_scheduled_languages_plus_english(self) -> None:
        assert len(ASR_LANGUAGES) == 22
        assert set(FLORES) - ASR_LANGUAGES == {"en"}

    def test_pairs(self) -> None:
        assert is_translatable("hi", "en")
        assert is_translatable("en", "or")
        assert not is_translatable("hi", "bn")
        assert not is_translatable("en", "fr")
