"""The daily reminder job: idempotent, so running it twice in a day sends nothing new.

For every active case it asks ``legal.reminders`` which reminders are due,
drops the ones already sent (``Case.reminders_sent``), emails the rest to the
address the citizen typed in "Your details", and records each one only after
it was handed to the mail server. A failed send is simply tried again on the
next run. Logs carry counts only: never an address, a title or a date.
"""

from __future__ import annotations

import logging
import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from cases.models import Case
from cases.repository import UserDataRepository
from cases.services import compute_deadlines
from legal.deadlines import InconsistentDatesError
from legal.escalation import Stage
from legal.reminders import Reminder, due_reminders
from notifications.emails import render_reminder

logger = logging.getLogger("callassist.reminders")

#: ``send(subject, body, to_address)``; raises on failure.
Sender = Callable[[str, str, str], None]


@dataclass
class ReminderRun:
    """What one run did (counts only)."""

    cases_checked: int = 0
    sent: int = 0
    no_email: int = 0
    failed: int = 0


def reminders_for(case: Case, today: date) -> list[Reminder]:
    """The reminders due today for ``case`` that have not been sent yet."""
    try:
        deadlines = compute_deadlines(case.facts, case.government_level)
    except InconsistentDatesError:  # pragma: no cover - dates are validated when recorded
        return []
    due = due_reminders(
        Stage(case.status),
        deadlines,
        today,
        reply_received=case.facts.reply_on is not None,
        faa_order_received=case.facts.faa_order_on is not None,
    )
    return [reminder for reminder in due if reminder.id not in case.reminders_sent]


def _address(case: Case, repository: UserDataRepository) -> str | None:
    if not case.personal_ref:
        return None
    personal = repository.get_personal(case.uid, case.personal_ref)
    return personal.email if personal and personal.email else None


def run_reminders(
    repository: UserDataRepository, *, today: date, app_url: str, send: Sender
) -> ReminderRun:
    """Send every reminder due today, at most once each."""
    run = ReminderRun()
    for case in repository.all_cases():
        if Stage(case.status) in (Stage.DRAFT, Stage.DONE):
            continue
        run.cases_checked += 1
        pending = reminders_for(case, today)
        if not pending:
            continue
        address = _address(case, repository)
        if address is None:
            run.no_email += len(pending)
            continue
        sent: list[str] = []
        for reminder in pending:
            email = render_reminder(case, reminder, app_url=app_url)
            try:
                send(email.subject, email.body, address)
            except (smtplib.SMTPException, OSError):
                run.failed += 1
                continue
            sent.append(reminder.id)
        if sent:
            run.sent += len(sent)
            repository.save_case(
                case.model_copy(update={"reminders_sent": [*case.reminders_sent, *sent]})
            )
    logger.info(
        "reminders checked=%d sent=%d no_email=%d failed=%d",
        run.cases_checked,
        run.sent,
        run.no_email,
        run.failed,
    )
    return run
