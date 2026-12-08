"""Tests for ``scripts.probe_languages`` (offline)."""

from __future__ import annotations

import json
import shutil
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from ai.base import Providers
from ai.fakes import FakeEmbedder, FakeLLM, FakeSpeech, FakeTTS
from scripts import probe_languages
from scripts.probe_languages import ProbeResult, probe, similarity, write_results


def test_similarity_ignores_case_punctuation_and_spacing() -> None:
    assert similarity("Hello, World!", "hello   world") == 1.0
    assert similarity("abc", "xyz") == 0.0


def test_probe_result_needs_tts_and_similarity() -> None:
    assert ProbeResult("hi", tts_ok=True, similarity=0.8).asr_ok is True
    assert ProbeResult("hi", tts_ok=True, similarity=0.5).asr_ok is False
    assert ProbeResult("hi", tts_ok=False, similarity=0.9).asr_ok is False


def test_probe_runs_every_language_with_fakes() -> None:
    providers = Providers(
        llm=(FakeLLM(),), embedder=FakeEmbedder(), live=False, speech=(FakeSpeech(),), tts=FakeTTS()
    )

    results = probe(providers)

    assert len(results) == 23
    english = next(result for result in results if result.code == "en")
    assert english.tts_ok is True
    assert english.similarity < 0.6, "the fake hears a fixed sentence, not the probe sentence"


def test_probe_without_tts_marks_everything_unsupported() -> None:
    providers = Providers(
        llm=(FakeLLM(),), embedder=None, live=False, speech=(FakeSpeech(),), tts=None
    )

    assert not any(result.tts_ok for result in probe(providers))


def test_probe_survives_ai_errors() -> None:
    providers = Providers(
        llm=(FakeLLM(lambda _r: "not json"),), embedder=None, live=False, speech=(), tts=FakeTTS()
    )

    results = probe(providers)

    assert all(not result.tts_ok for result in results if result.code != "en")


def test_write_results_updates_flags_and_keeps_the_layout(tmp_path: Path) -> None:
    source = Path(str(resources.files("legal").joinpath("data", "languages.json")))
    target = tmp_path / "languages.json"
    shutil.copy(source, target)

    write_results(
        [
            ProbeResult("hi", tts_ok=True, similarity=0.9),
            ProbeResult("ta", tts_ok=True, similarity=0.2),
        ],
        target,
    )

    data = json.loads(target.read_text(encoding="utf-8"))
    flags = {
        language["code"]: (language["gemini_tts_supported"], language["gemini_asr_tested"])
        for language in data["languages"]
    }
    assert flags["hi"] == (True, True)
    assert flags["ta"] == (True, False)
    assert flags["bn"] == (False, False)
    assert len(target.read_text(encoding="utf-8").splitlines()) == len(data["languages"]) + 5


def test_main_without_keys_fails_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    assert probe_languages.main([]) == 1
    assert "GEMINI_API_KEY" in capsys.readouterr().err


def test_main_prints_a_table_and_can_write(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    providers = Providers(
        llm=(FakeLLM(),), embedder=None, live=False, speech=(FakeSpeech(),), tts=FakeTTS()
    )
    written: list[Any] = []

    def record(results: list[ProbeResult]) -> Path:
        written.append(results)
        return Path("languages.json")

    monkeypatch.setattr("ai.base.build_live_providers", lambda _config: providers)
    monkeypatch.setattr(probe_languages, "write_results", record)

    assert probe_languages.main(["--write"]) == 0

    out = capsys.readouterr().out
    assert out.startswith("code")
    assert len(written[0]) == 23
