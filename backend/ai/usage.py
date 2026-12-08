"""Per-user daily AI quota and the global kill switch.

Free-tier quotas are shared by every user, so each user gets at most
``DAILY_AI_CALLS_PER_USER`` AI operations per Indian calendar day, and
``AI_KILL_SWITCH=1`` stops every live call at once. Fake mode is never limited.

Counts live in ``users/{uid}/usage/{YYYY-MM-DD}`` (Firestore) or in memory, and
are erased with the rest of the account.
"""

from __future__ import annotations

import functools
import threading
from collections import defaultdict
from datetime import date
from typing import TYPE_CHECKING, Protocol

from django.conf import settings
from django.utils import timezone

from ai.errors import AIDisabledError, UsageLimitError

if TYPE_CHECKING:
    from google.cloud import firestore


class UsageStore(Protocol):
    """Atomic per-user, per-day counters."""

    def increment(self, uid: str, day: date) -> int:
        """Add one to the user's count for ``day`` and return the new count."""
        ...

    def delete_user(self, uid: str) -> None:
        """Forget every count for the user."""
        ...


class InMemoryUsageStore:
    """Counters in process memory (tests and demo)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: defaultdict[tuple[str, date], int] = defaultdict(int)

    def increment(self, uid: str, day: date) -> int:
        with self._lock:
            self._counts[(uid, day)] += 1
            return self._counts[(uid, day)]

    def delete_user(self, uid: str) -> None:
        with self._lock:
            for key in [key for key in self._counts if key[0] == uid]:
                del self._counts[key]


class FirestoreUsageStore:
    """Counters in ``users/{uid}/usage/{day}``, incremented in a transaction."""

    def __init__(self, client: firestore.Client) -> None:
        self._db = client

    def increment(self, uid: str, day: date) -> int:
        from google.cloud import firestore  # noqa: PLC0415 - heavy import

        reference = (
            self._db.collection("users").document(uid).collection("usage").document(day.isoformat())
        )

        @firestore.transactional
        def bump(transaction: firestore.Transaction) -> int:
            snapshot = reference.get(transaction=transaction)
            count = int((snapshot.to_dict() or {}).get("count", 0)) + 1 if snapshot.exists else 1
            transaction.set(reference, {"count": count, "day": day.isoformat()})
            return count

        result: int = bump(self._db.transaction())
        return result

    def delete_user(self, uid: str) -> None:
        for snapshot in self._db.collection("users").document(uid).collection("usage").stream():
            snapshot.reference.delete()


@functools.cache
def _memory_store() -> InMemoryUsageStore:
    return InMemoryUsageStore()


def get_usage_store() -> UsageStore:
    """The store for the configured ``DATA_BACKEND``."""
    if settings.DATA_BACKEND == "memory":
        return _memory_store()
    from core.firebase import get_firestore_client  # noqa: PLC0415 - heavy import

    return FirestoreUsageStore(get_firestore_client())


def reset_memory_usage() -> None:
    """Drop in-memory counts (used between tests)."""
    _memory_store.cache_clear()


def enforce_ai_policy(uid: str | None, *, live: bool) -> None:
    """Raise if a live AI call must not happen now; otherwise count it for ``uid``."""
    if not live:
        return
    if settings.AI_KILL_SWITCH:
        msg = "AI is switched off right now. Please try again later."
        raise AIDisabledError(msg)
    if uid is None:
        return
    count = get_usage_store().increment(uid, timezone.localdate())
    if count > settings.DAILY_AI_CALLS_PER_USER:
        msg = "You have used today's AI help. It resets at midnight (India time)."
        raise UsageLimitError(msg)
