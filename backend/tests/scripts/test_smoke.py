"""Tests for ``scripts.smoke``, the post-deploy health check."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from scripts import smoke


def test_passes_against_the_real_api(api_server: str) -> None:
    body = smoke.check_health(api_server, timeout=10)

    assert body["status"] == "ok"
    assert body["ai_mode"] == "fake"


def test_main_reports_success(api_server: str, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = smoke.main([api_server])

    assert exit_code == 0
    assert capsys.readouterr().out.startswith("OK")


def test_rejects_non_http_urls() -> None:
    with pytest.raises(smoke.SmokeError, match="http"):
        smoke.check_health("file:///etc/passwd")


def test_unreachable_server_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)

    exit_code = smoke.main(["http://127.0.0.1:9"])

    assert exit_code == 1
    assert "connection refused" in capsys.readouterr().err


def test_unexpected_body_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    @contextmanager
    def fake_urlopen(*_args: Any, **_kwargs: Any) -> Iterator[io.BytesIO]:
        yield io.BytesIO(json.dumps({"status": "down"}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(smoke.SmokeError, match="Unexpected"):
        smoke.check_health("http://127.0.0.1:8000")


def test_default_url_is_local_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def record(base_url: str, **_kwargs: Any) -> dict[str, Any]:
        seen.append(base_url)
        return {"status": "ok"}

    monkeypatch.setattr(smoke, "check_health", record)

    assert smoke.main([]) == 0
    assert seen == [smoke.DEFAULT_BASE_URL]
