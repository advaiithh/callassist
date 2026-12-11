"""Voice endpoints: transcribe a recording, read text aloud, list languages."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from django.conf import settings
from django.http import HttpResponse
from django.utils.translation import gettext as _
from pydantic import BaseModel, ConfigDict, Field
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import BaseParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from ai.audio import InvalidAudioError, validate_wav
from ai.errors import AIError
from ai.speech import transcribe
from ai.tts import MAX_SPEAK_CHARACTERS, speak
from cases.repository import get_repository
from conversation.engine import (
    ConversationError,
    Draft,
    DraftEdit,
    LocalComplaint,
    analyze,
    draft,
)
from core.api import ai_error_to_api, current_uid, parse_body
from core.throttling import AI_THROTTLES
from legal.data import find_language, load_languages
from legal.router import Route

SESSION_ID_PATTERN = r"^[0-9a-f]{32}$"

#: Room for the multipart envelope around a full-length recording.
MULTIPART_OVERHEAD_BYTES = 64 * 1024


class PayloadTooLarge(APIException):
    """413: the upload is bigger than allowed."""

    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_code = "payload_too_large"


def _require_language(code: object) -> str:
    if not isinstance(code, str) or find_language(code) is None:
        raise ValidationError({"detail": _("Please choose a supported language.")})
    return code


class TranscribeView(APIView):
    """``POST /api/transcribe/``: multipart ``audio`` (16 kHz WAV) and ``language``."""

    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    parser_classes: Sequence[type[BaseParser]] = (MultiPartParser,)

    def post(self, request: Request) -> Response:
        """Validate the WAV, transcribe it, and return the transcript and its English."""
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
        if declared > settings.MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD_BYTES:
            raise PayloadTooLarge(_("The recording is too large. Please keep it under a minute."))
        uid = current_uid(request)
        language = _require_language(request.data.get("language"))
        upload = request.FILES.get("audio")
        if upload is None:
            raise ValidationError({"detail": _("No recording was received. Please try again.")})
        data = upload.read()
        try:
            validate_wav(
                data,
                max_seconds=settings.MAX_AUDIO_SECONDS,
                max_bytes=settings.MAX_UPLOAD_BYTES,
            )
        except InvalidAudioError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        try:
            result = transcribe(data, language, uid=uid)
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        return Response(
            {
                "transcript": result.transcript,
                "english": result.english,
                "language": result.language,
                "provider": result.provider,
            }
        )


class SpeakBody(BaseModel):
    """Body of ``POST /api/speak/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=MAX_SPEAK_CHARACTERS)
    language: str


class SpeakView(APIView):
    """``POST /api/speak/``: WAV audio, or ``{"fallback": "browser"}``."""

    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    parser_classes: Sequence[type[BaseParser]] = (JSONParser,)

    def post(self, request: Request) -> Response | HttpResponse:
        """Read ``text`` aloud in ``language``."""
        uid = current_uid(request)
        body = parse_body(SpeakBody, request.data)
        language = _require_language(body.language)
        try:
            result = speak(body.text, language, uid=uid)
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        if result.audio is None:
            return Response({"fallback": result.fallback})
        response = HttpResponse(result.audio, content_type="audio/wav")
        response["Cache-Control"] = "no-store"
        return response


class LanguagesView(APIView):
    """``GET /api/languages/``: what the language picker offers. Public."""

    authentication_classes: Sequence[type] = ()
    permission_classes: Sequence[type[BasePermission]] = (AllowAny,)

    def get(self, request: Request) -> Response:  # noqa: ARG002 - DRF signature
        """Each language and whether voice input and output are available."""
        fake = settings.AI_MODE == "fake"
        languages = [
            {
                "code": language.code,
                "name": language.name,
                "native_name": language.native_name,
                "script": language.script,
                "direction": language.direction,
                "noto_font": language.noto_font,
                # In fake mode every language "hears" its scripted transcript.
                "voice_input": fake or language.gemini_asr_tested,
                "voice_output": language.gemini_tts_supported,
            }
            for language in load_languages()
        ]
        return Response({"languages": languages})


def draft_json(item: Draft) -> dict[str, object]:
    """One finished document, as every drafting endpoint returns it."""
    return {
        "title": item.title,
        "kind": item.kind,
        "english_portal": item.english_portal,
        "english_full": item.english_full,
        "native_full": item.native_full,
        "portal_length": item.portal_length,
        "needs_pdf_attachment": item.needs_pdf_attachment,
        "items": item.items,
        "subject": item.subject,
        "relief": item.relief,
        "warnings": item.warnings,
    }


def local_json(local: LocalComplaint | None) -> dict[str, object] | None:
    """The local office for one-tap sending, with every channel and its sources."""
    if local is None:
        return None
    office: dict[str, object] | None = None
    if local.match is not None:
        found = local.match.office
        office = {
            "id": found.id,
            "name": found.name,
            "matched_by": local.match.matched_by,
            "area": {"kind": found.area.kind, "state": found.area.state},
            "channels": [channel.model_dump() for channel in found.channels],
            "sources": [str(url) for url in found.sources],
            "source_kind": found.source_kind,
            "verified": found.verified,
        }
    return {"service": local.service, "office": office}


def _route_json(chosen: Route) -> dict[str, object]:
    return {
        "channel": chosen.channel.value,
        "reason": chosen.reason,
        "portal_url": chosen.portal_url,
        "body": chosen.body,
        "confident": chosen.confident,
    }


class AnalyzeBody(BaseModel):
    """Body of ``POST /api/analyze/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=5000)
    language: str
    english: str | None = Field(default=None, max_length=5000)
    session_id: str | None = Field(default=None, pattern=SESSION_ID_PATTERN)


class AnalyzeView(APIView):
    """``POST /api/analyze/``: one conversation turn."""

    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    parser_classes: Sequence[type[BaseParser]] = (JSONParser,)

    def post(self, request: Request) -> Response:
        """Redact, extract, route, and ask at most one follow-up question."""
        uid = current_uid(request)
        body = parse_body(AnalyzeBody, request.data)
        language = _require_language(body.language)
        try:
            result = analyze(
                uid,
                body.text,
                language,
                session_id=body.session_id,
                english=body.english,
                repository=get_repository(),
            )
        except ConversationError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        question = result.next_question
        return Response(
            {
                "session": {
                    "id": result.session.id,
                    "state": result.session.state,
                    "follow_ups": result.session.follow_ups,
                },
                "extraction": result.extraction.model_dump(),
                "channel": _route_json(result.route),
                "next_question": (
                    {"field": question.field, "text_en": question.text_en, "text": question.text}
                    if question
                    else None
                ),
                "excluded": result.excluded,
            }
        )


class DraftEditBody(BaseModel):
    """The citizen's wording for one draft (Review screen)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    items: list[Annotated[str, Field(max_length=500)]] = Field(min_length=1, max_length=20)
    subject: str = Field(default="", max_length=200)
    relief: str = Field(default="", max_length=600)


class DraftBody(BaseModel):
    """Body of ``POST /api/draft/``."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    personal_ref: str | None = Field(default=None, pattern=SESSION_ID_PATTERN)
    authority: str | None = Field(default=None, max_length=200)
    edits: list[DraftEditBody] | None = Field(default=None, min_length=1, max_length=5)


class DraftView(APIView):
    """``POST /api/draft/``: the final documents for a confirmed conversation."""

    throttle_classes: Sequence[type[BaseThrottle]] = AI_THROTTLES

    parser_classes: Sequence[type[BaseParser]] = (JSONParser,)

    def post(self, request: Request) -> Response:
        """Write every draft (one per RTI subject) in English and the citizen's language."""
        uid = current_uid(request)
        body = parse_body(DraftBody, request.data)
        try:
            result = draft(
                uid,
                body.session_id,
                personal_ref=body.personal_ref,
                authority=body.authority,
                edits=(
                    [
                        DraftEdit(items=edit.items, subject=edit.subject, relief=edit.relief)
                        for edit in body.edits
                    ]
                    if body.edits is not None
                    else None
                ),
                repository=get_repository(),
            )
        except ConversationError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except AIError as exc:
            raise ai_error_to_api(exc) from exc
        return Response(
            {
                "drafts": [draft_json(item) for item in result.drafts],
                "channel": _route_json(result.route),
                "deep_link": result.route.portal_url,
                "authority": result.authority,
                "language": result.language,
                "local": local_json(result.local),
            }
        )
