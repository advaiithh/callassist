"""Speech to text: the original-script transcript plus an English translation.

Gemini returns both in one call. If it fails, Groq Whisper gives the
transcript, and the English is filled in by a second, text-only translation
call. The recording is never stored: it exists only in this request's memory.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from ai.base import Providers, SpeechResult, get_providers
from ai.errors import AllProvidersFailedError, ProviderError
from ai.llm import complete_json
from ai.schemas import Translation
from ai.usage import enforce_ai_policy
from legal.data import find_language

logger = logging.getLogger("callassist.ai")


@dataclass(frozen=True)
class TranscriptionResult:
    """What the citizen said, in their script and in English."""

    transcript: str
    english: str
    language: str
    provider: str


def _language_name(code: str) -> str:
    language = find_language(code)
    return language.name if language else code


def transcribe(
    wav: bytes, language_code: str, *, uid: str | None = None, providers: Providers | None = None
) -> TranscriptionResult:
    """Transcribe a validated WAV recording and make sure an English version exists."""
    chosen = providers or get_providers()
    enforce_ai_policy(uid, live=chosen.live)
    name = _language_name(language_code)

    heard: SpeechResult | None = None
    for provider in chosen.speech:
        try:
            heard = provider.transcribe(wav, language_code, name)
            break
        except ProviderError as exc:
            logger.info(
                "ai_call prompt=transcribe provider=%s outcome=error retryable=%s",
                provider.name,
                exc.retryable,
            )
    if heard is None:
        msg = "Every speech provider failed."
        raise AllProvidersFailedError(msg)
    logger.info("ai_call prompt=transcribe provider=%s outcome=ok", heard.provider)

    english = heard.english
    if not english:
        if language_code == "en":
            english = heard.transcript
        else:
            english = complete_json(
                "to_english",
                {"source_language": name, "text": heard.transcript},
                Translation,
                providers=chosen,
            ).text
    return TranscriptionResult(
        transcript=heard.transcript,
        english=english,
        language=language_code,
        provider=heard.provider,
    )
