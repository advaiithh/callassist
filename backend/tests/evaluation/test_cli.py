"""``python -m evaluation``: options, the end-to-end fake run and its failure exits."""

from __future__ import annotations

import importlib
import logging
import os
import sys
from datetime import date
from pathlib import Path

import pytest
from pytest_django.fixtures import Settings

from ai.base import get_providers
from ai.errors import AIConfigurationError
from evaluation import cli
from evaluation.cli import (
    EXIT_DATASET,
    EXIT_FAILED,
    EXIT_OK,
    describe_models,
    limit_per_language,
    parse_args,
    run,
)
from evaluation.datasets import load_text_items
from evaluation.runner import Services
from tests.evaluation.test_runner import failing_providers


def test_defaults() -> None:
    args = parse_args([])

    assert args.mode == "fake"
    assert args.languages == "en,hi,bn,mr,ta"
    assert (args.limit, args.pipeline_items, args.pause) == (0, 2, 0.0)
    assert args.no_translations is False


@pytest.mark.parametrize("option", ["--limit", "--pipeline-items", "--pause"])
def test_negative_values_are_refused(option: str) -> None:
    with pytest.raises(SystemExit):
        parse_args([option, "-1"])


def test_limit_per_language() -> None:
    items = load_text_items(languages=["en", "hi"])

    chosen = limit_per_language(items, 2)

    assert [entry.id for entry in chosen] == ["e01-en", "e02-en", "e01-hi", "e02-hi"]
    assert limit_per_language(items, 0) == items


def test_describe_models(settings: Settings) -> None:
    settings.GEMINI_MODEL = "gemini-test"
    providers = get_providers()

    assert describe_models(providers, live=False) == {"providers": "scripted fakes"}
    live = describe_models(providers, live=True)
    assert live["Gemini model"] == "gemini-test"
    assert live["text providers"] == "fake"


def test_a_fake_run_writes_the_dated_report(tmp_path: Path) -> None:
    args = parse_args(["--limit", "1", "--pipeline-items", "1", "--out", str(tmp_path)])

    assert run(args, today=date(2026, 12, 10)) == EXIT_OK

    report = (tmp_path / "2026-12-10-fake.md").read_text("utf-8")
    assert "60 scenarios (0 hand-reviewed) and 240 translations" in report
    assert "25 closure replies" in report
    assert (tmp_path / "2026-12-10-fake.json").is_file()


def test_a_broken_dataset_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = parse_args(["--datasets", str(tmp_path / "nowhere"), "--out", str(tmp_path)])

    assert run(args) == EXIT_DATASET
    assert "Dataset problem: missing dataset file" in capsys.readouterr().err


def test_every_text_call_failing_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = parse_args(["--languages", "en", "--limit", "2", "--pipeline-items", "0",
                       "--out", str(tmp_path)])  # fmt: skip

    code = run(args, services=Services(providers=failing_providers("extract.v1")))

    assert code == EXIT_FAILED
    assert "Every call failed" in capsys.readouterr().err


def test_providers_that_cannot_start_exit_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_keys() -> None:
        msg = "No Gemini key."
        raise AIConfigurationError(msg)

    monkeypatch.setattr("ai.base.get_providers", no_keys)

    assert run(parse_args(["--out", str(tmp_path)])) == EXIT_FAILED
    assert "Cannot start the AI providers: No Gemini key." in capsys.readouterr().err


def test_configure_selects_the_evaluation_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "core.settings_test")
    monkeypatch.setenv("AI_MODE", "fake")
    monkeypatch.setattr("django.setup", lambda: calls.append("setup"))
    logger = logging.getLogger("callassist.ai")
    monkeypatch.setattr(logger, "level", logger.level)

    cli.configure("live")

    assert os.environ["DJANGO_SETTINGS_MODULE"] == "core.settings_eval"
    assert os.environ["AI_MODE"] == "live"
    assert calls == ["setup"]
    assert logger.level == logging.WARNING


def test_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cli, "configure", lambda _mode: None)
    argv = ["--languages", "en", "--limit", "1", "--no-translations", "--out", str(tmp_path)]

    assert cli.main(argv) == EXIT_OK


def test_entry_point_module_imports() -> None:
    module = importlib.import_module("evaluation.__main__")
    assert module.main is cli.main


def test_evaluation_settings_keep_everything_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.delitem(sys.modules, "core.settings_eval", raising=False)

    importlib.import_module("core.settings_eval")

    assert os.environ["DATA_BACKEND"] == "memory"
    assert os.environ["USE_FIRESTORE_EMULATOR"] == "0"
    assert int(os.environ["DAILY_AI_CALLS_PER_USER"]) >= 1_000_000
