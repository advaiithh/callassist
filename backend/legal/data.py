"""Typed access to the reference data in ``legal/data/*.json``.

Each file is validated against a Pydantic schema when first loaded, and a
broken data file fails at startup with a clear error. Values that are not
confirmed carry ``verified: false``; callers must surface "check with the
authority" for them.
"""

from __future__ import annotations

import functools
import json
import re
from importlib import resources
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

Script = Literal[
    "Arab", "Beng", "Deva", "Gujr", "Guru", "Knda", "Latn", "Mlym", "Mtei", "Olck", "Orya",
    "Taml", "Telu",
]  # fmt: skip


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Authority(_Strict):
    """A Central ministry or department the AI may choose."""

    name: str = Field(min_length=3)
    short_name: str = Field(min_length=2)
    parent: str | None
    level: Literal["central"]
    keywords: tuple[str, ...] = Field(min_length=1)

    @field_validator("keywords")
    @classmethod
    def _lower_case(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(keyword != keyword.lower() for keyword in value):
            msg = "keywords must be lower case"
            raise ValueError(msg)
        return value


class AuthorityFile(_Strict):
    note: str
    reviewed: bool
    authorities: tuple[Authority, ...] = Field(min_length=1)


class StatePortal(_Strict):
    """A state or union territory's grievance and RTI channels."""

    id: str = Field(pattern=r"^[a-z]+(-[a-z]+)*$")
    name: str
    kind: Literal["state", "union_territory"]
    grievance_portal_url: HttpUrl | None
    rti_portal_url: HttpUrl | None
    information_commission: str
    rti_fee_rupees: int | None = Field(ge=0)
    verified: bool

    @property
    def has_own_commission(self) -> bool:
        """False for union territories whose second appeals go to the CIC."""
        return self.information_commission != "Central Information Commission"


class StateFile(_Strict):
    note: str
    states: tuple[StatePortal, ...] = Field(min_length=1)


class Language(_Strict):
    """A language the app can offer."""

    code: str = Field(pattern=r"^[a-z]{2,3}$")
    name: str
    native_name: str
    script: Script
    noto_font: str = Field(pattern=r"^Noto ")
    direction: Literal["ltr", "rtl"]
    scheduled: bool
    gemini_asr_tested: bool
    gemini_tts_supported: bool


class LanguageFile(_Strict):
    note: str
    languages: tuple[Language, ...] = Field(min_length=1)


class CpgramsConfig(_Strict):
    """CPGRAMS values that are not confirmed in law or guidelines."""

    appeal_filing_window_days: int | None = Field(ge=1)
    verified: bool
    note: str


def _read_json(name: str) -> Any:
    text = resources.files("legal").joinpath("data", name).read_text(encoding="utf-8")
    return json.loads(text)


@functools.cache
def load_authorities() -> tuple[Authority, ...]:
    """All Central authorities, in file order."""
    return AuthorityFile.model_validate(_read_json("authorities.json")).authorities


@functools.cache
def load_states() -> tuple[StatePortal, ...]:
    """All states and union territories, in file order."""
    return StateFile.model_validate(_read_json("state_portals.json")).states


@functools.cache
def load_languages() -> tuple[Language, ...]:
    """All supported languages, in file order."""
    return LanguageFile.model_validate(_read_json("languages.json")).languages


@functools.cache
def load_cpgrams_config() -> CpgramsConfig:
    """Unconfirmed CPGRAMS values."""
    return CpgramsConfig.model_validate(_read_json("cpgrams.json"))


def authority_names() -> frozenset[str]:
    """The closed list of authority names; anything else from the AI is rejected."""
    return frozenset(authority.name for authority in load_authorities())


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def find_state(query: str | None) -> StatePortal | None:
    """Find a state or union territory by id or name, ignoring case and punctuation."""
    if not query:
        return None
    wanted = _normalise(query)
    for state in load_states():
        if wanted in {_normalise(state.id), _normalise(state.name)}:
            return state
    return None


def find_language(code: str) -> Language | None:
    """Find a language by its code (``hi``, ``ta``, ...)."""
    return next((language for language in load_languages() if language.code == code), None)


def search_authorities(text: str, limit: int = 25) -> list[Authority]:
    """Rank authorities by keyword hits in ``text`` (for the AI shortlist and as a fallback).

    Authorities with no hit are ranked after every hit, in file order, so the
    list always has ``limit`` entries (or all of them, if there are fewer).
    """
    haystack = f" {_normalise(text)} "

    def score(authority: Authority) -> int:
        terms = [*authority.keywords, authority.short_name.lower()]
        return sum(1 for term in terms if f" {_normalise(term)} " in haystack)

    ranked = sorted(load_authorities(), key=score, reverse=True)
    return ranked[:limit]
