"""Live AI smoke test: one real extraction in Hindi and one in Tamil.

Usage (from ``backend/``, with GEMINI_* and/or GROQ_* set in ``.env``)::

    python -m scripts.smoke_ai

It always uses the live providers, whatever ``AI_MODE`` says, and prints each
validated extraction with its latency. The sample texts contain no personal
details.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Sequence

SAMPLES = {
    "Hindi": "मेरी पारिवारिक पेंशन मार्च 2026 से बंद है और मुझे कोई सूचना नहीं मिली। "
    "मैं दवाइयों और खाने के लिए इसी पेंशन पर निर्भर हूँ।",
    "Tamil": "எங்கள் தெருவில் உள்ள சாலையை சரிசெய்ய எவ்வளவு பணம் ஒதுக்கப்பட்டது, "
    "எவ்வளவு செலவழிக்கப்பட்டது என்று தெரிய வேண்டும். இது மதுரை மாநகராட்சி பகுதி.",
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run both live extractions; return 0 only if both validate."""
    del argv
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
    import django  # noqa: PLC0415 - configure Django before importing app code

    django.setup()
    from django.conf import settings  # noqa: PLC0415

    from ai.base import build_live_providers  # noqa: PLC0415
    from ai.errors import AIError  # noqa: PLC0415
    from ai.redact import redact  # noqa: PLC0415
    from ai.tasks import extract  # noqa: PLC0415

    try:
        providers = build_live_providers(
            gemini_key=settings.GEMINI_API_KEY,
            gemini_model=settings.GEMINI_MODEL,
            gemini_embed_model=settings.GEMINI_EMBED_MODEL,
            groq_key=settings.GROQ_API_KEY,
            groq_model=settings.GROQ_LLM_MODEL,
        )
    except AIError as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1

    for language, text in SAMPLES.items():
        masked, _vault = redact(text)
        started = time.perf_counter()
        try:
            extraction = extract(masked, language, providers=providers)
        except AIError as exc:
            print(f"FAIL  {language}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        latency_ms = int((time.perf_counter() - started) * 1000)
        print(f"OK    {language}  {latency_ms} ms")
        print(json.dumps(extraction.model_dump(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
