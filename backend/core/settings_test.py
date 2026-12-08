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
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-a-secret")

from core.settings import *
