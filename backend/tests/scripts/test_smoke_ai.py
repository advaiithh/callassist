"""Tests for ``scripts.smoke_ai`` (offline: providers are faked)."""

from __future__ import annotations

from typing import Any

import pytest

from ai.base import Providers
from ai.errors import AIConfigurationError
from ai.fakes import FakeEmbedder, FakeLLM
from scripts import smoke_ai


def test_missing_keys_fail_with_guidance(capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke_ai.main([]) == 1
    assert "GEMINI_API_KEY" in capsys.readouterr().err


def test_prints_both_extractions(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Providers(llm=(FakeLLM(),), embedder=FakeEmbedder(), live=False)
    monkeypatch.setattr("ai.base.build_live_providers", lambda **_kwargs: fake)

    assert smoke_ai.main([]) == 0

    out = capsys.readouterr().out
    assert "OK    Hindi" in out
    assert "OK    Tamil" in out
    assert '"request_type"' in out


def test_reports_ai_failures(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Providers(llm=(FakeLLM(lambda _request: "not json"),), embedder=None, live=False)
    monkeypatch.setattr("ai.base.build_live_providers", lambda **_kwargs: fake)

    assert smoke_ai.main([]) == 1
    assert "InvalidAIOutputError" in capsys.readouterr().err


def test_configuration_errors_are_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**_kwargs: Any) -> Providers:
        msg = "no keys"
        raise AIConfigurationError(msg)

    monkeypatch.setattr("ai.base.build_live_providers", refuse)

    assert smoke_ai.main([]) == 1
