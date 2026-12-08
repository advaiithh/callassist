"""Personal details: the only place the citizen's identity is stored.

Lives in ``users/{uid}/personal/{docId}``, apart from case content. It is typed
by the citizen in a form, never spoken, and merged into a draft only on the
server, after every AI call has finished. **Nothing in ``ai/`` may import this
module**; ``tests/test_architecture.py`` enforces that.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from core.timeutil import UtcDateTime

PIN_CODE_PATTERN = r"^[1-9][0-9]{5}$"
INDIAN_MOBILE_PATTERN = r"^(\+91[\s-]?)?[6-9][0-9]{9}$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class PersonalDetails(BaseModel):
    """What the citizen types into the "Your details" form."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=120)
    address: str = Field(min_length=1, max_length=500)
    pin_code: str | None = Field(default=None, pattern=PIN_CODE_PATTERN)
    phone: str | None = Field(default=None, pattern=INDIAN_MOBILE_PATTERN)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)
    #: Below-poverty-line applicants pay no RTI fee (RTI Act 2005, Section 7(5)).
    is_bpl: bool = False
    bpl_card_number: str | None = Field(default=None, max_length=40)


class PersonalRecord(PersonalDetails):
    """Stored personal details with their document id."""

    id: str
    updated_at: UtcDateTime


class PersonalRepository(Protocol):
    """Storage for personal details. Implemented in ``cases.repository``."""

    def save_personal(
        self, uid: str, details: PersonalDetails, doc_id: str | None = None
    ) -> PersonalRecord:
        """Create (``doc_id=None``) or replace a personal-details document."""
        ...

    def get_personal(self, uid: str, doc_id: str) -> PersonalRecord | None:
        """Return one personal-details document, or ``None``."""
        ...
