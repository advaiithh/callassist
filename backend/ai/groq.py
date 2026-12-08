"""Groq (free tier) fallback, through its OpenAI-compatible HTTP API.

Plain ``httpx`` is used, so tests mock it with ``respx``. 429, 5xx and network
timeouts are retryable; other 4xx responses and malformed bodies are not.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from ai.base import LLMRequest, LLMResponse, SpeechResult
from ai.errors import ProviderError

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
_TOO_MANY_REQUESTS = 429
_SERVER_ERROR = 500
_CLIENT_ERROR = 400


def _raise_for_status(name: str, response: httpx.Response) -> None:
    status = response.status_code
    if status == _TOO_MANY_REQUESTS or status >= _SERVER_ERROR:
        raise ProviderError(name, f"HTTP {status}", retryable=True, status=status)
    if status >= _CLIENT_ERROR:
        raise ProviderError(name, f"HTTP {status}", retryable=False, status=status)


class GroqWhisper:
    """Whisper large-v3 on Groq: transcript only (the caller translates to English)."""

    name = "groq"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self.model = model
        self._client = client or httpx.Client(base_url=GROQ_BASE_URL)

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """POST ``/audio/transcriptions`` with the WAV as a multipart upload."""
        del language_name
        try:
            response = self._client.post(
                f"{GROQ_BASE_URL}/audio/transcriptions",
                files={"file": ("note.wav", wav, "audio/wav")},
                data={"model": self.model, "language": language_code, "response_format": "json"},
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=60.0,
            )
        except httpx.TransportError as exc:
            raise ProviderError(self.name, type(exc).__name__, retryable=True) from exc
        _raise_for_status(self.name, response)
        try:
            text = str(response.json()["text"]).strip()
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError(self.name, "malformed response", retryable=False) from exc
        return SpeechResult(
            transcript=text, english=None, language=language_code, provider=self.name
        )


class GroqLLM:
    """Groq chat completions with JSON output."""

    name = "groq"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self.model = model
        self._client = client or httpx.Client(base_url=GROQ_BASE_URL)

    def generate(self, request: LLMRequest) -> LLMResponse:
        """POST ``/chat/completions`` and return the first choice's text."""
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": request.temperature,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}
        started = time.perf_counter()
        try:
            response = self._client.post(
                f"{GROQ_BASE_URL}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=request.timeout_s,
            )
        except httpx.TransportError as exc:
            raise ProviderError(self.name, type(exc).__name__, retryable=True) from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        _raise_for_status(self.name, response)

        try:
            body = response.json()
            text = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(self.name, "malformed response", retryable=False) from exc
        usage = body.get("usage") or {}
        return LLMResponse(
            text=str(text or ""),
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            total_tokens=usage.get("total_tokens"),
        )
