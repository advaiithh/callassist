"""Tests for ``GET /api/health/``, the liveness probe used by Render, CI and the frontend."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.test import Client
from pytest_django.fixtures import Settings

from core import version

HEALTH_URL = "/api/health/"


@pytest.fixture(autouse=True)
def _fixed_version(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Pin the reported build version so assertions do not depend on git."""
    monkeypatch.setenv("APP_VERSION", "abc1234")
    version.get_version.cache_clear()
    yield
    version.get_version.cache_clear()


def test_health_reports_ok_fake_mode_and_version(client: Client) -> None:
    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "ai_mode": "fake", "version": "abc1234"}


def test_health_reports_live_mode_when_configured(client: Client, settings: Settings) -> None:
    settings.AI_MODE = "live"

    assert client.get(HEALTH_URL).json()["ai_mode"] == "live"


def test_health_is_public_even_with_a_bad_token(client: Client) -> None:
    response = client.get(HEALTH_URL, HTTP_AUTHORIZATION="Bearer not-a-real-token")

    assert response.status_code == 200


def test_health_responds_with_json(client: Client) -> None:
    response = client.get(HEALTH_URL)

    assert response["Content-Type"] == "application/json"


def test_health_is_never_cached(client: Client) -> None:
    response = client.get(HEALTH_URL)

    assert response["Cache-Control"] == "no-store"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_health_only_allows_get(client: Client, method: str) -> None:
    response = getattr(client, method)(HEALTH_URL)

    assert response.status_code == 405
