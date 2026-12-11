"""Consent records: which privacy-notice version a user accepted, in which language, and when.

Kept in ``users/{uid}/consents/{id}`` as an append-only log (DPDP Rules 2025
readiness: notice, consent, deletion).
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from core.timeutil import UtcDateTime

#: Bump whenever the in-app privacy notice changes; users are asked again.
CURRENT_NOTICE_VERSION = "2026-12-v2"

LANGUAGE_TAG_PATTERN = r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$"


class ConsentIn(BaseModel):
    """Body of ``POST /api/consent/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: str = Field(min_length=1, max_length=40)
    #: BCP-47 tag of the language the notice was shown (and read aloud) in.
    language: str = Field(pattern=LANGUAGE_TAG_PATTERN)


class ConsentRecord(ConsentIn):
    """A stored consent."""

    id: str
    accepted_at: UtcDateTime


class ConsentRepository(Protocol):
    """Storage for consent records. Implemented in ``cases.repository``."""

    def add_consent(self, uid: str, consent: ConsentIn) -> ConsentRecord:
        """Append a consent record."""
        ...

    def latest_consent(self, uid: str) -> ConsentRecord | None:
        """Return the most recent consent, or ``None``."""
        ...
