"""Tests for the reminder rules, the emails and the idempotent daily job."""

from __future__ import annotations

import smtplib
from datetime import date, timedelta
from typing import Any

import pytest
from django.core import mail
from freezegun import freeze_time
from rest_framework.test import APIClient

import core.urls  # noqa: F401 - load every view (and its models) before time is frozen
from accounts.personal import PersonalDetails
from cases.models import Case, CaseCreate
from cases.repository import InMemoryCaseRepository, get_repository
from cases.services import CaseEventCreate, record_event
from legal.deadlines import grievance_deadlines, rti_deadlines
from legal.escalation import Stage
from legal.reminders import band_for, due_reminders
from notifications.emails import load_messages, render_reminder
from notifications.jobs import run_reminders

CRON = "/api/cron/reminders/"
SECRET: dict[str, Any] = {"HTTP_X_CRON_SECRET": "test-cron-secret"}


class TestRules:
    @pytest.mark.parametrize(
        ("days_left", "band"),
        [(-1, None), (0, 0), (1, 1), (2, 3), (3, 3), (4, 7), (7, 7), (8, None), (30, None)],
    )
    def test_bands(self, days_left: int, band: int | None) -> None:
        assert band_for(days_left) == band

    def test_only_the_deadlines_that_matter_at_the_stage(self) -> None:
        deadlines = rti_deadlines(date(2026, 11, 1), first_appeal_on=date(2026, 12, 5))
        today = date(2026, 12, 31) - timedelta(days=7)

        at_rti = [r.key for r in due_reminders(Stage.RTI_FILED, deadlines, today)]
        at_appeal = [r.key for r in due_reminders(Stage.FIRST_APPEAL_FILED, deadlines, today)]

        assert at_rti == ["first_appeal_last_day"]
        assert at_appeal == []  # the first appeal is already filed

    def test_a_received_reply_or_order_needs_no_reminder(self) -> None:
        rti = rti_deadlines(date(2026, 11, 1))
        appeal = rti_deadlines(date(2026, 11, 1), first_appeal_on=date(2026, 12, 1))

        assert [
            r.key
            for r in due_reminders(Stage.RTI_FILED, rti, date(2026, 12, 1), reply_received=True)
        ] == []
        assert [
            r.key
            for r in due_reminders(
                Stage.FIRST_APPEAL_FILED, appeal, date(2026, 12, 31), faa_order_received=True
            )
        ] == []

    def test_grievance_stages(self) -> None:
        deadlines = grievance_deadlines(
            date(2026, 11, 1), closed_on=date(2026, 11, 10), appeal_on=date(2026, 11, 12),
            appeal_window_days=30, appeal_window_verified=False,
        )  # fmt: skip

        filed = list(due_reminders(Stage.GRIEVANCE_FILED, deadlines, date(2026, 11, 22)))
        checked = list(due_reminders(Stage.CLOSURE_CHECKED, deadlines, date(2026, 12, 10)))
        appealed = list(due_reminders(Stage.CPGRAMS_APPEAL_FILED, deadlines, date(2026, 12, 9)))

        assert [(r.key, r.band, r.actor) for r in filed] == [("resolution_due", 0, "authority")]
        assert [(r.key, r.band, r.verified) for r in checked] == [("appeal_last_day", 0, False)]
        assert [(r.key, r.band) for r in appealed] == [("appeal_decision_due", 3)]
        assert list(due_reminders(Stage.SECOND_APPEAL_FILED, deadlines, date(2026, 12, 9))) == []

    def test_ids_change_when_the_deadline_moves(self) -> None:
        early = next(
            due_reminders(Stage.RTI_FILED, rti_deadlines(date(2026, 11, 1)), date(2026, 11, 24))
        )
        late = next(
            due_reminders(Stage.RTI_FILED, rti_deadlines(date(2026, 11, 4)), date(2026, 11, 27))
        )

        assert early.id == "reply_due:2026-12-01:7"
        assert late.id == "reply_due:2026-12-04:7"


def make_case(
    repo: InMemoryCaseRepository,
    *,
    language: str = "en",
    email: str | None = "asha@example.org",
    title: str = "Road repair spending",
) -> Case:
    record = repo.save_personal("u", PersonalDetails(full_name="Asha", address="Pune", email=email))
    case = repo.create_case(
        "u",
        CaseCreate(kind="rti_application", title=title, language=language, personal_ref=record.id),
    )
    case = record_event(
        case,
        CaseEventCreate.model_validate({"action": "file_rti", "on": "2026-11-01"}),
        now=case.created_at,
        today=date(2026, 11, 1),
    )
    repo.save_case(case)
    return case


class Outbox:
    def __init__(self, failing: bool = False) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.failing = failing

    def __call__(self, subject: str, body: str, to_address: str) -> None:
        if self.failing:
            msg = "mail server down"
            raise smtplib.SMTPException(msg)
        self.sent.append((subject, body, to_address))


class TestEmails:
    def test_english(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo)
        reminder = next(
            due_reminders(Stage.RTI_FILED, rti_deadlines(date(2026, 11, 1)), date(2026, 11, 24))
        )

        email = render_reminder(case, reminder, app_url="https://app.example/")

        assert email.subject == "Road repair spending: RTI reply due, 7 days left"
        assert "RTI reply due: 01-12-2026 (7 days left)." in email.body
        assert "The office must act by this date." in email.body
        assert "https://app.example/cases" in email.body
        assert "not legal advice" in email.body

    def test_hindi_with_the_correct_dates(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo, language="hi", title="सड़क मरम्मत")
        reminder = next(
            due_reminders(Stage.RTI_FILED, rti_deadlines(date(2026, 11, 1)), date(2026, 11, 30))
        )

        email = render_reminder(case, reminder, app_url="https://app.example")

        assert email.language == "hi"
        assert email.subject == "सड़क मरम्मत: RTI जवाब की तारीख, 1 दिन बाकी"
        assert "RTI जवाब की तारीख: 01-12-2026 (1 दिन बाकी)।" in email.body
        assert email.body.startswith("नमस्ते,")
        assert "कानूनी सलाह नहीं" in email.body

    def test_today_an_unverified_limit_and_unknown_languages(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo, language="ur")
        reminder = next(
            due_reminders(
                Stage.CLOSURE_CHECKED,
                grievance_deadlines(date(2026, 11, 1), closed_on=date(2026, 11, 2),
                                    appeal_window_days=10),
                date(2026, 11, 12),
            )
        )  # fmt: skip

        email = render_reminder(case, reminder, app_url="x")

        assert email.language == "en"
        assert email.subject.endswith(", today")
        assert "You must act by this date." in email.body
        assert "not confirmed" in email.body

    def test_a_title_cannot_inject_headers_or_slots(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo, title="Road\nBcc: x@evil.example {url}")
        reminder = next(
            due_reminders(Stage.RTI_FILED, rti_deadlines(date(2026, 11, 1)), date(2026, 11, 24))
        )

        email = render_reminder(case, reminder, app_url="https://app.example")

        assert "\n" not in email.subject
        assert "{url}" in email.subject

    def test_every_language_has_every_message(self) -> None:
        messages = load_messages()
        keys = set(messages["en"])

        assert len(messages) == 11
        for code, text in messages.items():
            assert set(text) == keys, code
            assert set(text["deadlines"]) == set(messages["en"]["deadlines"]), code
            assert text["needs_review"] is (code != "en")


class TestJob:
    def test_sends_once_records_and_skips_drafts(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo)
        repo.create_case("u", CaseCreate(kind="grievance", title="Draft", language="en"))
        outbox = Outbox()

        first = run_reminders(repo, today=date(2026, 11, 24), app_url="x", send=outbox)
        second = run_reminders(repo, today=date(2026, 11, 24), app_url="x", send=outbox)

        assert (first.cases_checked, first.sent, second.sent) == (1, 1, 0)
        assert [to for _, _, to in outbox.sent] == ["asha@example.org"]
        stored = repo.get_case("u", case.id)
        assert stored is not None
        assert stored.reminders_sent == ["reply_due:2026-12-01:7"]

    def test_without_an_email_nothing_is_sent_until_one_is_added(self) -> None:
        repo = InMemoryCaseRepository()
        make_case(repo, email=None)
        outbox = Outbox()

        run = run_reminders(repo, today=date(2026, 11, 24), app_url="x", send=outbox)

        assert (run.sent, run.no_email) == (0, 1)
        assert outbox.sent == []

    def test_a_case_without_saved_details_counts_as_no_email(self) -> None:
        repo = InMemoryCaseRepository()
        case = make_case(repo)
        repo.save_case(case.model_copy(update={"personal_ref": None}))

        run = run_reminders(repo, today=date(2026, 11, 24), app_url="x", send=Outbox())

        assert run.no_email == 1

    def test_a_failed_send_is_retried_next_time(self) -> None:
        repo = InMemoryCaseRepository()
        make_case(repo)

        failed = run_reminders(repo, today=date(2026, 11, 25), app_url="x", send=Outbox(True))
        retried = run_reminders(repo, today=date(2026, 11, 26), app_url="x", send=Outbox())

        assert (failed.failed, failed.sent) == (1, 0)
        # The missed 7-day band is still sent, with the true days left.
        assert retried.sent == 1


def cron(client: APIClient, day: date, **headers: Any) -> Any:
    with freeze_time(f"{day.isoformat()} 09:00:00+05:30"):
        return client.post(CRON, **(SECRET | headers))


def record(client: APIClient, case_id: str, day: date, **body: Any) -> None:
    with freeze_time(f"{day.isoformat()} 12:00:00+05:30"):
        response = client.post(
            f"/api/cases/{case_id}/events/", {"on": day.isoformat(), **body}, format="json"
        )
    assert response.status_code == 201, response.json()


class TestCronEndpoint:
    def test_a_whole_rti_lifecycle_gets_exactly_the_right_reminders(
        self, alice: APIClient, anonymous: APIClient
    ) -> None:
        personal = alice.post(
            "/api/me/personal/",
            {"full_name": "Asha", "address": "Pune", "email": "asha@example.org"},
            format="json",
        ).json()["id"]
        case_id = alice.post(
            "/api/cases/",
            {"kind": "rti_application", "title": "Road", "language": "en",
             "personal_ref": personal},
            format="json",
        ).json()["id"]  # fmt: skip
        record(alice, case_id, date(2026, 11, 1), action="file_rti")

        sent: list[tuple[str, str]] = []
        day = date(2026, 11, 1)
        while day <= date(2027, 5, 10):
            if day == date(2026, 12, 10):
                record(alice, case_id, day, action="record_reply")
            if day == date(2027, 1, 5):
                record(alice, case_id, day, action="file_first_appeal")
            before = len(mail.outbox)
            response = cron(anonymous, day)
            assert response.status_code == 200
            sent += [(day.isoformat(), str(message.subject)) for message in mail.outbox[before:]]
            day += timedelta(days=1)

        assert sent == [
            # The PIO's reply is due on 1 December.
            ("2026-11-24", "Road: RTI reply due, 7 days left"),
            ("2026-11-28", "Road: RTI reply due, 3 days left"),
            ("2026-11-30", "Road: RTI reply due, 1 day left"),
            ("2026-12-01", "Road: RTI reply due, today"),
            # The reply came on 10 December: a first appeal is due within 30 days of it.
            ("2027-01-02", "Road: Last day for a first appeal, 7 days left"),
            # The first appeal was filed on 5 January: its reminders stop; the FAA's begin.
            ("2027-01-28", "Road: First appeal should be decided, 7 days left"),
            ("2027-02-01", "Road: First appeal should be decided, 3 days left"),
            ("2027-02-03", "Road: First appeal should be decided, 1 day left"),
            ("2027-02-04", "Road: First appeal should be decided, today"),
            ("2027-04-28", "Road: Last day for a second appeal, 7 days left"),
            ("2027-05-02", "Road: Last day for a second appeal, 3 days left"),
            ("2027-05-04", "Road: Last day for a second appeal, 1 day left"),
            ("2027-05-05", "Road: Last day for a second appeal, today"),
        ]
        assert all(message.to == ["asha@example.org"] for message in mail.outbox)

    def test_a_second_run_on_the_same_day_sends_nothing(
        self, alice: APIClient, anonymous: APIClient
    ) -> None:
        repo = get_repository()
        assert isinstance(repo, InMemoryCaseRepository)
        make_case(repo)

        first = cron(anonymous, date(2026, 11, 24)).json()
        second = cron(anonymous, date(2026, 11, 24)).json()

        assert (first["sent"], second["sent"]) == (1, 0)
        assert first["date"] == "2026-11-24"
        assert len(mail.outbox) == 1

    def test_the_daily_job_also_purges_old_conversations(
        self, alice: APIClient, anonymous: APIClient, settings: Any
    ) -> None:
        settings.SESSION_RETENTION_DAYS = 30
        with freeze_time("2026-10-01 10:00:00+05:30"):
            old = alice.post(
                "/api/analyze/", {"text": "My pension stopped", "language": "en"}, format="json"
            ).json()["session"]["id"]
        with freeze_time("2026-11-20 10:00:00+05:30"):
            recent = alice.post(
                "/api/analyze/", {"text": "My pension stopped", "language": "en"}, format="json"
            ).json()["session"]["id"]

        body = cron(anonymous, date(2026, 11, 24)).json()

        repo = get_repository()
        assert body["sessions_purged"] == 1
        assert repo.get_session("alice", old) is None
        assert repo.get_session("alice", recent) is not None

    @pytest.mark.parametrize("headers", [{}, {"HTTP_X_CRON_SECRET": "wrong"}])
    def test_a_wrong_or_missing_secret_is_403(
        self, anonymous: APIClient, headers: dict[str, Any]
    ) -> None:
        response = anonymous.post(CRON, **headers)

        assert response.status_code == 403

    def test_no_configured_secret_refuses_everything(
        self, anonymous: APIClient, settings: Any
    ) -> None:
        settings.CRON_SECRET = ""

        assert anonymous.post(CRON, HTTP_X_CRON_SECRET="").status_code == 403

    def test_only_post(self, anonymous: APIClient) -> None:
        assert anonymous.get(CRON, **SECRET).status_code == 405
