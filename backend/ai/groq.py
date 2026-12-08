"""Groq (free tier) fallback, through its OpenAI-compatible HTTP API.

Plain ``httpx`` is used, so tests mock it with ``respx``. 429, 5xx and network
timeouts are retryable; other 4xx responses and malformed bodies are not.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from ai.base import LLMRequest, LLMResponse
from ai.errors import ProviderError

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
_TOO_MANY_REQUESTS = 429
_SERVER_ERROR = 500
_CLIENT_ERROR = 400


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

        status = response.status_code
        if status == _TOO_MANY_REQUESTS or status >= _SERVER_ERROR:
            raise ProviderError(self.name, f"HTTP {status}", retryable=True, status=status)
        if status >= _CLIENT_ERROR:
            raise ProviderError(self.name, f"HTTP {status}", retryable=False, status=status)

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
