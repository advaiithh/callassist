"""The three models behind the service, as small interfaces.

``fake_engines()`` answers instantly and deterministically (tests, CI, and a
demo without the 2-3 GB of weights). ``load_engines()`` loads the AI4Bharat
models on CPU; the heavy libraries are imported only there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

EntityLabel = Literal["PER", "LOC", "ORG"]


@dataclass(frozen=True)
class Entity:
    """A named entity found in a text (character offsets)."""

    start: int
    end: int
    label: EntityLabel
    text: str


class AsrEngine(Protocol):
    """Speech to text in the speaker's own script."""

    name: str

    def transcribe(self, samples: list[float], language: str) -> str:
        """Transcribe 16 kHz mono samples spoken in ``language``."""
        ...


class TranslationEngine(Protocol):
    """English ↔ Indian-language translation."""

    name: str

    def translate(self, text: str, source: str, target: str) -> str:
        """Translate ``text`` from ``source`` into ``target`` (our language codes)."""
        ...


class NerEngine(Protocol):
    """Finds names of people, places and organisations."""

    name: str

    def entities(self, text: str) -> list[Entity]:
        """Every entity in ``text``."""
        ...


@dataclass(frozen=True)
class Engines:
    """The engines the API serves. ``None`` means that model is not installed."""

    asr: AsrEngine | None
    translation: TranslationEngine | None
    ner: NerEngine | None


class FakeAsr:
    """Says how long the recording was, so tests can tell recordings apart."""

    name = "fake-asr"

    def transcribe(self, samples: list[float], language: str) -> str:
        seconds = len(samples) / 16_000
        return f"[{language}] {seconds:.1f} seconds of speech"


class FakeTranslation:
    """Tags the text with the target language, keeping placeholders intact."""

    name = "fake-translation"

    def translate(self, text: str, source: str, target: str) -> str:
        return f"({source}→{target}) {text}"


class FakeNer:
    """Treats any two adjacent capitalised words as a person's name."""

    name = "fake-ner"

    def entities(self, text: str) -> list[Entity]:
        import re  # noqa: PLC0415 - keeps the fake self-contained

        return [
            Entity(match.start(), match.end(), "PER", match.group())
            for match in re.finditer(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", text)
        ]


def fake_engines() -> Engines:
    """Instant, deterministic engines."""
    return Engines(asr=FakeAsr(), translation=FakeTranslation(), ner=FakeNer())


def load_engines(models_dir: str) -> Engines:  # pragma: no cover - needs the real weights
    """Load the AI4Bharat models from ``models_dir`` on CPU (see app/models.py)."""
    from app.models import load_all  # noqa: PLC0415 - imports torch and transformers

    return load_all(models_dir)
