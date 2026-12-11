"""Settings for the automated test suite and for mypy's Django plugin.

Hermetic values are written into the environment *before* the main settings
module reads it, so a developer's local ``.env`` (for example ``AI_MODE=live``)
can never leak into tests or require API keys. ``DJANGO_DEBUG=1`` here only
unlocks the demo-only modes at import time; pytest-django still runs every
test with ``DEBUG=False``.
"""

from __future__ import annotations

import os

os.environ["AI_MODE"] = "fake"
os.environ["AUTH_MODE"] = "fake"
os.environ["DATA_BACKEND"] = "memory"
os.environ["DJANGO_DEBUG"] = "1"
os.environ["USE_FIRESTORE_EMULATOR"] = "0"
# Keep a local .env's emulator address out: only `make test-backend` (which starts the
# emulator and sets this) should switch the emulator tests on.
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "")
# Tests never see real keys, so nothing can call a live provider by accident.
for _key in ("GEMINI_API_KEY", "GROQ_API_KEY"):
    os.environ[_key] = ""
os.environ["AI_KILL_SWITCH"] = "0"
os.environ["DAILY_AI_CALLS_PER_USER"] = "40"
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-a-secret")
os.environ["CRON_SECRET"] = "test-cron-secret"  # noqa: S105 - test-only value
os.environ["APP_URL"] = "https://callassist.example"
os.environ["SPEECH_PROVIDER"] = "gemini"
os.environ["LLM_PROVIDER"] = "groq"
os.environ["TTS_PROVIDER"] = "gemini"
os.environ["TRANSLATION_PROVIDER"] = "llm"
for _key in ("BHASHINI_USER_ID", "BHASHINI_API_KEY", "BHASHINI_PIPELINE_ID"):
    os.environ[_key] = ""
os.environ["NER_PROVIDER"] = "none"
# Generous limits so unrelated tests never trip them; tests/core/test_hardening.py sets small ones.
for _scope in ("IP", "USER", "AI"):
    os.environ[f"THROTTLE_{_scope}_RATE"] = "100000/min"

from core.settings import *  # noqa: E402
