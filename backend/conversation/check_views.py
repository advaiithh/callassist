"""Endpoints for replies from the government and the next draft up the ladder.

- ``POST /api/check-closure/``: a closure reply (pasted text or a photo) for a case.
- ``POST /api/check-rti-reply/``: a PIO's reply for a case; drafts a first appeal if needed.
- ``POST /api/cases/{id}/next-draft/``: the CPGRAMS appeal, the RTI on the grievance, or
  the first or second appeal, filled from the case's timeline.

Photos are read in memory and never stored (BUILD_PROMPT, Phase 7).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any

from django.utils import timezone
from django.utils.translation import gettext as _
from pydantic import BaseModel, ConfigDict, Field
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import BaseParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from ai.checks import read_letter
from ai.errors import AIError
from ai.images import MAX_IMAGE_BYTES, InvalidImageError, sniff_image
from ai.schemas import PointCheck
from cases.models import Case
from cases.repository import get_repository
from cases.services import CaseEventError, case_json
from cases.views import ActionNotAllowed, get_owned_case
from conversation.engine import Draft
from conversation.escalate import (
    NextDocument,
    build_next_draft,
    check_case_closure,
    check_case_reply,
)
from conversation.views import SESSION_ID_PATTERN, PayloadTooLarge, draft_json
from core.api import ai_error_to_api, current_uid, parse_body
from core.throttling import AI_THROTTLES
from core.timeutil import utc_now
from legal.escalation import InvalidTransitionError

#: Room for the multipart envelope around a full-size photo.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
MAX_REPLY_CHARACTERS = 20_000


class ReplyBody(BaseModel):
    """The form fields shared by both checks (the photo arrives as a file)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    case_id: str = Field(pattern=SESSION_ID_PATTERN)
    text: str = Field(default="", max_length=MAX_REPLY_CHARACTERS)
    #: The date on the reply (the closure date, or the date the PIO's reply was received).
    on: date | None = None


def _fields(request: Request, names: Sequence[str]) -> dict[str, Any]:
    return {
        name: request.data.get(name) for name in names if request.data.get(name) not in (None, "")
    }


def _reply_text(request: Request, body: ReplyBody, uid: str) -> tuple[str, str | None]:
    """The reply's text, and the text read from a photo when one was sent."""
    declared = int(request.META.get("CONTENT_LENGTH") or 0)
    if declared > MAX_IMAGE_BYTES + MULTIPART_OVERHEAD_BYTES:
        raise PayloadTooLarge(_("The photo is larger than 2 MB. Please send a smaller one."))
    upload = request.FILES.get("image")
    if upload is None:
        if not body.text:
            raise ValidationError({"detail": _("Paste the reply's text or add a photo of it.")})
        return body.text, None
    data = upload.read()
    try:
        mime_type = sniff_image(data)
    except InvalidImageError as exc:
        raise ValidationError({"detail": str(exc)}) from exc
    try:
        document = read_letter(data, mime_type, uid=uid)
    except AIError as exc:
        raise ai_error_to_api(exc) from exc
    read = document.text if document.readable else ""
    return read, read


def _points(checks: list[PointCheck]) -> list[dict[str, object]]:
    return [check.model_dump() for check in checks]


def _days_left(day: date | None) -> int | None:
    return (day - timezone.localdate()).days if day else None


class _CheckView(APIView):
    parser_classes: Sequence[type[BaseParser]] = (MultiPartParser, JSONParser)
    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    def _start(self, request: Request) -> tuple[str, Case, ReplyBody, str, str | None]:
        uid = current_uid(request)
        body = parse_body(ReplyBody, _fields(request, ("case_id", "text", "on")))
        case = get_owned_case(uid, body.case_id)
        text, read = _reply_text(request, body, uid)
        return uid, case, body, text, read


class CheckClosureView(_CheckView):
    """``POST /api/check-closure/``: is this closure reply a real fix, and what next?"""

    def post(self, request: Request) -> Response:
        """Label the reply (AI), decide the next step (rules), and record the check."""
        uid, case, body, text, read = self._start(request)
        try:
            result = check_case_closure(
                uid,
                case,
                text,
                closed_on=body.on,
                today=timezone.localdate(),
                now=utc_now(),
                repository=get_repository(),
            )
        except InvalidTransitionError as exc:
            raise ActionNotAllowed(str(exc)) from exc
        except CaseEventError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        decision = result.decision
        return Response(
            {
                "verdict": result.verdict.verdict,
                "explanation": result.explanation,
                "addresses_points": _points(result.verdict.addresses_points),
                "reasons": result.verdict.reasons,
                "ai_suggestion": result.verdict.recommended_next_step,
                "decision": {
                    "action": decision.primary.value if decision.primary else None,
                    "alternatives": [action.value for action in decision.alternatives],
                    "rule": decision.rule,
                    "last_day": decision.last_day.isoformat() if decision.last_day else None,
                    "days_left": _days_left(decision.last_day),
                    "verified": decision.verified,
                },
                "text_read": read,
                "case": case_json(result.case, timezone.localdate()),
            }
        )


class CheckRtiReplyView(_CheckView):
    """``POST /api/check-rti-reply/``: what is wrong with this reply, with an appeal ready."""

    def post(self, request: Request) -> Response:
        """Read the reply (AI), flag problems (rules), and draft a first appeal if advised."""
        uid, case, body, text, read = self._start(request)
        try:
            result = check_case_reply(
                uid,
                case,
                text,
                reply_on=body.on,
                today=timezone.localdate(),
                now=utc_now(),
                repository=get_repository(),
            )
        except InvalidTransitionError as exc:
            raise ActionNotAllowed(str(exc)) from exc
        except CaseEventError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        return Response(
            {
                "summary": result.assessment.summary,
                "refusal": result.assessment.refusal,
                "addresses_items": _points(result.assessment.addresses_items),
                "flags": [
                    {"code": flag.code, "ground": flag.ground, "section": flag.section}
                    for flag in result.review.flags
                ],
                "appeal_advised": result.review.appeal_advised,
                "first_appeal_last_day": (
                    result.first_appeal_last_day.isoformat()
                    if result.first_appeal_last_day
                    else None
                ),
                "days_left": _days_left(result.first_appeal_last_day),
                "draft": draft_json(result.draft) if result.draft else None,
                "text_read": read,
                "case": case_json(result.case, timezone.localdate()),
            }
        )


class NextDraftBody(BaseModel):
    """Body of ``POST /api/cases/{id}/next-draft/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    document: NextDocument
    reasons: list[Annotated[str, Field(max_length=600)]] = Field(
        default_factory=list, max_length=10
    )
    reply_summary: str | None = Field(default=None, max_length=600)
    relief: str | None = Field(default=None, max_length=600)


class NextDraftView(APIView):
    """``POST /api/cases/{id}/next-draft/``: the next document, from the case's timeline."""

    parser_classes: Sequence[type[BaseParser]] = (JSONParser,)
    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    def post(self, request: Request, case_id: str) -> Response:
        """Write the requested document in English and the case's language."""
        uid = current_uid(request)
        body = parse_body(NextDraftBody, request.data)
        case = get_owned_case(uid, case_id)
        try:
            draft: Draft = build_next_draft(
                uid,
                case,
                body.document,
                reasons=body.reasons,
                reply_summary=body.reply_summary,
                relief=body.relief,
                repository=get_repository(),
            )
        except InvalidTransitionError as exc:
            raise ActionNotAllowed(str(exc)) from exc
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        return Response({**draft_json(draft), "language": case.language})
