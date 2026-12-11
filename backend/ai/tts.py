"""Read drafts aloud.

Gemini TTS is used for languages where the live probe confirmed it works
(``gemini_tts_supported`` in ``legal/data/languages.json``). For every other
language, or if TTS fails, the answer is ``fallback="browser"`` and the
frontend uses the phone's own ``speechSynthesis``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from ai.base import Providers, get_providers
from ai.errors import ProviderError
from ai.usage import enforce_ai_policy
from legal.data import find_language

logger = logging.getLogger("callassist.ai")

MAX_SPEAK_CHARACTERS = 5000


@dataclass(frozen=True)
class SpeakResult:
    """Either WAV audio, or an instruction to use the browser's voice."""

    audio: bytes | None
    fallback: Literal["browser"] | None


BROWSER = SpeakResult(audio=None, fallback="browser")


def speak(
    text: str, language_code: str, *, uid: str | None = None, providers: Providers | None = None
) -> SpeakResult:
    """Return WAV audio for ``text``, or tell the caller to use the browser's voice."""
    language = find_language(language_code)
    chosen = providers or get_providers()
    if language is None or chosen.tts is None:
        return BROWSER
    # Gemini's voice (and the fake that stands in for it) covers only some languages;
    # Bhashini's covers every scheduled one.
    if chosen.tts.name != "bhashini" and not language.gemini_tts_supported:
        return BROWSER
    enforce_ai_policy(uid, live=chosen.live)
    try:
        audio = chosen.tts.synthesize(text[:MAX_SPEAK_CHARACTERS], language_code)
    except ProviderError as exc:
        logger.info(
            "ai_call prompt=speak provider=%s outcome=fallback_browser retryable=%s",
            chosen.tts.name,
            exc.retryable,
        )
        return BROWSER
    logger.info("ai_call prompt=speak provider=%s outcome=ok", chosen.tts.name)
    return SpeakResult(audio=audio, fallback=None)
