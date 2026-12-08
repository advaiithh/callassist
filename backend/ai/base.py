"""Provider interfaces and the ``AI_MODE`` registry.

Code elsewhere asks ``get_providers()`` for an ordered chain of text
providers (and, from later phases, speech, TTS and vision). ``AI_MODE=fake``
returns deterministic fakes that need no keys and no network; ``live``
returns Gemini first and Groq as the fallback, for whichever has a key and a
model configured.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings

from ai.errors import AIConfigurationError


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


class LLMProvider(Protocol):
    """A text model. Raises ``ProviderError`` on failure."""

    name: str

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a completion for ``request``."""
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


@dataclass(frozen=True)
class _Config:
    mode: str
    gemini_key: str
    gemini_model: str
    gemini_embed_model: str
    groq_key: str
    groq_model: str


def _current_config() -> _Config:
    return _Config(
        mode=settings.AI_MODE,
        gemini_key=settings.GEMINI_API_KEY,
        gemini_model=settings.GEMINI_MODEL,
        gemini_embed_model=settings.GEMINI_EMBED_MODEL,
        groq_key=settings.GROQ_API_KEY,
        groq_model=settings.GROQ_LLM_MODEL,
    )


def get_providers() -> Providers:
    """Providers for the configured ``AI_MODE`` (built once per configuration)."""
    return _build(_current_config())


@functools.cache
def _build(config: _Config) -> Providers:
    if config.mode == "fake":
        from ai.fakes import FakeEmbedder, FakeLLM  # noqa: PLC0415 - avoid import cycle

        return Providers(llm=(FakeLLM(),), embedder=FakeEmbedder(), live=False)
    return build_live_providers(
        gemini_key=config.gemini_key,
        gemini_model=config.gemini_model,
        gemini_embed_model=config.gemini_embed_model,
        groq_key=config.groq_key,
        groq_model=config.groq_model,
    )


def build_live_providers(
    *,
    gemini_key: str,
    gemini_model: str,
    gemini_embed_model: str,
    groq_key: str,
    groq_model: str,
) -> Providers:
    """Gemini first, then Groq, for each provider that has both a key and a model."""
    chain: list[LLMProvider] = []
    embedder: Embedder | None = None
    if gemini_key:
        from ai.gemini import GeminiEmbedder, GeminiLLM, make_client  # noqa: PLC0415

        client = make_client(gemini_key)
        if gemini_model:
            chain.append(GeminiLLM(client, gemini_model))
        if gemini_embed_model:
            embedder = GeminiEmbedder(client, gemini_embed_model)
    if groq_key and groq_model:
        from ai.groq import GroqLLM  # noqa: PLC0415

        chain.append(GroqLLM(groq_key, groq_model))
    if not chain:
        msg = (
            "AI_MODE=live needs GEMINI_API_KEY + GEMINI_MODEL, or GROQ_API_KEY + GROQ_LLM_MODEL. "
            "Copy the model IDs from Google AI Studio / the Groq console."
        )
        raise AIConfigurationError(msg)
    return Providers(llm=tuple(chain), embedder=embedder, live=True)


def reset_providers() -> None:
    """Forget built providers (tests, or after changing settings)."""
    _build.cache_clear()
