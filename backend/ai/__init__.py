"""AI providers behind interfaces (Phase 3 onwards).

Gemini first, Groq as fallback, deterministic fakes for tests. ``AI_MODE``
selects ``fake`` or ``live``. This package only ever sees redacted text; it must
never read personal details.
"""
