"""Tests for ``get_repository`` backend selection."""

from __future__ import annotations

import pytest
from pytest_django.fixtures import Settings

from cases.repository import FirestoreCaseRepository, InMemoryCaseRepository, get_repository


def test_memory_backend_is_a_shared_singleton(settings: Settings) -> None:
    settings.DATA_BACKEND = "memory"

    first = get_repository()

    assert isinstance(first, InMemoryCaseRepository)
    assert get_repository() is first


def test_firestore_backend_wraps_the_configured_client(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.DATA_BACKEND = "firestore"
    sentinel = object()
    monkeypatch.setattr("core.firebase.get_firestore_client", lambda: sentinel)

    repository = get_repository()

    assert isinstance(repository, FirestoreCaseRepository)
    assert repository._db is sentinel
