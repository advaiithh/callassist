"""The conversation engine: from spoken words to validated drafts.

``analyze`` (each turn): redact → extract → route → at most one follow-up question.
``draft`` (once confirmed): LLM items only → fixed template → portal-safe text →
translation → personal data restored last, on the server.

Personal details never reach an AI provider. The letter is rendered and
translated with ``[APPLICANT_*]`` tokens, and the citizen's typed details
replace those tokens only after every AI call has finished.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from django.utils import timezone
from pydantic import ValidationError

from accounts.personal import PersonalRecord
from ai.base import Providers, get_providers
from ai.redact import redact, restore
from ai.schemas import DraftItems, Extraction
from ai.tasks import draft_items, extract, follow_up, translate
from cases.models import new_id
from cases.repository import UserDataRepository
from conversation.models import MAX_FOLLOW_UPS, Session
from conversation.privacy import mask_people
from core.timeutil import utc_now
from legal import rules
from legal.data import authority_names, find_language, find_state
from legal.fees import fee_info
from legal.local import LocalMatch, Service, detect_service, find_local_office
from legal.portal import PortalResult, portal_ready
from legal.render import TemplateName, numbered, render, slots
from legal.router import Channel, Route, RouteRequest, route

BLANK = "____________"

#: Tokens for the citizen's typed details, swapped in after every AI call.
APPLICANT_TOKENS = {
    "applicant_name": "[APPLICANT_NAME]",
    "applicant_address": "[APPLICANT_ADDRESS]",
    "applicant_phone": "[APPLICANT_PHONE]",
    "applicant_email": "[APPLICANT_EMAIL]",
}

TEMPLATE_FOR: dict[str, TemplateName] = {
    "grievance": "cpgrams_grievance",
    "cpgrams_appeal": "cpgrams_appeal",
    "rti_application": "rti_6_1",
    "first_appeal": "rti_19_1",
    "second_appeal": "rti_19_3",
}

DOCUMENT_KIND = {
    "grievance": "public grievance",
    "local_complaint": "complaint to the local office that runs this service",
    "cpgrams_appeal": "appeal against a grievance closure",
    "rti_application": "RTI application under Section 6(1)",
    "first_appeal": "RTI first appeal under Section 19(1)",
    "second_appeal": "RTI second appeal under Section 19(3)",
}

_RTI_CHANNELS = (Channel.RTI_ONLINE, Channel.STATE_RTI)


class ConversationError(ValueError):
    """The request does not fit the conversation's state. Safe to show the citizen."""


@dataclass(frozen=True)
class NextQuestion:
    """One follow-up question, in English and in the citizen's language."""

    field: str
    text_en: str
    text: str


@dataclass(frozen=True)
class AnalyzeResult:
    """The outcome of one conversation turn."""

    session: Session
    extraction: Extraction
    route: Route
    next_question: NextQuestion | None
    excluded: bool


@dataclass(frozen=True)
class DraftEdit:
    """The citizen's own wording for one draft, from the Review screen."""

    items: list[str]
    subject: str = ""
    relief: str = ""


@dataclass(frozen=True)
class Draft:
    """One finished document."""

    title: str
    kind: str
    english_portal: str
    english_full: str
    native_full: str
    portal_length: int
    needs_pdf_attachment: bool
    #: The numbered items, subject and relief, so the citizen can edit them.
    items: list[str] = field(default_factory=list)
    subject: str = ""
    relief: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LocalComplaint:
    """A civic problem for a local office (water, ...), and the office if it is known."""

    service: Service
    match: LocalMatch | None


#: Who a local complaint is addressed to when the office is not in the directory yet.
UNKNOWN_LOCAL_OFFICE = {"water": "The officer in charge of water supply"}


@dataclass(frozen=True)
class DraftResult:
    """Every draft for a session (an RTI with several subjects gives several)."""

    drafts: list[Draft]
    route: Route
    authority: str
    language: str
    #: Set for a local civic complaint: the app offers one-tap sending to this office.
    local: LocalComplaint | None = None


def language_name(code: str) -> str:
    language = find_language(code)
    return language.name if language else code


def _restore_any(value: Any, vault: Mapping[str, str]) -> Any:
    if isinstance(value, str):
        return restore(value, vault)
    if isinstance(value, list):
        return [_restore_any(item, vault) for item in value]
    if isinstance(value, dict):
        return {key: _restore_any(item, vault) for key, item in value.items()}
    return value


def restore_extraction(extraction: Extraction, vault: Mapping[str, str]) -> Extraction:
    """A copy of the extraction with masked values put back (for display to the citizen)."""
    return Extraction.model_validate(_restore_any(extraction.model_dump(), vault))


def _route_for(extraction: Extraction) -> Route:
    return route(
        RouteRequest(
            request_type=extraction.request_type,
            government_level=extraction.government_level,
            state=extraction.state,
            exclusion_reason=extraction.exclusion_reason,
        )
    )


def analyze(  # noqa: PLR0913 - inputs of one turn, plus injected services
    uid: str,
    text: str,
    language: str,
    *,
    session_id: str | None = None,
    english: str | None = None,
    repository: UserDataRepository,
    providers: Providers | None = None,
) -> AnalyzeResult:
    """Process one turn of the conversation."""
    chosen = providers or get_providers()
    now = utc_now()
    if session_id is None:
        session = Session(id=new_id(), uid=uid, language=language, created_at=now, updated_at=now)
        vault: dict[str, str] = {}
    else:
        existing = repository.get_session(uid, session_id)
        if existing is None:
            msg = "We could not find that conversation. Please start again."
            raise ConversationError(msg)
        if existing.state == "DRAFTED":
            msg = "This conversation is finished. Start a new one for another problem."
            raise ConversationError(msg)
        session = existing
        vault = repository.get_vault(uid, session.id)

    spoken = (english or text).strip()
    if not spoken:
        msg = "Please say or type a few words about your problem."
        raise ConversationError(msg)
    masked, vault = redact(spoken, vault)
    masked, vault = mask_people(masked, vault)
    session.turns.append(masked)
    transcript = "\n".join(f"Turn {index}: {turn}" for index, turn in enumerate(session.turns, 1))

    extraction = extract(transcript, language_name(language), uid=uid, providers=chosen)
    chosen_route = _route_for(extraction)
    excluded = extraction.request_type == "excluded"

    question: NextQuestion | None = None
    pending = [name for name in extraction.missing_fields if name not in session.asked_fields]
    if not excluded and pending and session.follow_ups < MAX_FOLLOW_UPS:
        asked = follow_up(pending[0], extraction.summary_en, uid=uid, providers=chosen)
        native = (
            asked.question_en
            if language == "en"
            else translate(asked.question_en, language_name(language), uid=uid, providers=chosen)
        )
        question = NextQuestion(field=pending[0], text_en=asked.question_en, text=native)
        session.asked_fields.append(pending[0])
        session.state = "CLARIFYING"
    else:
        session.state = "CONFIRMING"

    session.extraction = extraction
    session.updated_at = now
    repository.save_session(session)
    repository.save_vault(uid, session.id, vault)
    return AnalyzeResult(
        session=session,
        extraction=restore_extraction(extraction, vault),
        route=chosen_route,
        next_question=question,
        excluded=excluded,
    )


def _choose_authority(extraction: Extraction, requested: str | None, chosen_route: Route) -> str:
    if requested:
        if requested not in authority_names() and requested not in _candidate_names(extraction):
            msg = "Please choose one of the suggested authorities."
            raise ConversationError(msg)
        return requested
    if extraction.authority_candidates:
        return extraction.authority_candidates[0].name
    if chosen_route.body:
        return chosen_route.body
    return "The concerned office"


def local_complaint_for(
    extraction: Extraction, turns: Sequence[str], personal: PersonalRecord | None
) -> LocalComplaint | None:
    """A grievance about a local service (not a Central matter) goes to the local office."""
    if extraction.request_type != "grievance" or extraction.government_level == "central":
        return None
    service = detect_service([extraction.summary_en, *turns])
    if service is None:
        return None
    places = [*extraction.entities.locations, *extraction.entities.offices]
    if personal is not None:
        places.append(personal.address)
    match = find_local_office(
        service,
        pin_code=personal.pin_code if personal else None,
        places=places,
        state=extraction.state,
    )
    return LocalComplaint(service=service, match=match)


def _addressee(
    extraction: Extraction, requested: str | None, chosen_route: Route, local: LocalComplaint | None
) -> tuple[str, str, TemplateName]:
    """Who the letter goes to, the kind of document, and its template."""
    if local is None:
        kind = extraction.request_type
        authority = _choose_authority(extraction, requested, chosen_route)
        return authority, DOCUMENT_KIND[kind], TEMPLATE_FOR[kind]
    office = local.match.office.name if local.match else UNKNOWN_LOCAL_OFFICE[local.service]
    return office, DOCUMENT_KIND["local_complaint"], "local_complaint"


def _candidate_names(extraction: Extraction) -> set[str]:
    return {pick.name for pick in extraction.authority_candidates}


def _facts_for(extraction: Extraction, items: list[str], summary: str) -> str:
    """The confirmed facts for one document (one subject only, for split RTIs)."""
    lines = [f"Summary: {summary}"]
    lines += [f"- {item}" for item in items]
    entities = extraction.entities
    for label, values in (
        ("Places", entities.locations),
        ("Dates", entities.dates),
        ("Reference numbers", entities.reference_numbers),
        ("Offices", entities.offices),
    ):
        if values:
            lines.append(f"{label}: {', '.join(values)}")
    return "\n".join(lines)


def _first(values: list[str]) -> str:
    return values[0] if values else BLANK


def _template_values(
    extraction: Extraction,
    written: DraftItems,
    authority: str,
    chosen_route: Route,
    personal: PersonalRecord | None,
) -> dict[str, str]:
    """Every slot any template may need; ``render`` is given only the ones it uses."""
    entities = extraction.entities
    state = find_state(extraction.state) if extraction.government_level == "state" else None
    items = numbered(written.items)
    return {
        **APPLICANT_TOKENS,
        "date": timezone.localdate().strftime("%d-%m-%Y"),
        "place": BLANK,
        "authority": authority,
        "authority_address": BLANK,
        "information_items": items,
        "fee_statement": fee_info(
            extraction.government_level,
            is_bpl=bool(personal and personal.is_bpl),
            state=state,
        ).statement,
        "preferred_format": "certified photocopies",
        "subject": written.subject or extraction.summary_en,
        "grievance_facts": items,
        "relief": written.relief or BLANK,
        "reference_numbers": ", ".join(entities.reference_numbers) or "None",
        "pio_details": f"Public Information Officer, {authority}",
        "faa_details": f"First Appellate Authority, {authority}",
        "application_date": _first(entities.dates),
        "registration_no": _first(entities.reference_numbers),
        "reply_summary": BLANK,
        "grounds": items,
        "commission": chosen_route.body or "Information Commission",
        "first_appeal_date": BLANK,
        "faa_order_summary": BLANK,
        "filed_on": _first(entities.dates),
        "closed_on": BLANK,
        "reasons": items,
    }


def _portal_body(kind: str, written: DraftItems) -> str:
    items = numbered(written.items)
    if kind == "rti_application":
        return (
            "Please provide the following information under Section 6(1) of the Right to "
            f"Information Act, 2005:\n{items}"
        )
    if kind == "first_appeal":
        return (
            f"Grounds of first appeal under Section 19(1):\n{items}\n"
            f"Relief sought: {written.relief}"
        )
    relief = f"\nRelief sought: {written.relief}" if written.relief else ""
    return f"{written.subject}\n{items}{relief}"


def fill_applicant(text: str, personal: PersonalRecord | None) -> str:
    values = {
        "[APPLICANT_NAME]": personal.full_name if personal else BLANK,
        "[APPLICANT_ADDRESS]": (
            f"{personal.address}{f' {personal.pin_code}' if personal.pin_code else ''}"
            if personal
            else BLANK
        ),
        "[APPLICANT_PHONE]": (personal.phone or BLANK) if personal else BLANK,
        "[APPLICANT_EMAIL]": (personal.email or BLANK) if personal else BLANK,
    }
    for token, value in values.items():
        text = text.replace(token, value)
    return text


def _warnings(
    extraction: Extraction,
    chosen_route: Route,
    personal: PersonalRecord | None,
    *,
    portal: PortalResult | None,
    local: LocalComplaint | None = None,
) -> list[str]:
    warnings: list[str] = []
    if local is not None and local.match is None:
        warnings.append(
            "We don't have this office's contact for your area yet: send it to your municipal "
            "office or gram panchayat."
        )
    elif local is not None and local.match is not None and not local.match.office.verified:
        warnings.append("Check the office's phone number on its own website before you send.")
    if not chosen_route.confident and local is None:
        warnings.append("Check that this is the right authority and portal before filing.")
    state = find_state(extraction.state) if extraction.government_level == "state" else None
    is_bpl = bool(personal and personal.is_bpl)
    if (
        extraction.request_type == "rti_application"
        and not fee_info(extraction.government_level, is_bpl=is_bpl, state=state).verified
    ):
        warnings.append("Check the application fee with the authority before paying.")
    if extraction.life_or_liberty:
        warnings.append(
            "This concerns life or liberty: say so clearly, as the reply is due within 48 hours."
        )
    if personal is None:
        warnings.append("Add your name and address before you file.")
    if portal is not None and portal.needs_pdf_attachment:
        warnings.append(
            f"The portal box holds {rules.PORTAL_TEXT_LIMIT} characters. The text was shortened; "
            "attach the full letter as a PDF (at most 1 MB)."
        )
    if portal is not None and portal.removed_chars:
        warnings.append("Some characters the portal does not accept were removed.")
    return warnings


def _edited_items(edit: DraftEdit, vault: dict[str, str]) -> tuple[DraftItems, dict[str, str]]:
    """The citizen's wording, masked like every other text before any AI call."""
    masked: list[str] = []
    for item in edit.items:
        text, vault = mask_people(*redact(item, vault))
        masked.append(text)
    subject, vault = mask_people(*redact(edit.subject, vault))
    relief, vault = mask_people(*redact(edit.relief, vault))
    try:
        written = DraftItems(items=masked, subject=subject, relief=relief)
    except ValidationError as exc:
        msg = "Each draft needs at least one item."
        raise ConversationError(msg) from exc
    return written, vault


def draft(  # noqa: PLR0913 - session reference plus the citizen's choices and services
    uid: str,
    session_id: str,
    *,
    personal_ref: str | None = None,
    authority: str | None = None,
    edits: Sequence[DraftEdit] | None = None,
    repository: UserDataRepository,
    providers: Providers | None = None,
) -> DraftResult:
    """Write the final documents for a confirmed conversation.

    With ``edits`` (one per draft, from the Review screen), the citizen's items
    replace the LLM's; they are masked before translation like everything else.
    """
    chosen = providers or get_providers()
    session = repository.get_session(uid, session_id)
    if session is None or session.extraction is None:
        msg = "Tell us about your problem first."
        raise ConversationError(msg)
    extraction = session.extraction
    if extraction.request_type == "excluded":
        msg = "This matter cannot be filed here. Please use the channel suggested."
        raise ConversationError(msg)
    personal = repository.get_personal(uid, personal_ref) if personal_ref else None
    if personal_ref and personal is None:
        msg = "We could not find your saved details. Please fill them in again."
        raise ConversationError(msg)

    vault = repository.get_vault(uid, session.id)
    chosen_route = _route_for(extraction)
    local = local_complaint_for(extraction, session.turns, personal)
    chosen_authority, document_kind, template = _addressee(
        extraction, authority, chosen_route, local
    )
    kind = extraction.request_type
    target_language = language_name(session.language)

    if kind == "rti_application" and len(extraction.subjects) > 1:
        parts = [(subject.title, subject.information_sought) for subject in extraction.subjects]
    else:
        items = (
            extraction.information_sought
            if kind == "rti_application"
            else extraction.grievance_facts
        )
        parts = [(extraction.summary_en, items or extraction.information_sought)]
    if edits is not None and len(edits) != len(parts):
        msg = "The drafts changed while you were editing. Please review them again."
        raise ConversationError(msg)

    drafts: list[Draft] = []
    for index, (title, items) in enumerate(parts):
        if edits is not None:
            written, vault = _edited_items(edits[index], vault)
        else:
            written = draft_items(
                document_kind, chosen_authority, _facts_for(extraction, items, summary=title),
                uid=uid, providers=chosen,
            )  # fmt: skip
        values = _template_values(extraction, written, chosen_authority, chosen_route, personal)
        english_masked = render(template, {key: values[key] for key in slots(template)})
        native_masked = (
            english_masked
            if session.language == "en"
            else translate(english_masked, target_language, uid=uid, providers=chosen)
        )
        body = restore(_portal_body(kind, written), vault)
        # RTI Online's 3,000-character, restricted-character box (BUILD_PROMPT section 6).
        portal = portal_ready(body) if chosen_route.channel in _RTI_CHANNELS else None
        english_portal = portal.text if portal else body
        drafts.append(
            Draft(
                title=restore(title, vault),
                kind=kind,
                english_portal=english_portal,
                english_full=fill_applicant(restore(english_masked, vault), personal),
                native_full=fill_applicant(restore(native_masked, vault), personal),
                portal_length=len(english_portal),
                needs_pdf_attachment=bool(portal and portal.needs_pdf_attachment),
                items=[restore(item, vault) for item in written.items],
                subject=restore(written.subject, vault),
                relief=restore(written.relief, vault),
                warnings=_warnings(extraction, chosen_route, personal, portal=portal, local=local),
            )
        )

    session.state = "DRAFTED"
    session.updated_at = utc_now()
    repository.save_session(session)
    if edits is not None:
        repository.save_vault(uid, session.id, vault)
    return DraftResult(
        drafts=drafts,
        route=chosen_route,
        authority=chosen_authority,
        language=session.language,
        local=local,
    )
