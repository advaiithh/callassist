"""Reminder emails in the citizen's language.

The wording lives in ``messages.json`` (one entry per interface language;
other languages fall back to English). Dates are written ``dd-mm-yyyy``, the
form used on Indian government documents, so they read the same in every
script.
"""

from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass
from importlib import resources
from typing import Any

from cases.models import Case
from legal.reminders import Reminder

_SLOT = re.compile(r"\{([a-z_]+)\}")


@functools.cache
def load_messages() -> dict[str, dict[str, Any]]:
    """Reminder wording, by language code."""
    text = resources.files("notifications").joinpath("messages.json").read_text(encoding="utf-8")
    languages: dict[str, dict[str, Any]] = json.loads(text)["languages"]
    return languages


def _fill(template: str, **values: str) -> str:
    """Replace ``{slot}``s in one pass, so values (such as a case title) are never re-read."""
    return _SLOT.sub(lambda match: values.get(match.group(1), match.group()), template)


@dataclass(frozen=True)
class ReminderEmail:
    """A rendered reminder."""

    subject: str
    body: str
    language: str


def render_reminder(case: Case, reminder: Reminder, *, app_url: str) -> ReminderEmail:
    """The reminder for one deadline of one case, in the case's language."""
    messages = load_messages()
    language = case.language if case.language in messages else "en"
    text = messages[language]
    what = str(text["deadlines"].get(reminder.key, reminder.key))
    if reminder.days_left == 0:
        when = str(text["today"])
    else:
        when = _fill(
            str(text["day" if reminder.days_left == 1 else "days"]),
            count=str(reminder.days_left),
        )
    date_text = reminder.due.strftime("%d-%m-%Y")
    note = text["authority"] if reminder.actor == "authority" else text["citizen"]
    lines = [
        str(text["greeting"]),
        "",
        _fill(str(text["intro"]), title=case.title),
        "",
        _fill(str(text["line"]), what=what, date=date_text, when=when),
        str(note),
    ]
    if not reminder.verified:
        lines.append(str(text["unverified"]))
    lines += [
        "",
        _fill(str(text["cta"]), url=f"{app_url.rstrip('/')}/cases"),
        "",
        "--",
        str(text["why"]),
        str(text["disclaimer"]),
    ]
    subject = _fill(str(text["subject"]), title=case.title, what=what, when=when)
    # Header injection is impossible: a subject is one line.
    return ReminderEmail(
        subject=" ".join(subject.split()), body="\n".join(lines), language=language
    )
