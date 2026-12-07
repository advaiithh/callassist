"""Settings for the automated test suite and for mypy's Django plugin.

Hermetic values are written into the environment *before* the main settings
module reads it, so a developer's local ``.env`` (for example ``AI_MODE=live``)
can never leak into tests or require API keys.
"""

from __future__ import annotations

import os

os.environ["AI_MODE"] = "fake"
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-a-secret")

from core.settings import *
