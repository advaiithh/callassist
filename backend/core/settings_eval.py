"""Settings for the evaluation harness (``python -m evaluation``).

The harness keeps nothing: data stays in memory and never reaches Firestore,
and the per-citizen daily AI quota does not apply. ``AI_MODE`` comes from the
``--mode`` option; keys and model IDs come from the local ``.env`` as usual,
so a live run measures the configured models. ``DJANGO_DEBUG=1`` only unlocks
the in-memory store, as in the test settings.
"""

from __future__ import annotations

import os

os.environ["DATA_BACKEND"] = "memory"
os.environ["AUTH_MODE"] = "fake"
os.environ["DJANGO_DEBUG"] = "1"
os.environ["USE_FIRESTORE_EMULATOR"] = "0"
os.environ["DAILY_AI_CALLS_PER_USER"] = "1000000"
os.environ.setdefault("DJANGO_SECRET_KEY", "evaluation-only-not-a-secret")

from core.settings import *
