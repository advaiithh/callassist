"""Contract tests every ``UserDataRepository`` must pass.

Each test runs twice: against the in-memory store and against Firestore (via
the emulator, which ``make test-backend`` starts automatically).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from accounts.consent import ConsentIn
from accounts.personal import PersonalDetails
from cases.models import CaseCreate, CaseUpdate, apply_update, new_id
from cases.repository import (
    FirestoreCaseRepository,
    InMemoryCaseRepository,
    UserDataRepository,
)
from conversation.models import Session
from core.timeutil import utc_now

if TYPE_CHECKING:
    from google.cloud import firestore

NEW_CASE = CaseCreate(kind="rti_application", title="Ration card delay", language="mr")
DETAILS = PersonalDetails(full_name="Ravi Patil", address="Pune", pin_code="411001")


@pytest.fixture(params=["memory", pytest.param("firestore", marks=pytest.mark.emulator)])
def repo(request: pytest.FixtureRequest) -> Iterator[UserDataRepository]:
    if request.param == "memory":
        yield InMemoryCaseRepository()
        return
    client: firestore.Client = request.getfixturevalue("firestore_client")
    yield FirestoreCaseRepository(client)


class TestCases:
    def test_create_then_get(self, repo: UserDataRepository) -> None:
        created = repo.create_case("u1", NEW_CASE)

        assert repo.get_case("u1", created.id) == created

    def test_get_is_scoped_to_the_owner(self, repo: UserDataRepository) -> None:
        created = repo.create_case("u1", NEW_CASE)

        assert repo.get_case("u2", created.id) is None
        assert repo.get_case("u1", "0" * 32) is None

    def test_list_newest_first(self, repo: UserDataRepository) -> None:
        first = repo.create_case("u1", NEW_CASE)
        second = repo.create_case("u1", NEW_CASE.model_copy(update={"title": "Second"}))
        repo.create_case("u2", NEW_CASE)

        assert [case.id for case in repo.list_cases("u1")] == [second.id, first.id]

    def test_save_replaces(self, repo: UserDataRepository) -> None:
        from django.utils import timezone  # noqa: PLC0415

        case = repo.create_case("u1", NEW_CASE)
        updated = apply_update(case, CaseUpdate(registration_no="R-1"), timezone.now())

        repo.save_case(updated)

        assert repo.get_case("u1", case.id) == updated

    def test_delete(self, repo: UserDataRepository) -> None:
        case = repo.create_case("u1", NEW_CASE)

        assert repo.delete_case("u1", case.id) is True
        assert repo.get_case("u1", case.id) is None
        assert repo.delete_case("u1", case.id) is False

    def test_returned_objects_are_copies(self, repo: UserDataRepository) -> None:
        case = repo.create_case("u1", NEW_CASE)
        case.title = "mutated by caller"

        stored = repo.get_case("u1", case.id)

        assert stored is not None
        assert stored.title == NEW_CASE.title


class TestPersonal:
    def test_create_get_replace(self, repo: UserDataRepository) -> None:
        record = repo.save_personal("u1", DETAILS)

        assert repo.get_personal("u1", record.id) == record

        replaced = repo.save_personal(
            "u1", DETAILS.model_copy(update={"full_name": "R. Patil"}), doc_id=record.id
        )
        assert repo.get_personal("u1", record.id) == replaced
        assert replaced.full_name == "R. Patil"

    def test_scoped_to_owner(self, repo: UserDataRepository) -> None:
        record = repo.save_personal("u1", DETAILS)

        assert repo.get_personal("u2", record.id) is None


class TestConsent:
    def test_latest_wins(self, repo: UserDataRepository) -> None:
        assert repo.latest_consent("u1") is None

        repo.add_consent("u1", ConsentIn(version="v1", language="hi"))
        second = repo.add_consent("u1", ConsentIn(version="v2", language="ta"))

        assert repo.latest_consent("u1") == second
        assert repo.latest_consent("u2") is None


def _session(uid: str = "u1") -> Session:
    now = utc_now()
    return Session(id=new_id(), uid=uid, language="hi", turns=["my pension [PHONE_0]"],
                   created_at=now, updated_at=now)  # fmt: skip


class TestSessions:
    def test_save_get_and_replace(self, repo: UserDataRepository) -> None:
        session = _session()
        repo.save_session(session)
        assert repo.get_session("u1", session.id) == session

        session.state = "CONFIRMING"
        session.asked_fields.append("reference_number")
        repo.save_session(session)

        stored = repo.get_session("u1", session.id)
        assert stored is not None
        assert stored.state == "CONFIRMING"
        assert stored.follow_ups == 1

    def test_scoped_to_owner(self, repo: UserDataRepository) -> None:
        session = _session()
        repo.save_session(session)

        assert repo.get_session("u2", session.id) is None

    def test_vaults(self, repo: UserDataRepository) -> None:
        assert repo.get_vault("u1", "s1") == {}

        repo.save_vault("u1", "s1", {"[PHONE_0]": "9876543210"})

        assert repo.get_vault("u1", "s1") == {"[PHONE_0]": "9876543210"}
        assert repo.get_vault("u2", "s1") == {}

    def test_purge_removes_old_sessions_and_their_vaults_only(
        self, repo: UserDataRepository
    ) -> None:
        old, fresh, other_user = _session(), _session(), _session("u2")
        old.updated_at = utc_now() - timedelta(days=40)
        other_user.updated_at = utc_now() - timedelta(days=31)
        for session in (old, fresh, other_user):
            repo.save_session(session)
            repo.save_vault(session.uid, session.id, {"[PHONE_0]": "9876543210"})

        purged = repo.purge_sessions(utc_now() - timedelta(days=30))

        assert purged == 2
        assert repo.get_session("u1", old.id) is None
        assert repo.get_vault("u1", old.id) == {}
        assert repo.get_session("u2", other_user.id) is None
        assert repo.get_session("u1", fresh.id) is not None
        assert repo.get_vault("u1", fresh.id) == {"[PHONE_0]": "9876543210"}


class TestDeleteUser:
    def test_removes_everything_for_that_user_only(self, repo: UserDataRepository) -> None:
        case = repo.create_case("u1", NEW_CASE)
        record = repo.save_personal("u1", DETAILS)
        repo.add_consent("u1", ConsentIn(version="v1", language="hi"))
        session = _session()
        repo.save_session(session)
        repo.save_vault("u1", session.id, {"[PHONE_0]": "9876543210"})
        other = repo.create_case("u2", NEW_CASE)

        repo.delete_user("u1")

        assert repo.get_case("u1", case.id) is None
        assert repo.list_cases("u1") == []
        assert repo.get_personal("u1", record.id) is None
        assert repo.latest_consent("u1") is None
        assert repo.get_session("u1", session.id) is None
        assert repo.get_vault("u1", session.id) == {}
        assert repo.get_case("u2", other.id) == other

    def test_deleting_an_unknown_user_is_harmless(self, repo: UserDataRepository) -> None:
        repo.delete_user("nobody")
