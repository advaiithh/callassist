"""Tests for ``scripts.conversation_samples`` (fake AI)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ai.errors import AllProvidersFailedError
from scripts import conversation_samples


def test_writes_every_sample_draft(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert conversation_samples.main([str(tmp_path)]) == 0

    files = sorted(path.name for path in tmp_path.glob("*.txt"))
    assert "mgnrega_rti_english_1.txt" in files
    assert "mgnrega_rti_english_2.txt" in files, "multi-subject RTI becomes two drafts"
    assert "pension_hindi_1.txt" in files
    text = (tmp_path / "first_appeal_english_1.txt").read_text(encoding="utf-8")
    assert "Section 19(1)" in text
    assert "Sample Applicant" in text
    assert capsys.readouterr().out.count("wrote ") == len(files)


def test_default_output_follows_ai_mode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(conversation_samples, "DOCS", tmp_path)

    conversation_samples.main([])

    assert (tmp_path / "fake").is_dir()


def test_excluded_samples_record_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        conversation_samples, "SAMPLES", (("court", "en", "My case is pending in court."),)
    )

    conversation_samples.main([str(tmp_path)])

    assert "legal" in (tmp_path / "court.txt").read_text(encoding="utf-8").lower()


def test_ai_failures_stop_with_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def down(*_args: Any, **_kwargs: Any) -> Any:
        msg = "down"
        raise AllProvidersFailedError(msg)

    monkeypatch.setattr("conversation.engine.extract", down)

    assert conversation_samples.main([str(tmp_path)]) == 1
    assert "AllProvidersFailedError" in capsys.readouterr().err
