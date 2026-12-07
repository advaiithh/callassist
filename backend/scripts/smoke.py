"""Smoke-test a running CallAssist API.

Usage (from ``backend/``)::

    python -m scripts.smoke [BASE_URL]

Checks that ``GET {BASE_URL}/api/health/`` answers ``{"status": "ok", ...}``.
``BASE_URL`` defaults to the local dev server. The timeout is long because a
sleeping Render instance takes about a minute to wake up. Later phases add a
live AI extraction (Phase 3) and point this at production (Phase 12).
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 90.0


class SmokeError(Exception):
    """The API did not answer the way a healthy deployment should."""


def check_health(base_url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Call the health endpoint and return its JSON body, or raise ``SmokeError``."""
    url = base_url.rstrip("/") + "/api/health/"
    if not url.startswith(("http://", "https://")):
        msg = f"Base URL must start with http:// or https:// (got {base_url!r})."
        raise SmokeError(msg)

    request = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        msg = f"Health check failed for {url}: {exc}"
        raise SmokeError(msg) from exc

    if not isinstance(body, dict) or body.get("status") != "ok":
        msg = f"Unexpected health response from {url}: {body!r}"
        raise SmokeError(msg)
    return body


def main(argv: Sequence[str] | None = None) -> int:
    """Run the smoke test and return a process exit code (0 = healthy)."""
    args = list(sys.argv[1:] if argv is None else argv)
    base_url = args[0] if args else DEFAULT_BASE_URL
    try:
        body = check_health(base_url)
    except SmokeError as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK    {base_url}  ai_mode={body.get('ai_mode')}  version={body.get('version')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
