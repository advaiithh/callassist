"""Conversation sessions: the state machine behind one voice conversation.

``COLLECTING → CLARIFYING (at most 4 follow-up questions) → CONFIRMING → DRAFTED``

A session stores only **masked** text (placeholders such as ``[PHONE_0]``).
The originals live in a separate vault document (``users/{uid}/vaults/{id}``)
that is read only when the final draft is assembled on the server.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ai.schemas import Extraction
from core.timeutil import UtcDateTime

SessionState = Literal["COLLECTING", "CLARIFYING", "CONFIRMING", "DRAFTED"]

#: The most follow-up questions one conversation may ask.
MAX_FOLLOW_UPS = 4


class Session(BaseModel):
    """One conversation."""

    model_config = ConfigDict(extra="forbid")

    id: str
    uid: str
    language: str
    state: SessionState = "COLLECTING"
    #: What the citizen said, turn by turn, already masked.
    turns: list[str] = Field(default_factory=list)
    asked_fields: list[str] = Field(default_factory=list)
    extraction: Extraction | None = None
    created_at: UtcDateTime
    updated_at: UtcDateTime

    @property
    def follow_ups(self) -> int:
        """How many follow-up questions have been asked."""
        return len(self.asked_fields)


class SessionRepository(Protocol):
    """Storage for sessions and their vaults. Implemented in ``cases.repository``."""

    def save_session(self, session: Session) -> Session:
        """Create or replace a session."""
        ...

    def get_session(self, uid: str, session_id: str) -> Session | None:
        """Return the session, or ``None`` if it does not exist for this user."""
        ...

    def save_vault(self, uid: str, session_id: str, vault: dict[str, str]) -> None:
        """Store the placeholder → original mapping for a session."""
        ...

    def get_vault(self, uid: str, session_id: str) -> dict[str, str]:
        """Return the vault (empty if none)."""
        ...

    def purge_sessions(self, updated_before: datetime) -> int:
        """Delete every session (and its vault) last updated before the cutoff; return how many."""
        ...
