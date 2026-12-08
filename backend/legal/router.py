"""Pick the right channel for a request, with a plain-language reason.

The router never sends excluded matters to CPGRAMS, and never sends a state
authority's second appeal to the CIC, unless the state is a union territory
without its own information commission. It takes a small ``RouteRequest``
rather than the AI's ``Extraction``, so ``legal/`` never depends on ``ai/``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from legal import rules
from legal.data import StatePortal, find_state

RequestType = Literal[
    "grievance",
    "cpgrams_appeal",
    "rti_application",
    "first_appeal",
    "second_appeal",
    "excluded",
]
ExclusionReason = Literal["court", "religious", "service_matter", "rti"]
GovernmentLevel = Literal["central", "state", "unknown"]


class Channel(StrEnum):
    """Where the citizen files."""

    CPGRAMS = "cpgrams"
    STATE_GRIEVANCE = "state_grievance_portal"
    RTI_ONLINE = "rti_online"
    STATE_RTI = "state_rti_portal"
    CIC = "cic"
    SIC = "sic"
    LEGAL_AID = "legal_aid"
    DEPARTMENTAL = "departmental"


@dataclass(frozen=True)
class RouteRequest:
    """The facts the router needs (usually taken from an AI extraction)."""

    request_type: RequestType
    government_level: GovernmentLevel = "unknown"
    state: str | None = None
    exclusion_reason: ExclusionReason | None = None


@dataclass(frozen=True)
class Route:
    """The chosen channel and why."""

    channel: Channel
    reason: str
    #: Official portal to deep-link to, if one is known.
    portal_url: str | None
    #: Name of the commission (second appeals) or portal owner, when relevant.
    body: str | None = None
    #: False when the choice rests on unconfirmed data, or the level is unknown.
    confident: bool = True


def _url(value: object) -> str:
    """Render a validated URL without the trailing slash Pydantic adds."""
    return str(value).rstrip("/")


def route(request: RouteRequest) -> Route:
    """Choose a channel for ``request``."""
    if request.exclusion_reason == "rti":
        return route(
            RouteRequest(
                request_type="rti_application",
                government_level=request.government_level,
                state=request.state,
            )
        )
    if request.request_type == "excluded" or request.exclusion_reason is not None:
        return _excluded(request.exclusion_reason)

    state = find_state(request.state) if request.government_level == "state" else None
    if request.request_type in ("grievance", "cpgrams_appeal"):
        return _grievance(request, state)
    if request.request_type in ("rti_application", "first_appeal"):
        return _rti(request, state)
    return _second_appeal(request, state)


def _excluded(reason: ExclusionReason | None) -> Route:
    if reason == "service_matter":
        return Route(
            channel=Channel.DEPARTMENTAL,
            reason="CPGRAMS does not take up service matters of government employees. Use "
            "your department's own grievance or disciplinary mechanism.",
            portal_url=None,
        )
    if reason == "religious":
        return Route(
            channel=Channel.LEGAL_AID,
            reason="CPGRAMS does not take up religious matters. Free legal aid can advise "
            "where to go.",
            portal_url=rules.LEGAL_AID_URL,
            body="National Legal Services Authority",
        )
    return Route(
        channel=Channel.LEGAL_AID,
        reason="Court and sub judice matters are outside CPGRAMS. Free legal aid is "
        "available through the legal services authorities.",
        portal_url=rules.LEGAL_AID_URL,
        body="National Legal Services Authority",
    )


def _grievance(request: RouteRequest, state: StatePortal | None) -> Route:
    if request.government_level == "state":
        if state is not None and state.grievance_portal_url is not None:
            return Route(
                channel=Channel.STATE_GRIEVANCE,
                reason=f"This concerns the {state.name} government, so its grievance portal "
                "is the right place.",
                portal_url=_url(state.grievance_portal_url),
                body=state.name,
                confident=state.verified,
            )
        name = state.name if state else "the state"
        return Route(
            channel=Channel.CPGRAMS,
            reason=f"No verified grievance portal is listed for {name}. CPGRAMS forwards "
            "state grievances to the state government.",
            portal_url=rules.CPGRAMS_URL,
            confident=False,
        )
    return Route(
        channel=Channel.CPGRAMS,
        reason="Grievances about Central ministries and departments go to CPGRAMS.",
        portal_url=rules.CPGRAMS_URL,
        confident=request.government_level == "central",
    )


def _rti(request: RouteRequest, state: StatePortal | None) -> Route:
    if request.government_level == "state":
        if state is not None and state.rti_portal_url is not None:
            return Route(
                channel=Channel.STATE_RTI,
                reason=f"RTI requests to the {state.name} government use its own RTI portal.",
                portal_url=_url(state.rti_portal_url),
                body=state.name,
                confident=state.verified,
            )
        name = state.name if state else "this state"
        return Route(
            channel=Channel.STATE_RTI,
            reason=f"No online RTI portal is listed for {name}. Send the application by post "
            "to the PIO, with the fee the state prescribes.",
            portal_url=None,
            body=state.name if state else None,
            confident=False,
        )
    return Route(
        channel=Channel.RTI_ONLINE,
        reason="RTI requests and first appeals to Central public authorities can be filed on "
        "RTI Online.",
        portal_url=rules.RTI_ONLINE_URL,
        confident=request.government_level == "central",
    )


def _second_appeal(request: RouteRequest, state: StatePortal | None) -> Route:
    if request.government_level == "state":
        if state is not None and not state.has_own_commission:
            return Route(
                channel=Channel.CIC,
                reason=f"{state.name} has no State Information Commission, so second appeals go "
                "to the Central Information Commission.",
                portal_url=rules.CIC_SECOND_APPEAL_URL,
                body=state.information_commission,
                confident=state.verified,
            )
        return Route(
            channel=Channel.SIC,
            reason="Second appeals about state public authorities go to the State Information "
            "Commission.",
            portal_url=None,
            body=state.information_commission if state else None,
            confident=state is not None and state.verified,
        )
    return Route(
        channel=Channel.CIC,
        reason="Second appeals about Central public authorities go to the Central Information "
        "Commission.",
        portal_url=rules.CIC_SECOND_APPEAL_URL,
        body="Central Information Commission",
        confident=request.government_level == "central",
    )
