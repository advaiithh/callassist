"""Gemini (Google AI Studio free tier) providers, using the official ``google-genai`` SDK.

The SDK client is injected, so tests drive these classes with a stand-in
client and never touch the network. Errors become ``ProviderError``: 429, 5xx
and network timeouts are retryable; anything else is not.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from ai.base import LLMRequest, LLMResponse
from ai.errors import ProviderError

_TOO_MANY_REQUESTS = 429
_SERVER_ERROR = 500

try:  # google-genai may use the httpx2 fork for transport.
    import httpx2

    _TRANSPORT_ERRORS: tuple[type[BaseException], ...] = (
        httpx.TransportError,
        httpx2.TransportError,
        TimeoutError,
        ConnectionError,
    )
except ImportError:  # pragma: no cover - depends on the installed SDK version
    _TRANSPORT_ERRORS = (httpx.TransportError, TimeoutError, ConnectionError)

#: Every failure the SDK can raise that becomes a ``ProviderError``.
_HANDLED: tuple[type[BaseException], ...] = (errors.APIError, *_TRANSPORT_ERRORS)


def make_client(api_key: str) -> genai.Client:
    """A Gemini Developer API client (API key from Google AI Studio)."""
    return genai.Client(api_key=api_key)


def _to_provider_error(name: str, exc: BaseException) -> ProviderError:
    if isinstance(exc, errors.APIError):
        code = int(exc.code)
        retryable = code == _TOO_MANY_REQUESTS or code >= _SERVER_ERROR
        return ProviderError(name, f"HTTP {code}", retryable=retryable, status=code)
    return ProviderError(name, type(exc).__name__, retryable=True)


class GeminiLLM:
    """Gemini text generation with JSON output."""

    name = "gemini"

    def __init__(self, client: Any, model: str) -> None:
        self._client = client
        self.model = model

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Call ``models.generate_content`` and return its text."""
        config = types.GenerateContentConfig(
            temperature=request.temperature,
            system_instruction=request.system,
            response_mime_type="application/json" if request.json_mode else None,
            http_options=types.HttpOptions(timeout=int(request.timeout_s * 1000)),
        )
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=request.prompt, config=config
            )
        except _HANDLED as exc:
            raise _to_provider_error(self.name, exc) from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        usage = getattr(response, "usage_metadata", None)
        tokens = getattr(usage, "total_token_count", None) if usage else None
        return LLMResponse(
            text=response.text or "",
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            total_tokens=tokens,
        )


class GeminiEmbedder:
    """Gemini embeddings for authority search."""

    name = "gemini"

    def __init__(self, client: Any, model: str) -> None:
        self._client = client
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` in one call."""
        try:
            response = self._client.models.embed_content(model=self.model, contents=texts)
        except _HANDLED as exc:
            raise _to_provider_error(self.name, exc) from exc
        return [list(embedding.values or []) for embedding in response.embeddings or []]
