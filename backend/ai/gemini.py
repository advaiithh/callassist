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

from ai.audio import pcm_to_wav, sample_rate_from_mime
from ai.base import LLMRequest, LLMResponse, SpeechResult
from ai.errors import ProviderError
from ai.schemas import DocumentText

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


class GeminiSpeech:
    """One Gemini call: verbatim transcript in the original script plus an English translation."""

    name = "gemini"

    def __init__(self, client: Any, model: str) -> None:
        self._client = client
        self.model = model

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """Send the WAV with the ``transcribe.v1`` prompt and parse the JSON answer."""
        from ai.llm import parse_json  # noqa: PLC0415 - avoid an import cycle
        from ai.prompts import render_prompt  # noqa: PLC0415
        from ai.schemas import Transcription  # noqa: PLC0415

        prompt = render_prompt(
            "transcribe", {"language": language_name, "language_code": language_code}
        )
        config = types.GenerateContentConfig(temperature=0, response_mime_type="application/json")
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), prompt],
                config=config,
            )
        except _HANDLED as exc:
            raise _to_provider_error(self.name, exc) from exc
        try:
            parsed = parse_json(response.text or "", Transcription)
        except ValueError as exc:  # includes pydantic.ValidationError
            raise ProviderError(self.name, "invalid transcription JSON", retryable=False) from exc
        return SpeechResult(
            transcript=parsed.transcript,
            english=parsed.english,
            language=language_code,
            provider=self.name,
        )


class GeminiTTS:
    """Gemini text-to-speech; the raw PCM it returns is wrapped as WAV."""

    name = "gemini"

    def __init__(self, client: Any, model: str, voice: str = "Kore") -> None:
        self._client = client
        self.model = model
        self.voice = voice

    def synthesize(self, text: str, language_code: str) -> bytes:
        """Return a WAV file of ``text`` read aloud."""
        del language_code  # the model detects the language from the text
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.voice)
                )
            ),
        )
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=text, config=config
            )
            blob = response.candidates[0].content.parts[0].inline_data
        except _HANDLED as exc:
            raise _to_provider_error(self.name, exc) from exc
        except (AttributeError, IndexError, TypeError) as exc:
            raise ProviderError(self.name, "no audio in response", retryable=False) from exc
        if blob is None or not blob.data:
            raise ProviderError(self.name, "no audio in response", retryable=False)
        return pcm_to_wav(blob.data, sample_rate=sample_rate_from_mime(blob.mime_type))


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


class GeminiVision:
    """Reads a photographed letter verbatim with the ``read_document.v1`` prompt."""

    name = "gemini"

    def __init__(self, client: Any, model: str) -> None:
        self._client = client
        self.model = model

    def read(self, image: bytes, mime_type: str) -> DocumentText:
        """Send the image with the prompt and parse the JSON answer."""
        from ai.llm import parse_json  # noqa: PLC0415 - avoid an import cycle
        from ai.prompts import render_prompt  # noqa: PLC0415

        prompt = render_prompt("read_document", {})
        config = types.GenerateContentConfig(temperature=0, response_mime_type="application/json")
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=[types.Part.from_bytes(data=image, mime_type=mime_type), prompt],
                config=config,
            )
        except _HANDLED as exc:
            raise _to_provider_error(self.name, exc) from exc
        try:
            return parse_json(response.text or "", DocumentText)
        except ValueError as exc:  # includes pydantic.ValidationError
            raise ProviderError(self.name, "invalid document JSON", retryable=False) from exc
