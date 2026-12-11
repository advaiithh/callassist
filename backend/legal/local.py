"""Local civic complaints: spot the service, find the office, list its channels.

A problem like "no water since morning" is not a CPGRAMS matter: it belongs to
the city's water board or the municipal corporation. This module decides, with
plain rules and no AI:

- **which service** the problem is about (``detect_service``, keywords in the 11
  app languages);
- **which office** handles it where the citizen lives (``find_local_office``),
  from the PIN code first (a city, then a statewide service), then the places
  they named, then the state's own water service or its village water helpline.

The offices and their phone numbers, WhatsApp numbers and websites come from
``legal/data/local_offices.json``. Every entry names its sources and stays
``verified: false`` until the owner confirms it, so the app always tells the
citizen to check the number. The app never files for the citizen: it opens the
office's channel, ready to send, and the citizen presses send.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from legal.data import _read_json, find_state

Service = Literal["water"]
ChannelKind = Literal["phone", "whatsapp", "sms", "email", "website"]
MatchedBy = Literal["pin", "place", "state"]

#: Words that mark a water problem, in every app language (matched case-insensitively).
SERVICE_KEYWORDS: dict[Service, tuple[str, ...]] = {
    "water": (
        "water", "tanker",  # English
        "पानी", "जल",  # Hindi
        "পানি", "জল",  # Bengali
        "पाणी",  # Marathi
        "தண்ணீர்", "குடிநீர்",  # Tamil
        "నీరు", "నీళ్లు",  # Telugu
        "ನೀರು",  # Kannada
        "വെള്ളം",  # Malayalam
        "પાણી",  # Gujarati
        "ପାଣି",  # Odia
        "ਪਾਣੀ",  # Punjabi
    ),
}  # fmt: skip

_PIN = re.compile(r"^[1-9]\d{5}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Channel(_Strict):
    """One way to reach an office."""

    kind: ChannelKind
    value: str = Field(min_length=3, max_length=200)
    label: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def _well_formed(self) -> Channel:
        if self.kind in {"phone", "whatsapp", "sms"} and not self.value.isdigit():
            msg = f"{self.kind} numbers are digits only (got {self.value!r})"
            raise ValueError(msg)
        if self.kind == "website" and not self.value.startswith("https://"):
            msg = "websites must be https:// links"
            raise ValueError(msg)
        if self.kind == "email" and "@" not in self.value:
            msg = "emails need an @"
            raise ValueError(msg)
        return self


class Area(_Strict):
    """Where an office's responsibility lies."""

    #: ``city``: one city's office; ``state``: a statewide water service (for example
    #: Kerala Water Authority); ``state_rural``: village piped water in one state.
    kind: Literal["city", "state", "state_rural"]
    state: str
    names: tuple[str, ...]
    pin_prefixes: tuple[str, ...]
    pin_ranges: tuple[tuple[int, int], ...]

    @field_validator("state")
    @classmethod
    def _known_state(cls, value: str) -> str:
        found = find_state(value)
        if found is None or found.name != value:
            msg = "use a state's canonical name from state_portals.json"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _locatable(self) -> Area:
        if self.kind == "city" and not self.names:
            msg = "a city needs its names"
            raise ValueError(msg)
        if self.kind == "state" and not (self.names or self.pin_prefixes or self.pin_ranges):
            msg = "a statewide service needs its PIN codes or its towns"
            raise ValueError(msg)
        return self

    def covers_pin(self, pin: int) -> bool:
        """True when the six-digit PIN code falls in this area."""
        text = str(pin)
        return any(text.startswith(prefix) for prefix in self.pin_prefixes) or any(
            low <= pin <= high for low, high in self.pin_ranges
        )


class LocalOffice(_Strict):
    """An office that takes complaints about one service in one area."""

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    service: Service
    name: str = Field(min_length=3)
    area: Area
    channels: tuple[Channel, ...] = Field(min_length=1)
    sources: tuple[HttpUrl, ...] = Field(min_length=1)
    source_kind: Literal["official", "secondary"]
    verified: bool


class LocalOfficeFile(_Strict):
    note: str
    checked_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    offices: tuple[LocalOffice, ...] = Field(min_length=1)


@dataclass(frozen=True)
class LocalMatch:
    """The office found for a complaint, and how it was found."""

    office: LocalOffice
    matched_by: MatchedBy


@functools.cache
def load_local_offices() -> tuple[LocalOffice, ...]:
    """Every listed office, in file order."""
    return LocalOfficeFile.model_validate(_read_json("local_offices.json")).offices


def detect_service(texts: Iterable[str]) -> Service | None:
    """The civic service the citizen's words are about, if any."""
    haystack = " ".join(texts).casefold()
    for service, keywords in SERVICE_KEYWORDS.items():
        if any(keyword.casefold() in haystack for keyword in keywords):
            return service
    return None


def _words(text: str) -> str:
    return f" {re.sub(r'[^a-z0-9]+', ' ', text.casefold())} "


def find_local_office(
    service: Service,
    *,
    pin_code: str | None = None,
    places: Iterable[str] = (),
    state: str | None = None,
) -> LocalMatch | None:
    """The office for ``service``: by PIN code, then a named place, then the state.

    Within each step a city beats a statewide service, and the state's village
    water line is the last resort.
    """
    offices = [office for office in load_local_offices() if office.service == service]
    located = [
        *(office for office in offices if office.area.kind == "city"),
        *(office for office in offices if office.area.kind == "state"),
    ]
    pin = (pin_code or "").strip()
    if _PIN.match(pin):
        for office in located:
            if office.area.covers_pin(int(pin)):
                return LocalMatch(office, "pin")
    named = "".join(_words(place) for place in places)
    for office in located:
        if any(_words(name) in named for name in office.area.names):
            return LocalMatch(office, "place")
    found = find_state(state)
    if found is not None:
        for kind in ("state", "state_rural"):
            for office in offices:
                if office.area.kind == kind and office.area.state == found.name:
                    return LocalMatch(office, "state")
    return None
