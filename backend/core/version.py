"""Build-version detection for the health endpoint.

Order of precedence:

1. ``APP_VERSION``, set explicitly (for example a release tag).
2. ``RENDER_GIT_COMMIT``, set automatically by Render on every deploy.
3. ``GITHUB_SHA``, set automatically inside GitHub Actions.
4. ``git rev-parse`` in a local checkout.
5. ``"unknown"``.
"""

from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
from pathlib import Path

VERSION_ENV_VARS = ("APP_VERSION", "RENDER_GIT_COMMIT", "GITHUB_SHA")
UNKNOWN_VERSION = "unknown"
SHORT_SHA_LENGTH = 7

_FULL_SHA = re.compile(r"[0-9a-f]{40}")
_REPO_DIR = Path(__file__).resolve().parent.parent
_GIT_TIMEOUT_SECONDS = 2


@functools.cache
def get_version() -> str:
    """Return the running build's version, computed once per process."""
    for name in VERSION_ENV_VARS:
        value = os.environ.get(name, "").strip()
        if value:
            return _shorten(value)
    return _git_short_sha() or UNKNOWN_VERSION


def _shorten(value: str) -> str:
    """Shorten a full 40-character commit SHA; leave anything else untouched."""
    if _FULL_SHA.fullmatch(value):
        return value[:SHORT_SHA_LENGTH]
    return value


def _git_short_sha() -> str | None:
    """Ask git for the short SHA of HEAD; ``None`` if git is missing or fails."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no user input
            [git, "rev-parse", f"--short={SHORT_SHA_LENGTH}", "HEAD"],
            cwd=_REPO_DIR,
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None
