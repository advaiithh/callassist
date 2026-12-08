"""Find out which of the 22 languages Gemini really speaks and hears (live; needs keys).

Usage (from ``backend/``)::

    python -m scripts.probe_languages [--write]

For each language:

1. Translate a fixed English sentence into it (live LLM).
2. Read it aloud with Gemini TTS.
3. Transcribe that audio back with the speech chain.
4. Compare the transcript with the sentence.

TTS works if step 2 returns audio; voice input is trusted if the similarity is
at least 0.6. ``--write`` saves the results into ``legal/data/languages.json``.
The language picker offers voice only where the probe passed.
"""

from __future__ import annotations

import difflib
import json
import os
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

SENTENCE = "My pension has not been paid for three months. Please help me."
PASS_SIMILARITY = 0.6


@dataclass(frozen=True)
class ProbeResult:
    """One language's outcome."""

    code: str
    tts_ok: bool
    similarity: float

    @property
    def asr_ok(self) -> bool:
        """Voice input is trusted for this language."""
        return self.tts_ok and self.similarity >= PASS_SIMILARITY


def similarity(expected: str, heard: str) -> float:
    """Character-level similarity after normalising case, punctuation and spacing."""

    def clean(text: str) -> str:
        kept = (
            char
            for char in unicodedata.normalize("NFC", text.lower())
            if not unicodedata.category(char).startswith("P")
        )
        return " ".join("".join(kept).split())

    return difflib.SequenceMatcher(None, clean(expected), clean(heard)).ratio()


def probe(providers: Any) -> list[ProbeResult]:
    """Run the probe for every language."""
    from ai.errors import AIError  # noqa: PLC0415
    from ai.speech import transcribe  # noqa: PLC0415
    from ai.tasks import translate  # noqa: PLC0415
    from legal.data import load_languages  # noqa: PLC0415

    results = []
    for language in load_languages():
        try:
            text = (
                SENTENCE
                if language.code == "en"
                else translate(SENTENCE, language.name, providers=providers)
            )
            audio = providers.tts.synthesize(text, language.code) if providers.tts else b""
            if not audio:
                results.append(ProbeResult(language.code, tts_ok=False, similarity=0.0))
                continue
            # The 16 kHz rule applies to browser uploads; providers accept TTS's 24 kHz WAV.
            heard = transcribe(audio, language.code, providers=providers)
            results.append(
                ProbeResult(
                    language.code, tts_ok=True, similarity=similarity(text, heard.transcript)
                )
            )
        except AIError:
            results.append(ProbeResult(language.code, tts_ok=False, similarity=0.0))
    return results


def write_results(results: list[ProbeResult], path: Path | None = None) -> Path:
    """Save the probe flags into languages.json, keeping one language per line."""
    target = path or Path(str(resources.files("legal").joinpath("data", "languages.json")))
    data = json.loads(target.read_text(encoding="utf-8"))
    by_code = {result.code: result for result in results}
    for language in data["languages"]:
        result = by_code.get(language["code"])
        if result is not None:
            language["gemini_tts_supported"] = result.tts_ok
            language["gemini_asr_tested"] = result.asr_ok
    rows = ",\n".join(
        "    " + json.dumps(language, ensure_ascii=False) for language in data["languages"]
    )
    note = json.dumps(data["note"], ensure_ascii=False)
    target.write_text(
        f'{{\n  "note": {note},\n  "languages": [\n{rows}\n  ]\n}}\n', encoding="utf-8"
    )
    return target


def main(argv: Sequence[str] | None = None) -> int:
    """Probe every language; print a table; optionally save the flags."""
    args = list(sys.argv[1:] if argv is None else argv)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
    import django  # noqa: PLC0415

    django.setup()
    from ai.base import build_live_providers, live_config_from_settings  # noqa: PLC0415
    from ai.errors import AIError  # noqa: PLC0415

    try:
        providers = build_live_providers(live_config_from_settings())
    except AIError as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    results = probe(providers)
    print(f"{'code':<5} {'tts':<4} {'asr':<4} similarity")
    for result in results:
        tts = "yes" if result.tts_ok else "no"
        asr = "yes" if result.asr_ok else "no"
        print(f"{result.code:<5} {tts:<4} {asr:<4} {result.similarity:.2f}")
    if "--write" in args:
        print(f"wrote {write_results(results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
