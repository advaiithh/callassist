"""Provider interfaces and the ``AI_MODE`` registry.

Code elsewhere asks ``get_providers()`` for ordered chains of providers.
``AI_MODE=fake`` returns deterministic fakes that need no keys and no
network; ``live`` returns Gemini first and Groq as the fallback, for whichever
has a key and a model configured.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from django.conf import settings

from ai.errors import AIConfigurationError

if TYPE_CHECKING:
    from ai.schemas import DocumentText


@dataclass(frozen=True)
class LLMRequest:
    """One text-generation request."""

    prompt: str
    system: str
    temperature: float = 0.1
    json_mode: bool = True
    timeout_s: float = 30.0


@dataclass(frozen=True)
class LLMResponse:
    """What a provider returned, plus metadata for logs (never content)."""

    text: str
    provider: str
    model: str
    latency_ms: int
    total_tokens: int | None = None


@dataclass(frozen=True)
class SpeechResult:
    """What a speech provider heard. ``english`` is ``None`` if it cannot translate."""

    transcript: str
    english: str | None
    language: str
    provider: str


class LLMProvider(Protocol):
    """A text model. Raises ``ProviderError`` on failure."""

    name: str

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a completion for ``request``."""
        ...


class SpeechProvider(Protocol):
    """Speech to text. Raises ``ProviderError`` on failure."""

    name: str

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """Transcribe a 16 kHz mono WAV recording."""
        ...


class VisionProvider(Protocol):
    """Reads the text of a photographed letter. Raises ``ProviderError`` on failure."""

    name: str

    def read(self, image: bytes, mime_type: str) -> DocumentText:
        """Return the letter's text, verbatim."""
        ...


class TTSProvider(Protocol):
    """Text to speech. Raises ``ProviderError`` on failure."""

    name: str

    def synthesize(self, text: str, language_code: str) -> bytes:
        """Return a playable WAV file."""
        ...


class Translator(Protocol):
    """Machine translation between language codes. Raises ``ProviderError`` on failure."""

    name: str

    def translate(self, text: str, source_code: str, target_code: str) -> str:
        """Translate ``text``."""
        ...


class Embedder(Protocol):
    """Turns texts into vectors (authority search, duplicate detection)."""

    name: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text, in order."""
        ...


@dataclass(frozen=True)
class Providers:
    """The providers for the current ``AI_MODE``."""

    llm: tuple[LLMProvider, ...]
    embedder: Embedder | None
    #: True when calls leave this server (then the kill switch and usage limits apply).
    live: bool
    speech: tuple[SpeechProvider, ...] = ()
    tts: TTSProvider | None = None
    vision: tuple[VisionProvider, ...] = ()
    #: Tried before the LLM's own translation prompt (``TRANSLATION_PROVIDER``).
    translators: tuple[Translator, ...] = ()


@dataclass(frozen=True)
class LiveConfig:
    """Everything needed to build the live providers."""

    gemini_key: str = ""
    gemini_model: str = ""
    gemini_tts_model: str = ""
    gemini_embed_model: str = ""
    groq_key: str = ""
    groq_model: str = ""
    groq_asr_model: str = ""
    #: The first choice for each task; other configured providers follow as fallbacks.
    llm_provider: str = "groq"
    speech_provider: str = "groq"
    tts_provider: str = "gemini"
    translation_provider: str = "llm"
    bhashini_user_id: str = ""
    bhashini_api_key: str = ""
    bhashini_pipeline_id: str = ""
    local_url: str = ""
    local_key: str = ""
    local_timeout_s: float = 120.0


def live_config_from_settings() -> LiveConfig:
    """The live configuration in Django settings."""
    return LiveConfig(
        gemini_key=settings.GEMINI_API_KEY,
        gemini_model=settings.GEMINI_MODEL,
        gemini_tts_model=settings.GEMINI_TTS_MODEL,
        gemini_embed_model=settings.GEMINI_EMBED_MODEL,
        groq_key=settings.GROQ_API_KEY,
        groq_model=settings.GROQ_LLM_MODEL,
        groq_asr_model=settings.GROQ_ASR_MODEL,
        llm_provider=settings.LLM_PROVIDER,
        speech_provider=settings.SPEECH_PROVIDER,
        tts_provider=settings.TTS_PROVIDER,
        translation_provider=settings.TRANSLATION_PROVIDER,
        bhashini_user_id=settings.BHASHINI_USER_ID,
        bhashini_api_key=settings.BHASHINI_API_KEY,
        bhashini_pipeline_id=settings.BHASHINI_PIPELINE_ID,
        local_url=settings.LOCAL_MODELS_URL,
        local_key=settings.LOCAL_MODELS_KEY,
        local_timeout_s=float(settings.LOCAL_MODELS_TIMEOUT_SECONDS),
    )


def get_providers() -> Providers:
    """Providers for the configured ``AI_MODE`` (built once per configuration)."""
    return _build(settings.AI_MODE, live_config_from_settings())


@functools.cache
def _build(mode: str, config: LiveConfig) -> Providers:
    if mode == "fake":
        from ai.fakes import (  # noqa: PLC0415
            FakeEmbedder,
            FakeLLM,
            FakeSpeech,
            FakeTTS,
            FakeVision,
        )

        return Providers(
            llm=(FakeLLM(),),
            embedder=FakeEmbedder(),
            live=False,
            speech=(FakeSpeech(),),
            tts=FakeTTS(),
            vision=(FakeVision(),),
        )
    return build_live_providers(config)


#: After each task's first choice, fallbacks run in order of free daily quota.
_FALLBACK_ORDER = ("groq", "gemini", "bhashini", "local")


def _rank(name: str, first: str) -> tuple[bool, int]:
    order = _FALLBACK_ORDER.index(name) if name in _FALLBACK_ORDER else len(_FALLBACK_ORDER)
    return name != first, order


def build_live_providers(config: LiveConfig) -> Providers:
    """Every provider that has its key (and model), ordered by the first choice for each task.

    - **Text (LLM):** ``LLM_PROVIDER`` first (default Groq: the largest free daily quota),
      then the other.
    - **Speech to text:** ``SPEECH_PROVIDER`` first (default Groq Whisper), then the rest;
      ``local`` means only the self-hosted model (privacy mode).
    - **Translation:** ``TRANSLATION_PROVIDER`` (``local`` IndicTrans2 or ``bhashini``)
      before the LLM's own translation; ``llm`` uses the LLM alone.
    - **Server voice:** ``TTS_PROVIDER`` (``gemini`` or ``bhashini``). The app uses the
      phone's own voice first whenever the phone has one for the language.
    """
    chain: list[LLMProvider] = []
    speech: list[SpeechProvider] = []
    vision: list[VisionProvider] = []
    translators: list[Translator] = []
    embedder: Embedder | None = None
    voices: dict[str, TTSProvider] = {}
    if config.gemini_key:
        from ai.gemini import (  # noqa: PLC0415 - SDK import only in live mode
            GeminiEmbedder,
            GeminiLLM,
            GeminiSpeech,
            GeminiTTS,
            GeminiVision,
            make_client,
        )

        client = make_client(config.gemini_key)
        if config.gemini_model:
            chain.append(GeminiLLM(client, config.gemini_model))
            speech.append(GeminiSpeech(client, config.gemini_model))
            vision.append(GeminiVision(client, config.gemini_model))
        if config.gemini_tts_model:
            voices["gemini"] = GeminiTTS(client, config.gemini_tts_model)
        if config.gemini_embed_model:
            embedder = GeminiEmbedder(client, config.gemini_embed_model)
    if config.groq_key:
        from ai.groq import GroqLLM, GroqWhisper  # noqa: PLC0415

        if config.groq_model:
            chain.append(GroqLLM(config.groq_key, config.groq_model))
        if config.groq_asr_model:
            speech.append(GroqWhisper(config.groq_key, config.groq_asr_model))
    if config.bhashini_user_id and config.bhashini_api_key and config.bhashini_pipeline_id:
        from ai.bhashini import (  # noqa: PLC0415
            BhashiniClient,
            BhashiniSpeech,
            BhashiniTranslator,
            BhashiniTTS,
        )

        bhashini = BhashiniClient(
            config.bhashini_user_id, config.bhashini_api_key, config.bhashini_pipeline_id
        )
        speech.append(BhashiniSpeech(bhashini))
        voices["bhashini"] = BhashiniTTS(bhashini)
        if config.translation_provider == "bhashini":
            translators.append(BhashiniTranslator(bhashini))
    if config.translation_provider == "local" and config.local_url:
        from ai.local import LocalTranslator  # noqa: PLC0415

        translators.append(
            LocalTranslator(config.local_url, config.local_key, timeout_s=config.local_timeout_s)
        )
    chain.sort(key=lambda provider: _rank(provider.name, config.llm_provider))
    speech.sort(key=lambda provider: _rank(provider.name, config.speech_provider))
    if config.speech_provider == "local":
        from ai.local import LocalSpeech  # noqa: PLC0415

        # Privacy mode: recordings go only to the operator's own server, never to a cloud.
        speech = [LocalSpeech(config.local_url, config.local_key, timeout_s=config.local_timeout_s)]
    tts = voices.get(config.tts_provider) or next(iter(voices.values()), None)
    if not chain:
        msg = (
            "AI_MODE=live needs GEMINI_API_KEY + GEMINI_MODEL, or GROQ_API_KEY + GROQ_LLM_MODEL. "
            "Copy the model IDs from Google AI Studio / the Groq console."
        )
        raise AIConfigurationError(msg)
    return Providers(
        llm=tuple(chain),
        embedder=embedder,
        live=True,
        speech=tuple(speech),
        tts=tts,
        vision=tuple(vision),
        translators=tuple(translators),
    )


def reset_providers() -> None:
    """Forget built providers (tests, or after changing settings)."""
    _build.cache_clear()
