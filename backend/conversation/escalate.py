"""Replies from the government and the next rung of the ladder.

- ``check_case_closure``: is this closure reply a real fix? (AI labels it, ``legal.closure``
  decides the next step.)
- ``check_case_reply``: what is wrong with a PIO's reply? (AI reads it, ``legal.rti_reply``
  turns it into grounds of appeal.)
- ``build_next_draft``: the CPGRAMS appeal, the RTI on the grievance, or the first or
  second appeal, filled from the case's own dates.

Before any AI call the reply and the case's points are masked: patterns with
``redact`` and the citizen's own typed name and address with ``mask_known``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal

from django.utils import timezone

from accounts.personal import PersonalRecord
from ai.base import Providers, get_providers
from ai.checks import assess_rti_reply, check_closure
from ai.redact import Vault, mask_known, redact, restore
from ai.schemas import ClosureVerdict, PointCheck, RtiReplyAssessment
from ai.tasks import translate
from cases.models import Case, CaseEvent, CaseKind
from cases.repository import UserDataRepository
from cases.services import CaseEventError, compute_deadlines
from conversation.engine import APPLICANT_TOKENS, BLANK, Draft, fill_applicant, language_name
from conversation.privacy import mask_people
from legal import rules
from legal.closure import (
    CHECKABLE_STAGES,
    VERDICT_EXPLANATION,
    ClosureDecision,
    decide_after_closure,
)
from legal.data import find_state
from legal.deadlines import InconsistentDatesError
from legal.escalation import InvalidTransitionError, Stage
from legal.fees import fee_info
from legal.portal import PortalResult, portal_ready
from legal.render import TemplateName, numbered, render, slots
from legal.rti_reply import ReplyFacts, ReplyReview, review_reply

NextDocument = Literal["cpgrams_appeal", "rti_on_grievance", "first_appeal", "second_appeal"]

ALLOWED_STAGES: Final[dict[NextDocument, frozenset[Stage]]] = {
    "cpgrams_appeal": frozenset({Stage.GRIEVANCE_FILED, Stage.CLOSURE_CHECKED}),
    "rti_on_grievance": frozenset(
        {Stage.GRIEVANCE_FILED, Stage.CLOSURE_CHECKED, Stage.CPGRAMS_APPEAL_FILED}
    ),
    "first_appeal": frozenset({Stage.RTI_FILED}),
    "second_appeal": frozenset({Stage.FIRST_APPEAL_FILED}),
}
KIND: Final[dict[NextDocument, CaseKind]] = {
    "cpgrams_appeal": "cpgrams_appeal",
    "rti_on_grievance": "rti_application",
    "first_appeal": "first_appeal",
    "second_appeal": "second_appeal",
}
TEMPLATE: Final[dict[NextDocument, TemplateName]] = {
    "cpgrams_appeal": "cpgrams_appeal",
    "rti_on_grievance": "rti_6_1",
    "first_appeal": "rti_19_1",
    "second_appeal": "rti_19_3",
}

CPGRAMS_RELIEF = "Please reopen my grievance, act on each point, and tell me what was done."
FIRST_APPEAL_RELIEF = (
    "Direct the Public Information Officer to supply the complete information sought, free of "
    "charge under Section 7(6) where the time limit was missed."
)
SECOND_APPEAL_RELIEF = (
    "Direct the public authority to supply the information sought, and consider a penalty on "
    "the Public Information Officer under Section 20."
)
DEEMED_REFUSAL = (
    "No reply was received within the 30 days allowed by Section 7(1). Under Section 7(2) this "
    "is deemed a refusal of the request."
)
NO_FAA_ORDER = (
    "The First Appellate Authority did not decide the first appeal within the time allowed by "
    "Section 19(6)."
)
FAA_ORDER_UNHELPFUL = (
    "The order of the First Appellate Authority does not provide the information sought."
)

_ADDRESS_SPLIT = re.compile(r"[,\n]")
MIN_ADDRESS_PART = 6


# ------------------------------------------------------------------ masking


def known_values(personal: PersonalRecord | None) -> dict[str, list[str]]:
    """The citizen's typed name and address, as values ``mask_known`` should hide."""
    if personal is None:
        return {}
    parts = [part.strip() for part in _ADDRESS_SPLIT.split(personal.address)]
    return {
        "NAME": [personal.full_name, *personal.full_name.split()],
        "ADDRESS": [personal.address, *(part for part in parts if len(part) >= MIN_ADDRESS_PART)],
    }


def mask(text: str, known: dict[str, list[str]], vault: Vault) -> tuple[str, Vault]:
    """Hide the citizen's known details, every pattern ``redact`` knows, then other names."""
    text, vault = mask_known(text, known, vault)
    return mask_people(*redact(text, vault))


def _mask_all(
    texts: list[str], known: dict[str, list[str]], vault: Vault
) -> tuple[list[str], Vault]:
    masked: list[str] = []
    for text in texts:
        hidden, vault = mask(text, known, vault)
        masked.append(hidden)
    return masked, vault


def _restore_checks(checks: list[PointCheck], vault: Vault) -> list[PointCheck]:
    return [
        check.model_copy(
            update={"point": restore(check.point, vault), "quote": restore(check.quote, vault)}
        )
        for check in checks
    ]


def _personal(uid: str, case: Case, repository: UserDataRepository) -> PersonalRecord | None:
    return repository.get_personal(uid, case.personal_ref) if case.personal_ref else None


def _check_date(on: date | None, today: date) -> None:
    if on is not None and on > today:
        msg = "That date is in the future. Please check it."
        raise CaseEventError(msg)


# ------------------------------------------------------------ closure check


@dataclass(frozen=True)
class ClosureCheck:
    """A checked closure reply and what to do next."""

    case: Case
    verdict: ClosureVerdict
    decision: ClosureDecision
    explanation: str


def check_case_closure(  # noqa: PLR0913 - the reply plus the case's context and services
    uid: str,
    case: Case,
    reply: str,
    *,
    closed_on: date | None,
    today: date,
    now: datetime,
    repository: UserDataRepository,
    providers: Providers | None = None,
) -> ClosureCheck:
    """Label a closure reply and decide the next step. Records a ``closure_checked`` event."""
    stage = Stage(case.status)
    if stage not in CHECKABLE_STAGES:
        msg = "A closure reply can be checked only after a grievance or an appeal is filed."
        raise InvalidTransitionError(msg)
    _check_date(closed_on, today)

    known = known_values(_personal(uid, case, repository))
    masked_reply, vault = mask(reply, known, {})
    masked_points, vault = _mask_all(case.points, known, vault)
    verdict = check_closure(masked_reply, masked_points, uid=uid, providers=providers)
    shown = verdict.model_copy(
        update={
            "addresses_points": _restore_checks(verdict.addresses_points, vault),
            "reasons": [restore(reason, vault) for reason in verdict.reasons],
        }
    )

    facts = case.facts.model_copy()
    if closed_on is not None and stage is Stage.GRIEVANCE_FILED:
        facts.closed_on = closed_on
    try:
        deadlines = compute_deadlines(facts, case.government_level)
    except InconsistentDatesError as exc:
        msg = "The reply date is before the grievance was filed. Please check it."
        raise CaseEventError(msg) from exc
    decision = decide_after_closure(verdict.verdict, stage=stage, deadlines=deadlines, today=today)

    event = CaseEvent(at=now, action="closure_checked", detail=verdict.verdict, on=closed_on)
    updated = case.model_copy(
        deep=True, update={"events": [*case.events, event], "updated_at": now}
    )
    repository.save_case(updated)
    return ClosureCheck(updated, shown, decision, VERDICT_EXPLANATION[verdict.verdict])


# ---------------------------------------------------------- RTI reply check


@dataclass(frozen=True)
class ReplyCheck:
    """A checked PIO reply, its grounds of appeal, and a first appeal when one is advised."""

    case: Case
    assessment: RtiReplyAssessment
    review: ReplyReview
    first_appeal_last_day: date | None
    draft: Draft | None


def check_case_reply(  # noqa: PLR0913 - the reply plus the case's context and services
    uid: str,
    case: Case,
    reply: str,
    *,
    reply_on: date | None,
    today: date,
    now: datetime,
    repository: UserDataRepository,
    providers: Providers | None = None,
) -> ReplyCheck:
    """Check a PIO's reply against the Act and draft a first appeal when there are grounds."""
    if Stage(case.status) is not Stage.RTI_FILED:
        msg = "A PIO's reply can be checked only after the RTI application is filed."
        raise InvalidTransitionError(msg)
    _check_date(reply_on, today)

    known = known_values(_personal(uid, case, repository))
    masked_reply, vault = mask(reply, known, {})
    masked_items, vault = _mask_all(case.points, known, vault)
    assessment = assess_rti_reply(masked_reply, masked_items, uid=uid, providers=providers)
    shown = assessment.model_copy(
        update={
            "addresses_items": _restore_checks(assessment.addresses_items, vault),
            "summary": restore(assessment.summary, vault),
        }
    )

    facts = case.facts.model_copy()
    if reply_on is not None:
        facts.reply_on = reply_on
    try:
        deadlines = compute_deadlines(facts, case.government_level)
    except InconsistentDatesError as exc:
        msg = "The reply date is before the application was filed. Please check it."
        raise CaseEventError(msg) from exc
    reply_due = deadlines.get("reply_due")
    appeal_last = deadlines.get("first_appeal_last_day")

    answered = tuple(check.addressed for check in shown.addresses_items) if case.points else ()
    review = review_reply(
        reply,
        ReplyFacts(
            refusal=shown.refusal,
            gives_reasons=shown.gives_reasons,
            faa_details_present=shown.faa_details_present,
            items_answered=answered,
        ),
        reply_on=facts.reply_on,
        reply_due=reply_due.due if reply_due else None,
        today=today,
    )

    checked = case.model_copy(update={"facts": facts})
    draft = (
        build_next_draft(
            uid,
            checked,
            "first_appeal",
            reasons=[flag.ground for flag in review.flags],
            reply_summary=shown.summary or None,
            repository=repository,
            providers=providers,
        )
        if review.appeal_advised
        else None
    )
    event = CaseEvent(
        at=now, action="reply_checked", detail=", ".join(review.codes) or "no_problems", on=reply_on
    )
    updated = case.model_copy(
        deep=True, update={"events": [*case.events, event], "updated_at": now}
    )
    repository.save_case(updated)
    return ReplyCheck(updated, shown, review, appeal_last.due if appeal_last else None, draft)


# --------------------------------------------------------- next-rung drafts


def _day(value: date | None) -> str:
    return value.strftime("%d-%m-%Y") if value else BLANK


def _commission(case: Case) -> str:
    if case.government_level == "state":
        return f"State Information Commission{f', {case.state}' if case.state else ''}"
    return "Central Information Commission"


@dataclass(frozen=True)
class _Document:
    title: str
    values: dict[str, str]
    points: list[str]
    relief: str
    portal_body: str


def _cpgrams_appeal(case: Case, reasons: list[str], relief: str | None) -> _Document:
    number = case.facts.grievance_registration_no or case.registration_no or BLANK
    reasons = reasons or [BLANK]
    relief = relief or CPGRAMS_RELIEF
    return _Document(
        title=f"Appeal against the closure of grievance {number}",
        values={
            "registration_no": number,
            "filed_on": _day(case.facts.grievance_filed_on),
            "closed_on": _day(case.facts.closed_on),
            "reasons": numbered(reasons),
            "relief": relief,
        },
        points=reasons,
        relief=relief,
        portal_body=f"Reasons:\n{numbered(reasons)}\nRelief sought: {relief}",
    )


def _rti_on_grievance(case: Case, personal: PersonalRecord | None) -> _Document:
    number = case.facts.grievance_registration_no or case.registration_no or BLANK
    items = [
        "Certified copies of the file notings, correspondence and action taken report on "
        f"grievance registration no. {number}.",
        f"The dates on which grievance registration no. {number} was received, forwarded and "
        "closed, and the designations of the officers who dealt with it.",
    ]
    state = find_state(case.state) if case.government_level == "state" and case.state else None
    fee = fee_info(case.government_level, is_bpl=bool(personal and personal.is_bpl), state=state)
    return _Document(
        title=f"RTI on the action taken on grievance {number}",
        values={
            "information_items": numbered(items),
            "fee_statement": fee.statement,
            "preferred_format": "certified photocopies",
        },
        points=items,
        relief="",
        portal_body=(
            "Please provide the following information under Section 6(1) of the Right to "
            f"Information Act, 2005:\n{numbered(items)}"
        ),
    )


def _rti_details(case: Case, reply_summary: str | None) -> dict[str, str]:
    facts = case.facts
    authority = case.authority or "The concerned office"
    summary = reply_summary or (
        "No reply was received."
        if facts.reply_on is None
        else f"Reply dated {_day(facts.reply_on)}."
    )
    return {
        "application_date": _day(facts.rti_filed_on),
        "registration_no": facts.rti_registration_no or case.registration_no or BLANK,
        "reply_summary": summary,
        "pio_details": f"Public Information Officer, {authority}",
    }


def _first_appeal(
    case: Case, reasons: list[str], reply_summary: str | None, relief: str | None
) -> _Document:
    grounds = reasons or [DEEMED_REFUSAL if case.facts.reply_on is None else BLANK]
    relief = relief or FIRST_APPEAL_RELIEF
    return _Document(
        title="First appeal under Section 19(1)",
        values={
            **_rti_details(case, reply_summary),
            "grounds": numbered(grounds),
            "relief": relief,
        },
        points=grounds,
        relief=relief,
        portal_body=(
            f"Grounds of first appeal under Section 19(1):\n{numbered(grounds)}\n"
            f"Relief sought: {relief}"
        ),
    )


def _second_appeal(
    case: Case, reasons: list[str], reply_summary: str | None, relief: str | None
) -> _Document:
    facts = case.facts
    authority = case.authority or "The concerned office"
    grounds = reasons or [NO_FAA_ORDER if facts.faa_order_on is None else FAA_ORDER_UNHELPFUL]
    relief = relief or SECOND_APPEAL_RELIEF
    order = (
        "No order was passed within the time allowed by Section 19(6)."
        if facts.faa_order_on is None
        else f"Order dated {_day(facts.faa_order_on)}."
    )
    return _Document(
        title=f"Second appeal under Section 19(3) to the {_commission(case)}",
        values={
            **_rti_details(case, reply_summary),
            "first_appeal_date": _day(facts.first_appeal_on),
            "faa_order_summary": order,
            "faa_details": f"First Appellate Authority, {authority}",
            "commission": _commission(case),
            "grounds": numbered(grounds),
            "relief": relief,
        },
        points=grounds,
        relief=relief,
        portal_body=(
            f"Grounds of second appeal under Section 19(3):\n{numbered(grounds)}\n"
            f"Relief sought: {relief}"
        ),
    )


def _warnings(
    document: NextDocument, case: Case, personal: PersonalRecord | None, portal: PortalResult | None
) -> list[str]:
    warnings: list[str] = []
    number = case.facts.grievance_registration_no or case.registration_no
    if document in {"cpgrams_appeal", "rti_on_grievance"} and not number:
        warnings.append("Add the grievance registration number before you file.")
    if personal is None:
        warnings.append("Add your name and address before you file.")
    if document == "rti_on_grievance":
        state = find_state(case.state) if case.government_level == "state" and case.state else None
        is_bpl = bool(personal and personal.is_bpl)
        if not fee_info(case.government_level, is_bpl=is_bpl, state=state).verified:
            warnings.append("Check the application fee with the authority before paying.")
    if portal is not None and portal.needs_pdf_attachment:
        warnings.append(
            f"The portal box holds {rules.PORTAL_TEXT_LIMIT} characters. The text was shortened; "
            "attach the full letter as a PDF (at most 1 MB)."
        )
    return warnings


def build_next_draft(  # noqa: PLR0913 - the case, the document, its wording and services
    uid: str,
    case: Case,
    document: NextDocument,
    *,
    reasons: list[str] | None = None,
    reply_summary: str | None = None,
    relief: str | None = None,
    repository: UserDataRepository,
    providers: Providers | None = None,
) -> Draft:
    """Write the next document up the ladder from the case's own dates and numbers."""
    if Stage(case.status) not in ALLOWED_STAGES[document]:
        msg = f"This draft does not fit a case that is {Stage(case.status).value}."
        raise InvalidTransitionError(msg)
    chosen = providers or get_providers()
    personal = _personal(uid, case, repository)
    cleaned = [reason.strip() for reason in reasons or [] if reason.strip()]

    if document == "cpgrams_appeal":
        built = _cpgrams_appeal(case, cleaned, relief)
    elif document == "rti_on_grievance":
        built = _rti_on_grievance(case, personal)
    elif document == "first_appeal":
        built = _first_appeal(case, cleaned, reply_summary, relief)
    else:
        built = _second_appeal(case, cleaned, reply_summary, relief)

    template = TEMPLATE[document]
    values = {
        **APPLICANT_TOKENS,
        "date": timezone.localdate().strftime("%d-%m-%Y"),
        "place": BLANK,
        "authority": case.authority or "The concerned office",
        "authority_address": BLANK,
        **built.values,
    }
    english = render(template, {key: values[key] for key in slots(template)})
    known = known_values(personal)
    if case.language == "en":
        native = english
    else:
        masked, vault = mask(english, known, {})
        native = restore(
            translate(masked, language_name(case.language), uid=uid, providers=chosen), vault
        )
    portal = portal_ready(built.portal_body) if document != "cpgrams_appeal" else None
    english_portal = portal.text if portal else built.portal_body
    return Draft(
        title=built.title,
        kind=KIND[document],
        english_portal=english_portal,
        english_full=fill_applicant(english, personal),
        native_full=fill_applicant(native, personal),
        portal_length=len(english_portal),
        needs_pdf_attachment=bool(portal and portal.needs_pdf_attachment),
        items=built.points,
        subject="",
        relief=built.relief,
        warnings=_warnings(document, case, personal, portal),
    )
