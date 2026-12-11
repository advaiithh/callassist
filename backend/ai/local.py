"""Clients for the self-hosted models in ``localmodels/`` (privacy mode, Phase 9).

- ``LocalSpeech``: IndicConformer transcribes, then IndicTrans2 gives the English.
  With ``SPEECH_PROVIDER=local`` it is the only speech provider: recordings never
  leave infrastructure the operator controls, and there is no cloud fallback.
- ``LocalTranslator``: IndicTrans2 translates questions and letters
  (``TRANSLATION_PROVIDER=local``).
- ``LocalNames``: IndicNER finds people's names so they can be masked before any
  text reaches an LLM (``NER_PROVIDER=local``).

Errors become ``ProviderError``: timeouts, network errors and 5xx are retryable.
"""

from __future__ import annotations

from typing import Any

import httpx

from ai.base import SpeechResult
from ai.errors import ProviderError

_SERVER_ERROR = 500


class _Client:
    """Shared HTTP plumbing: base URL, key header, timeouts, error mapping."""

    name = "local"

    def __init__(
        self, base_url: str, key: str = "", *, timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:  # fmt: skip
        headers = {"X-Local-Models-Key": key} if key else {}
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=timeout_s,
            transport=transport,
        )

    def _post(self, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._http.post(path, **kwargs)
        except httpx.TransportError as exc:
            raise ProviderError(self.name, type(exc).__name__, retryable=True) from exc
        if response.status_code >= _SERVER_ERROR:
            raise ProviderError(
                self.name, f"HTTP {response.status_code}", retryable=True,
                status=response.status_code,
            )  # fmt: skip
        if response.status_code != httpx.codes.OK:
            raise ProviderError(
                self.name, f"HTTP {response.status_code}", retryable=False,
                status=response.status_code,
            )  # fmt: skip
        try:
            body: dict[str, Any] = response.json()
        except ValueError as exc:
            raise ProviderError(self.name, "invalid JSON", retryable=False) from exc
        return body


class LocalSpeech(_Client):
    """Speech to text (and its English) on the operator's own server."""

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """Transcribe with IndicConformer; translate to English with IndicTrans2."""
        del language_name
        heard = self._post(
            "/asr",
            files={"audio": ("note.wav", wav, "audio/wav")},
            data={"language": language_code},
        )
        transcript = str(heard.get("transcript", "")).strip()
        english: str | None = transcript if language_code == "en" else None
        if transcript and english is None:
            translated = self._post(
                "/translate", json={"text": transcript, "source": language_code, "target": "en"}
            )
            english = str(translated.get("text", "")).strip() or None
        return SpeechResult(
            transcript=transcript, english=english, language=language_code, provider=self.name
        )


class LocalTranslator(_Client):
    """Translation with IndicTrans2 on the operator's own server."""

    def translate(self, text: str, source_code: str, target_code: str) -> str:
        """Translate ``text`` between two language codes."""
        body = self._post(
            "/translate", json={"text": text, "source": source_code, "target": target_code}
        )
        translated = str(body.get("text", "")).strip()
        if not translated:
            raise ProviderError(self.name, "empty translation", retryable=False)
        return translated


class LocalNames(_Client):
    """Finds people's names with IndicNER."""

    def people(self, text: str) -> list[str]:
        """Every person's name in ``text``, longest first."""
        if not text.strip():
            return []
        found = self._post("/ner", json={"text": text[:5000]})
        names = {
            str(entity.get("text", "")).strip()
            for entity in found.get("entities", [])
            if entity.get("label") == "PER"
        }
        return sorted((name for name in names if name), key=len, reverse=True)
