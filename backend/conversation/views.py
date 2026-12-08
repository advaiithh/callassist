"""Voice endpoints: transcribe a recording, read text aloud, list languages."""

from __future__ import annotations

from collections.abc import Sequence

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
from rest_framework.views import APIView

from ai.audio import InvalidAudioError, validate_wav
from ai.errors import AIError
from ai.speech import transcribe
from ai.tts import MAX_SPEAK_CHARACTERS, speak
from core.api import ai_error_to_api, current_uid, parse_body
from legal.data import find_language, load_languages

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
