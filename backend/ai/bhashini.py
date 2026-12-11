"""Bhashini (Digital India) speech, translation and voice for Indian languages.

Bhashini's ULCA/Dhruva APIs cover the 22 scheduled languages. Every call is
two steps:

1. **Config:** ``getModelsPipeline`` (headers ``userID`` and ``ulcaApiKey``)
   returns the inference URL, the inference key header and a ``serviceId`` for
   the task and language. It is cached for an hour.
2. **Compute:** the task itself (``asr``, ``translation`` or ``tts``) at that URL.

Opt-in only (``BHASHINI_USER_ID``, ``BHASHINI_API_KEY``, ``BHASHINI_PIPELINE_ID``).
Bhashini's documentation says the free APIs are for proofs of concept;
production use needs its paid plan (docs/DECISIONS.md, D-106). Errors become
``ProviderError``: timeouts, network errors and 5xx are retryable.
"""

from __future__ import annotations

import base64
import binascii
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from ai.base import SpeechResult
from ai.errors import ProviderError

CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
CONFIG_TTL_SECONDS = 3600.0
#: The app records 16 kHz mono WAV (ai/audio.py).
SAMPLE_RATE = 16_000
_SERVER_ERROR = 500


@dataclass(frozen=True)
class _Endpoint:
    url: str
    header: tuple[str, str]
    service_id: str


class BhashiniClient:
    """The two-step Bhashini pipeline, with the config step cached."""

    name = "bhashini"

    def __init__(  # noqa: PLR0913 - credentials plus injectable transport and clock
        self,
        user_id: str,
        api_key: str,
        pipeline_id: str,
        *,
        timeout_s: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._auth = {"userID": user_id, "ulcaApiKey": api_key}
        self._pipeline_id = pipeline_id
        self._http = httpx.Client(timeout=timeout_s, transport=transport)
        self._clock = clock
        self._cache: dict[tuple[str, str, str | None], tuple[float, _Endpoint]] = {}

    def _post(self, url: str, body: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        try:
            response = self._http.post(url, json=body, headers=headers)
        except httpx.TransportError as exc:
            raise ProviderError(self.name, type(exc).__name__, retryable=True) from exc
        if response.status_code != httpx.codes.OK:
            raise ProviderError(
                self.name, f"HTTP {response.status_code}",
                retryable=response.status_code >= _SERVER_ERROR, status=response.status_code,
            )  # fmt: skip
        try:
            data: dict[str, Any] = response.json()
        except ValueError as exc:
            raise ProviderError(self.name, "invalid JSON", retryable=False) from exc
        return data

    @staticmethod
    def _language(source: str, target: str | None) -> dict[str, str]:
        language = {"sourceLanguage": source}
        if target is not None:
            language["targetLanguage"] = target
        return language

    def _endpoint(self, task: str, source: str, target: str | None = None) -> _Endpoint:
        key = (task, source, target)
        cached = self._cache.get(key)
        if cached is not None and self._clock() - cached[0] < CONFIG_TTL_SECONDS:
            return cached[1]
        body = {
            "pipelineTasks": [
                {"taskType": task, "config": {"language": self._language(source, target)}}
            ],
            "pipelineRequestConfig": {"pipelineId": self._pipeline_id},
        }
        data = self._post(CONFIG_URL, body, self._auth)
        try:
            inference = data["pipelineInferenceAPIEndPoint"]
            api_key = inference["inferenceApiKey"]
            configs = data["pipelineResponseConfig"][0]["config"]
            service_id = next(
                str(item["serviceId"])
                for item in configs
                if item["language"]["sourceLanguage"] == source
                and (target is None or item["language"].get("targetLanguage") == target)
            )
            endpoint = _Endpoint(
                url=str(inference["callbackUrl"]),
                header=(str(api_key["name"]), str(api_key["value"])),
                service_id=service_id,
            )
        except (KeyError, IndexError, TypeError, StopIteration) as exc:
            msg = f"no {task} service for {source}{f'->{target}' if target else ''}"
            raise ProviderError(self.name, msg, retryable=False) from exc
        self._cache[key] = (self._clock(), endpoint)
        return endpoint

    def _compute(
        self, task: str, source: str, target: str | None, extra: dict[str, Any],
        input_data: dict[str, Any],
    ) -> dict[str, Any]:  # fmt: skip
        endpoint = self._endpoint(task, source, target)
        config = {
            "language": self._language(source, target),
            "serviceId": endpoint.service_id,
            **extra,
        }
        body = {"pipelineTasks": [{"taskType": task, "config": config}], "inputData": input_data}
        data = self._post(endpoint.url, body, {endpoint.header[0]: endpoint.header[1]})
        try:
            result: dict[str, Any] = data["pipelineResponse"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(self.name, f"malformed {task} response", retryable=False) from exc
        return result

    def transcribe(self, wav: bytes, language_code: str) -> str:
        """Speech to text for a 16 kHz WAV recording."""
        result = self._compute(
            "asr", language_code, None,
            {"audioFormat": "wav", "samplingRate": SAMPLE_RATE},
            {"input": [{"source": None}],
             "audio": [{"audioContent": base64.b64encode(wav).decode("ascii")}]},
        )  # fmt: skip
        return _text(result, "source", self.name)

    def translate(self, text: str, source_code: str, target_code: str) -> str:
        """Machine translation between two languages."""
        result = self._compute(
            "translation", source_code, target_code, {},
            {"input": [{"source": text}], "audio": [{"audioContent": None}]},
        )  # fmt: skip
        return _text(result, "target", self.name)

    def synthesize(self, text: str, language_code: str, gender: str = "female") -> bytes:
        """Text to speech; Bhashini returns base64 WAV."""
        result = self._compute(
            "tts", language_code, None, {"gender": gender},
            {"input": [{"source": text}], "audio": [{"audioContent": None}]},
        )  # fmt: skip
        try:
            return base64.b64decode(str(result["audio"][0]["audioContent"]), validate=True)
        except (KeyError, IndexError, TypeError, binascii.Error) as exc:
            raise ProviderError(self.name, "malformed tts response", retryable=False) from exc


def _text(result: dict[str, Any], field: str, provider: str) -> str:
    try:
        text = str(result["output"][0][field] or "").strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(provider, "malformed response", retryable=False) from exc
    return text


class BhashiniSpeech:
    """Speech to text; the English comes from the translation chain afterwards."""

    name = "bhashini"

    def __init__(self, client: BhashiniClient) -> None:
        self._client = client

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """Transcribe the recording in its own language and script."""
        del language_name
        transcript = self._client.transcribe(wav, language_code)
        return SpeechResult(
            transcript=transcript,
            english=transcript if language_code == "en" else None,
            language=language_code,
            provider=self.name,
        )


class BhashiniTranslator:
    """Machine translation (IndicTrans2 behind Bhashini)."""

    name = "bhashini"

    def __init__(self, client: BhashiniClient) -> None:
        self._client = client

    def translate(self, text: str, source_code: str, target_code: str) -> str:
        """Translate ``text``."""
        return self._client.translate(text, source_code, target_code)


class BhashiniTTS:
    """A natural voice for every scheduled language."""

    name = "bhashini"

    def __init__(self, client: BhashiniClient) -> None:
        self._client = client

    def synthesize(self, text: str, language_code: str) -> bytes:
        """Return a playable WAV file."""
        return self._client.synthesize(text, language_code)
