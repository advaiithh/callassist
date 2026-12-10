"""Case data contracts (BUILD_PROMPT section 7).

A case is one document the citizen is preparing or has filed: a grievance, an
RTI application or an appeal. Deadlines are always computed by ``legal/``,
never typed in; ``CaseUpdate`` therefore has no ``deadlines`` field.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from accounts.consent import LANGUAGE_TAG_PATTERN
from core.timeutil import UtcDateTime

CaseKind = Literal[
    "grievance",
    "cpgrams_appeal",
    "rti_application",
    "first_appeal",
    "second_appeal",
]
GovernmentLevel = Literal["central", "state", "unknown"]

#: Status of a case that has been drafted but not yet filed.
DRAFT_STATUS = "DRAFT"


def new_id() -> str:
    """Return a random 32-character hex id."""
    return uuid.uuid4().hex


class Drafts(BaseModel):
    """The three renderings of a document."""

    model_config = ConfigDict(extra="forbid")

    #: English text sanitised for the RTI Online portal (at most 3,000 characters).
    english_portal: str = ""
    #: Complete English letter.
    english_full: str = ""
    #: Complete letter in the citizen's language.
    native_full: str = ""


class CaseEvent(BaseModel):
    """One entry in the case timeline. Every change records one."""

    model_config = ConfigDict(extra="forbid")

    at: UtcDateTime
    action: str
    detail: str = ""
    #: The day it happened in India, for events the citizen records (filed, replied...).
    on: date | None = None


class CaseFacts(BaseModel):
    """What has happened so far. Deadlines are computed from these dates only."""

    model_config = ConfigDict(extra="forbid")

    grievance_filed_on: date | None = None
    grievance_registration_no: str | None = None
    closed_on: date | None = None
    cpgrams_appeal_on: date | None = None
    rti_filed_on: date | None = None
    rti_registration_no: str | None = None
    via_apio: bool = False
    life_or_liberty: bool = False
    transferred_on: date | None = None
    reply_on: date | None = None
    first_appeal_on: date | None = None
    faa_order_on: date | None = None
    second_appeal_on: date | None = None
    finished_on: date | None = None


class Case(BaseModel):
    """A stored case."""

    model_config = ConfigDict(extra="forbid")

    id: str
    uid: str
    kind: CaseKind
    title: str
    language: str
    status: str
    authority: str | None = None
    government_level: GovernmentLevel = "unknown"
    state: str | None = None
    created_at: UtcDateTime
    updated_at: UtcDateTime
    filed_on: date | None = None
    registration_no: str | None = None
    drafts: Drafts = Field(default_factory=Drafts)
    deadlines: dict[str, date] = Field(default_factory=dict)
    events: list[CaseEvent] = Field(default_factory=list)
    facts: CaseFacts = Field(default_factory=CaseFacts)
    #: The numbered points (grievance facts or RTI items) of the filed document, used to
    #: check a reply against what was actually asked.
    points: list[str] = Field(default_factory=list)
    #: Ids of deadline reminders already emailed (``legal.reminders.Reminder.id``), so the
    #: daily job never sends the same one twice.
    reminders_sent: list[str] = Field(default_factory=list)
    #: Id of the ``users/{uid}/personal`` document merged into drafts, if any.
    personal_ref: str | None = None

    def to_store(self) -> dict[str, Any]:
        """Serialise for storage (dates and datetimes as ISO-8601 strings)."""
        return self.model_dump(mode="json")

    @classmethod
    def from_store(cls, data: dict[str, Any]) -> Case:
        """Rebuild a case from its stored form."""
        return cls.model_validate(data)


class CaseCreate(BaseModel):
    """Body of ``POST /api/cases/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: CaseKind
    title: str = Field(min_length=1, max_length=200)
    language: str = Field(pattern=LANGUAGE_TAG_PATTERN)
    authority: str | None = Field(default=None, max_length=200)
    government_level: GovernmentLevel = "unknown"
    state: str | None = Field(default=None, max_length=60)
    registration_no: str | None = Field(default=None, max_length=60)
    drafts: Drafts = Field(default_factory=Drafts)
    personal_ref: str | None = Field(default=None, max_length=64)
    points: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=20)


class CaseUpdate(BaseModel):
    """Body of ``PATCH /api/cases/{id}/``. Only the fields sent are changed.

    ``status``, ``events``, ``facts``, ``deadlines``, ``filed_on``, ``uid`` and
    ``id`` are deliberately absent: they change only through recorded events
    (``POST /api/cases/{id}/events/``) and the legal engine, never by hand.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    authority: str | None = Field(default=None, max_length=200)
    government_level: GovernmentLevel | None = None
    state: str | None = Field(default=None, max_length=60)
    registration_no: str | None = Field(default=None, max_length=60)
    drafts: Drafts | None = None
    personal_ref: str | None = Field(default=None, max_length=64)
    points: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=20)


def build_case(uid: str, data: CaseCreate, now: datetime) -> Case:
    """Create a new draft case from a request body."""
    return Case(
        id=new_id(),
        uid=uid,
        status=DRAFT_STATUS,
        created_at=now,
        updated_at=now,
        events=[CaseEvent(at=now, action="created", detail=data.kind)],
        **data.model_dump(),
    )


def apply_update(case: Case, changes: CaseUpdate, now: datetime) -> Case:
    """Return a copy of ``case`` with ``changes`` applied and an ``updated`` event."""
    fields = changes.model_dump(exclude_unset=True)
    if not fields:
        return case
    event = CaseEvent(at=now, action="updated", detail=", ".join(sorted(fields)))
    updated = case.model_copy(deep=True, update={**fields, "updated_at": now})
    if changes.drafts is not None:
        updated.drafts = changes.drafts.model_copy(deep=True)
    updated.events = [*case.events, event]
    return Case.model_validate(updated.model_dump())
