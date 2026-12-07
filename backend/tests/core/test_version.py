"""Tests for build-version detection in ``core.version``."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from typing import Any

import pytest

from core import version

FULL_SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in version.VERSION_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    version.get_version.cache_clear()
    yield
    version.get_version.cache_clear()


def test_app_version_wins_over_platform_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_VERSION", "v1.0.0")
    monkeypatch.setenv("RENDER_GIT_COMMIT", FULL_SHA)

    assert version.get_version() == "v1.0.0"


@pytest.mark.parametrize("name", ["RENDER_GIT_COMMIT", "GITHUB_SHA"])
def test_full_commit_sha_is_shortened(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, FULL_SHA)

    assert version.get_version() == "0123456"


def test_falls_back_to_git(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="feedbee\n")

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert version.get_version() == "feedbee"


def test_unknown_when_git_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    assert version.get_version() == version.UNKNOWN_VERSION


def test_unknown_when_git_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.CalledProcessError(returncode=128, cmd="git")

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(subprocess, "run", failing_run)

    assert version.get_version() == version.UNKNOWN_VERSION


def test_unknown_when_git_prints_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def empty_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="")

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(subprocess, "run", empty_run)

    assert version.get_version() == version.UNKNOWN_VERSION


def test_result_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_VERSION", "first")
    assert version.get_version() == "first"

    monkeypatch.setenv("APP_VERSION", "second")

    assert version.get_version() == "first"
