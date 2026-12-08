"""Tests for ``scripts.render_samples``."""

from __future__ import annotations

from pathlib import Path

import pytest

from legal.render import TEMPLATE_NAMES
from scripts import render_samples


def test_renders_every_template(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = render_samples.main([str(tmp_path)])

    assert exit_code == 0
    assert sorted(path.stem for path in tmp_path.glob("*.txt")) == sorted(TEMPLATE_NAMES)
    for path in tmp_path.glob("*.txt"):
        text = path.read_text(encoding="utf-8")
        assert "{{" not in text
        assert "(sample)" in text, "samples must use fictional details"
    assert capsys.readouterr().out.count("wrote ") == len(TEMPLATE_NAMES)


def test_default_output_is_docs_samples(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(render_samples, "DEFAULT_OUTPUT", tmp_path / "samples")

    render_samples.main([])

    assert (tmp_path / "samples" / "rti_6_1.txt").exists()
