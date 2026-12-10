"""Storage for everything a user owns: cases, personal details and consents.

Firestore layout (one sub-collection per kind of data, under the user)::

    users/{uid}/cases/{caseId}
    users/{uid}/personal/{docId}     # never read by AI code
    users/{uid}/consents/{id}

``InMemoryCaseRepository`` (tests, offline demo) and ``FirestoreCaseRepository``
(production, emulator) implement the same protocols and pass the same contract
tests in ``tests/cases/test_repository_contract.py``.
"""

from __future__ import annotations

import functools
import threading
from collections import defaultdict
from collections.abc import Iterator
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from django.conf import settings

from accounts.consent import ConsentIn, ConsentRecord, ConsentRepository
from accounts.personal import PersonalDetails, PersonalRecord, PersonalRepository
from cases.models import Case, CaseCreate, build_case, new_id
from conversation.models import Session, SessionRepository
from core.timeutil import utc_now as _now

if TYPE_CHECKING:
    from google.cloud import firestore

#: Every sub-collection under ``users/{uid}``; ``delete_user`` empties all of them.
USER_COLLECTIONS = ("cases", "personal", "consents", "usage", "sessions", "vaults")
_DELETE_BATCH_SIZE = 400


class CaseRepository(Protocol):
    """Storage for one user's cases."""

    def create_case(self, uid: str, data: CaseCreate) -> Case:
        """Create a draft case and return it."""
        ...

    def get_case(self, uid: str, case_id: str) -> Case | None:
        """Return the case, or ``None`` if it does not exist for this user."""
        ...

    def list_cases(self, uid: str) -> list[Case]:
        """Return the user's cases, newest first."""
        ...

    def save_case(self, case: Case) -> Case:
        """Replace a stored case with ``case``."""
        ...

    def delete_case(self, uid: str, case_id: str) -> bool:
        """Delete a case; ``False`` if it did not exist."""
        ...

    def all_cases(self) -> Iterator[Case]:
        """Every user's cases, for the daily reminder job only (never for a request)."""
        ...


class UserDataRepository(
    CaseRepository, PersonalRepository, ConsentRepository, SessionRepository, Protocol
):
    """Everything stored for a user, plus account deletion."""

    def delete_user(self, uid: str) -> None:
        """Delete every document the user owns (``DELETE /api/me/``)."""
        ...


class InMemoryCaseRepository:
    """Thread-safe in-process store. Data is lost on restart: tests and demos only."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cases: defaultdict[str, dict[str, Case]] = defaultdict(dict)
        self._personal: defaultdict[str, dict[str, PersonalRecord]] = defaultdict(dict)
        self._consents: defaultdict[str, list[ConsentRecord]] = defaultdict(list)
        self._sessions: defaultdict[str, dict[str, Session]] = defaultdict(dict)
        self._vaults: defaultdict[str, dict[str, dict[str, str]]] = defaultdict(dict)

    # cases -------------------------------------------------------------
    def create_case(self, uid: str, data: CaseCreate) -> Case:
        case = build_case(uid, data, _now())
        with self._lock:
            self._cases[uid][case.id] = case.model_copy(deep=True)
        return case

    def get_case(self, uid: str, case_id: str) -> Case | None:
        with self._lock:
            case = self._cases[uid].get(case_id)
        return case.model_copy(deep=True) if case else None

    def list_cases(self, uid: str) -> list[Case]:
        with self._lock:
            cases = [case.model_copy(deep=True) for case in self._cases[uid].values()]
        return sorted(cases, key=lambda case: case.created_at, reverse=True)

    def save_case(self, case: Case) -> Case:
        with self._lock:
            self._cases[case.uid][case.id] = case.model_copy(deep=True)
        return case

    def delete_case(self, uid: str, case_id: str) -> bool:
        with self._lock:
            return self._cases[uid].pop(case_id, None) is not None

    def all_cases(self) -> Iterator[Case]:
        with self._lock:
            cases = [
                case.model_copy(deep=True)
                for user in self._cases.values()
                for case in user.values()
            ]
        yield from cases

    # personal details ----------------------------------------------------
    def save_personal(
        self, uid: str, details: PersonalDetails, doc_id: str | None = None
    ) -> PersonalRecord:
        record = PersonalRecord(id=doc_id or new_id(), updated_at=_now(), **details.model_dump())
        with self._lock:
            self._personal[uid][record.id] = record.model_copy(deep=True)
        return record

    def get_personal(self, uid: str, doc_id: str) -> PersonalRecord | None:
        with self._lock:
            record = self._personal[uid].get(doc_id)
        return record.model_copy(deep=True) if record else None

    # consents ------------------------------------------------------------
    def add_consent(self, uid: str, consent: ConsentIn) -> ConsentRecord:
        record = ConsentRecord(id=new_id(), accepted_at=_now(), **consent.model_dump())
        with self._lock:
            self._consents[uid].append(record.model_copy(deep=True))
        return record

    def latest_consent(self, uid: str) -> ConsentRecord | None:
        with self._lock:
            records = list(self._consents[uid])
        if not records:
            return None
        return max(records, key=lambda record: record.accepted_at).model_copy(deep=True)

    # sessions ------------------------------------------------------------
    def save_session(self, session: Session) -> Session:
        with self._lock:
            self._sessions[session.uid][session.id] = session.model_copy(deep=True)
        return session

    def get_session(self, uid: str, session_id: str) -> Session | None:
        with self._lock:
            session = self._sessions[uid].get(session_id)
        return session.model_copy(deep=True) if session else None

    def save_vault(self, uid: str, session_id: str, vault: dict[str, str]) -> None:
        with self._lock:
            self._vaults[uid][session_id] = dict(vault)

    def get_vault(self, uid: str, session_id: str) -> dict[str, str]:
        with self._lock:
            return dict(self._vaults[uid].get(session_id, {}))

    def purge_sessions(self, updated_before: datetime) -> int:
        with self._lock:
            stale = [
                (uid, session_id)
                for uid, sessions in self._sessions.items()
                for session_id, session in sessions.items()
                if session.updated_at < updated_before
            ]
            for uid, session_id in stale:
                self._sessions[uid].pop(session_id, None)
                self._vaults[uid].pop(session_id, None)
        return len(stale)

    # account -------------------------------------------------------------
    def delete_user(self, uid: str) -> None:
        with self._lock:
            self._cases.pop(uid, None)
            self._personal.pop(uid, None)
            self._consents.pop(uid, None)
            self._sessions.pop(uid, None)
            self._vaults.pop(uid, None)


class FirestoreCaseRepository:
    """Cloud Firestore store. Values are stored in JSON form (ISO-8601 dates)."""

    def __init__(self, client: firestore.Client) -> None:
        self._db = client

    def _collection(self, uid: str, name: str) -> firestore.CollectionReference:
        collection: firestore.CollectionReference = (
            self._db.collection("users").document(uid).collection(name)
        )
        return collection

    # cases -------------------------------------------------------------
    def create_case(self, uid: str, data: CaseCreate) -> Case:
        case = build_case(uid, data, _now())
        self._collection(uid, "cases").document(case.id).set(case.to_store())
        return case

    def get_case(self, uid: str, case_id: str) -> Case | None:
        snapshot = self._collection(uid, "cases").document(case_id).get()
        if not snapshot.exists:
            return None
        return Case.from_store(snapshot.to_dict() or {})

    def list_cases(self, uid: str) -> list[Case]:
        from google.cloud import firestore  # noqa: PLC0415 - heavy import

        query = self._collection(uid, "cases").order_by(
            "created_at", direction=firestore.Query.DESCENDING
        )
        return [Case.from_store(snapshot.to_dict() or {}) for snapshot in query.stream()]

    def save_case(self, case: Case) -> Case:
        self._collection(case.uid, "cases").document(case.id).set(case.to_store())
        return case

    def delete_case(self, uid: str, case_id: str) -> bool:
        reference = self._collection(uid, "cases").document(case_id)
        if not reference.get().exists:
            return False
        reference.delete()
        return True

    def all_cases(self) -> Iterator[Case]:
        # A collection-group scan with no filter needs no extra index.
        for snapshot in self._db.collection_group("cases").stream():
            yield Case.from_store(snapshot.to_dict() or {})

    # personal details ----------------------------------------------------
    def save_personal(
        self, uid: str, details: PersonalDetails, doc_id: str | None = None
    ) -> PersonalRecord:
        record = PersonalRecord(id=doc_id or new_id(), updated_at=_now(), **details.model_dump())
        self._collection(uid, "personal").document(record.id).set(record.model_dump(mode="json"))
        return record

    def get_personal(self, uid: str, doc_id: str) -> PersonalRecord | None:
        snapshot = self._collection(uid, "personal").document(doc_id).get()
        if not snapshot.exists:
            return None
        return PersonalRecord.model_validate(snapshot.to_dict() or {})

    # consents ------------------------------------------------------------
    def add_consent(self, uid: str, consent: ConsentIn) -> ConsentRecord:
        record = ConsentRecord(id=new_id(), accepted_at=_now(), **consent.model_dump())
        self._collection(uid, "consents").document(record.id).set(record.model_dump(mode="json"))
        return record

    def latest_consent(self, uid: str) -> ConsentRecord | None:
        from google.cloud import firestore  # noqa: PLC0415 - heavy import

        query = (
            self._collection(uid, "consents")
            .order_by("accepted_at", direction=firestore.Query.DESCENDING)
            .limit(1)
        )
        for snapshot in query.stream():
            return ConsentRecord.model_validate(snapshot.to_dict() or {})
        return None

    # sessions ------------------------------------------------------------
    def save_session(self, session: Session) -> Session:
        self._collection(session.uid, "sessions").document(session.id).set(
            session.model_dump(mode="json")
        )
        return session

    def get_session(self, uid: str, session_id: str) -> Session | None:
        snapshot = self._collection(uid, "sessions").document(session_id).get()
        if not snapshot.exists:
            return None
        return Session.model_validate(snapshot.to_dict() or {})

    def save_vault(self, uid: str, session_id: str, vault: dict[str, str]) -> None:
        self._collection(uid, "vaults").document(session_id).set({"values": dict(vault)})

    def get_vault(self, uid: str, session_id: str) -> dict[str, str]:
        snapshot = self._collection(uid, "vaults").document(session_id).get()
        values = (snapshot.to_dict() or {}).get("values", {}) if snapshot.exists else {}
        return {str(key): str(value) for key, value in values.items()}

    def purge_sessions(self, updated_before: datetime) -> int:
        purged = 0
        # A collection-group scan with no filter needs no extra index (D-077).
        for snapshot in self._db.collection_group("sessions").stream():
            session = Session.model_validate(snapshot.to_dict() or {})
            if session.updated_at < updated_before:
                snapshot.reference.delete()
                self._collection(session.uid, "vaults").document(session.id).delete()
                purged += 1
        return purged

    # account -------------------------------------------------------------
    def delete_user(self, uid: str) -> None:
        for name in USER_COLLECTIONS:
            self._delete_collection(self._collection(uid, name))

    def _delete_collection(self, collection: firestore.CollectionReference) -> None:
        while True:
            documents = list(collection.limit(_DELETE_BATCH_SIZE).stream())
            if not documents:
                return
            batch = self._db.batch()
            for document in documents:
                batch.delete(document.reference)
            batch.commit()


@functools.cache
def _memory_repository() -> InMemoryCaseRepository:
    return InMemoryCaseRepository()


def get_repository() -> UserDataRepository:
    """Return the repository for the configured ``DATA_BACKEND``."""
    if settings.DATA_BACKEND == "memory":
        return _memory_repository()
    from core.firebase import get_firestore_client  # noqa: PLC0415 - heavy import

    return FirestoreCaseRepository(get_firestore_client())


def reset_memory_repository() -> None:
    """Drop all in-memory data (used between tests)."""
    _memory_repository.cache_clear()
