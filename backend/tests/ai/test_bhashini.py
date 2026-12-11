"""Bhashini: the two-step pipeline (config, then compute), cached, with clean errors."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from ai.bhashini import (
    CONFIG_URL,
    BhashiniClient,
    BhashiniSpeech,
    BhashiniTranslator,
    BhashiniTTS,
)
from ai.errors import ProviderError

INFERENCE_URL = "https://dhruva.example/services/inference/pipeline"


def config_reply(task: str, source: str, target: str | None = None) -> dict[str, Any]:
    language = {"sourceLanguage": source, **({"targetLanguage": target} if target else {})}
    return {
        "languages": [],
        "pipelineResponseConfig": [
            {
                "taskType": task,
                "config": [
                    {"serviceId": "other-service", "language": {"sourceLanguage": "zz"}},
                    {"serviceId": f"{task}-{source}", "modelId": "m", "language": language},
                ],
            }
        ],
        "pipelineInferenceAPIEndPoint": {
            "callbackUrl": INFERENCE_URL,
            "inferenceApiKey": {"name": "Authorization", "value": "inference-key"},
            "isSyncApi": True,
        },
    }


class FakeBhashini:
    """Answers the config and compute calls, and records what was sent."""

    def __init__(self, compute: dict[str, Any], config: dict[str, Any] | None = None) -> None:
        self.compute = compute
        self.config = config
        self.requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append((str(request.url), dict(request.headers), body))
        if str(request.url) == CONFIG_URL:
            if self.config is not None:
                return httpx.Response(200, json=self.config)
            task = body["pipelineTasks"][0]
            language = task["config"]["language"]
            reply = config_reply(
                task["taskType"], language["sourceLanguage"], language.get("targetLanguage")
            )
            return httpx.Response(200, json=reply)
        return httpx.Response(200, json=self.compute)


def client(
    handler: Callable[[httpx.Request], httpx.Response], clock: Callable[[], float] = lambda: 0.0
) -> BhashiniClient:
    return BhashiniClient(
        "user-1", "ulca-key", "pipeline-1", transport=httpx.MockTransport(handler), clock=clock
    )


class TestPipeline:
    def test_asr_sends_the_documented_payload(self) -> None:
        fake = FakeBhashini({"pipelineResponse": [{"output": [{"source": " पानी नहीं आया "}]}]})

        result = BhashiniSpeech(client(fake)).transcribe(b"RIFFwav", "hi", "Hindi")

        assert result.transcript == "पानी नहीं आया"
        assert result.english is None
        assert result.provider == "bhashini"
        (config_url, config_headers, config_body), (url, headers, body) = fake.requests
        assert config_url == CONFIG_URL
        assert config_headers["userid"] == "user-1"
        assert config_headers["ulcaapikey"] == "ulca-key"
        assert config_body["pipelineRequestConfig"] == {"pipelineId": "pipeline-1"}
        assert url == INFERENCE_URL
        assert headers["authorization"] == "inference-key"
        task = body["pipelineTasks"][0]
        assert task["taskType"] == "asr"
        assert task["config"] == {
            "language": {"sourceLanguage": "hi"},
            "serviceId": "asr-hi",
            "audioFormat": "wav",
            "samplingRate": 16000,
        }
        audio = body["inputData"]["audio"][0]["audioContent"]
        assert base64.b64decode(audio) == b"RIFFwav"

    def test_english_speech_is_its_own_english(self) -> None:
        fake = FakeBhashini({"pipelineResponse": [{"output": [{"source": "no water"}]}]})

        result = BhashiniSpeech(client(fake)).transcribe(b"wav", "en", "English")

        assert result.english == "no water"

    def test_translation(self) -> None:
        fake = FakeBhashini(
            {"pipelineResponse": [{"output": [{"source": "hello", "target": "नमस्ते"}]}]}
        )

        assert BhashiniTranslator(client(fake)).translate("hello", "en", "hi") == "नमस्ते"
        task = fake.requests[1][2]["pipelineTasks"][0]
        assert task["config"]["language"] == {"sourceLanguage": "en", "targetLanguage": "hi"}
        assert task["config"]["serviceId"] == "translation-en"

    def test_tts_decodes_the_wav(self) -> None:
        wav = base64.b64encode(b"RIFF....WAVE").decode()
        fake = FakeBhashini({"pipelineResponse": [{"audio": [{"audioContent": wav}]}]})

        assert BhashiniTTS(client(fake)).synthesize("नमस्ते", "hi") == b"RIFF....WAVE"
        assert fake.requests[1][2]["pipelineTasks"][0]["config"]["gender"] == "female"

    def test_config_is_cached_for_an_hour(self) -> None:
        fake = FakeBhashini({"pipelineResponse": [{"output": [{"source": "x"}]}]})
        now = [0.0]
        bhashini = client(fake, clock=lambda: now[0])

        bhashini.transcribe(b"a", "hi")
        bhashini.transcribe(b"b", "hi")
        now[0] = 3601.0
        bhashini.transcribe(b"c", "hi")

        assert [url for url, _, _ in fake.requests].count(CONFIG_URL) == 2


def responder(status: int, payload: Any = None, text: str | None = None) -> Any:
    def handle(request: httpx.Request) -> httpx.Response:
        if text is not None:
            return httpx.Response(status, text=text)
        return httpx.Response(status, json=payload)

    return handle


class TestErrors:
    @pytest.mark.parametrize(
        ("handler", "retryable"),
        [
            (responder(503, {}), True),
            (responder(400, {"message": "Sequence of languages not supported"}), False),
            (responder(200, text="<html>"), False),
        ],
    )
    def test_http_failures(self, handler: Any, retryable: bool) -> None:
        with pytest.raises(ProviderError) as caught:
            client(handler).translate("x", "en", "hi")
        assert caught.value.retryable is retryable

    def test_network_errors_are_retryable(self) -> None:
        def refuse(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        with pytest.raises(ProviderError) as caught:
            client(refuse).translate("x", "en", "hi")
        assert caught.value.retryable is True

    def test_a_language_without_a_service(self) -> None:
        fake = FakeBhashini({}, config=config_reply("translation", "en", "ta"))

        with pytest.raises(ProviderError, match="no translation service for en->hi"):
            client(fake).translate("x", "en", "hi")

    @pytest.mark.parametrize(
        "compute",
        [{}, {"pipelineResponse": []}, {"pipelineResponse": [{"output": []}]}],
    )
    def test_malformed_compute_replies(self, compute: dict[str, Any]) -> None:
        with pytest.raises(ProviderError, match="malformed"):
            client(FakeBhashini(compute)).translate("x", "en", "hi")

    def test_malformed_audio(self) -> None:
        fake = FakeBhashini({"pipelineResponse": [{"audio": [{"audioContent": "not base64!"}]}]})

        with pytest.raises(ProviderError, match="malformed tts"):
            client(fake).synthesize("x", "hi")
