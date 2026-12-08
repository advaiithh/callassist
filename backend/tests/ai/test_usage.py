"""Tests for the daily AI quota and the kill switch."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import pytest
from freezegun import freeze_time
from pytest_django.fixtures import Settings

from ai.errors import AIDisabledError, UsageLimitError
from ai.llm import complete_json
from ai.schemas import Translation
from ai.usage import FirestoreUsageStore, InMemoryUsageStore, enforce_ai_policy, get_usage_store
from tests.ai.conftest import ScriptedProvider, providers

if TYPE_CHECKING:
    from google.cloud import firestore

GOOD = '{"text": "ok"}'


def call(uid: str, *, live: bool = True) -> Translation:
    gemini = ScriptedProvider("gemini", [GOOD])
    return complete_json(
        "translate",
        {"text": "hi", "target_language": "Hindi"},
        Translation,
        uid=uid,
        providers=providers(gemini, live=live),
    )


@freeze_time("2026-12-08 10:00:00+05:30")
def test_the_41st_call_of_the_day_is_refused(settings: Settings) -> None:
    settings.DAILY_AI_CALLS_PER_USER = 40
    for _ in range(40):
        call("alice")

    with pytest.raises(UsageLimitError, match="midnight"):
        call("alice")
    call("bob")  # other users are unaffected


def test_the_quota_resets_the_next_indian_day(settings: Settings) -> None:
    settings.DAILY_AI_CALLS_PER_USER = 2
    with freeze_time("2026-12-08 23:00:00+05:30"):
        call("alice")
        call("alice")
        with pytest.raises(UsageLimitError):
            call("alice")
    with freeze_time("2026-12-09 00:05:00+05:30"):
        call("alice")


def test_fake_mode_is_never_counted(settings: Settings) -> None:
    settings.DAILY_AI_CALLS_PER_USER = 1
    for _ in range(5):
        call("alice", live=False)


def test_kill_switch_stops_live_calls_only(settings: Settings) -> None:
    settings.AI_KILL_SWITCH = True

    with pytest.raises(AIDisabledError):
        call("alice")
    call("alice", live=False)


def test_anonymous_live_calls_are_not_counted() -> None:
    enforce_ai_policy(None, live=True)


def test_memory_store_counts_and_forgets() -> None:
    store = InMemoryUsageStore()
    day = date(2026, 12, 8)

    assert [store.increment("u", day) for _ in range(3)] == [1, 2, 3]
    assert store.increment("u", date(2026, 12, 9)) == 1
    store.delete_user("u")
    assert store.increment("u", day) == 1


def test_store_follows_the_data_backend(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.DATA_BACKEND = "memory"
    assert isinstance(get_usage_store(), InMemoryUsageStore)

    settings.DATA_BACKEND = "firestore"
    monkeypatch.setattr("core.firebase.get_firestore_client", object)
    assert isinstance(get_usage_store(), FirestoreUsageStore)


@pytest.mark.emulator
def test_firestore_store_counts_atomically(firestore_client: firestore.Client) -> None:
    store = FirestoreUsageStore(firestore_client)
    day = date(2026, 12, 8)

    assert [store.increment("u", day) for _ in range(3)] == [1, 2, 3]
    assert store.increment("v", day) == 1
    store.delete_user("u")
    assert store.increment("u", day) == 1
