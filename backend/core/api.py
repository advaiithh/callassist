"""Helpers shared by every DRF view: Pydantic request parsing and the caller's uid."""

from __future__ import annotations

from django.utils.translation import gettext as _
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.exceptions import APIException, NotAuthenticated, Throttled, ValidationError
from rest_framework.request import Request

from ai.errors import (
    SAFE_MESSAGE,
    AIConfigurationError,
    AIDisabledError,
    AIError,
    UsageLimitError,
)


class AIUnavailable(APIException):
    """503: the AI could not help right now (outage, kill switch, bad output)."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "ai_unavailable"


def ai_error_to_api(error: AIError) -> APIException:
    """Map an AI-layer error to a plain-language API error."""
    if isinstance(error, UsageLimitError):
        return Throttled(detail=str(error))
    if isinstance(error, AIDisabledError):
        return AIUnavailable(detail=str(error))
    if isinstance(error, AIConfigurationError):
        return AIUnavailable(detail=_("AI help is not set up on this server yet."))
    return AIUnavailable(detail=_(SAFE_MESSAGE))


def parse_body[ModelT: BaseModel](model: type[ModelT], data: object) -> ModelT:
    """Validate a request body with a Pydantic model, or raise a 400 with field errors.

    The response looks like ``{"detail": "...", "errors": [{"field": ..., "message": ...}]}``
    so the frontend can highlight each problem next to its field.
    """
    try:
        return model.model_validate(data)
    except PydanticValidationError as exc:
        errors = [
            {
                "field": ".".join(str(part) for part in error["loc"]) or "body",
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        detail = _("Some details are missing or not valid.")
        raise ValidationError({"detail": detail, "errors": errors}) from exc


def current_uid(request: Request) -> str:
    """Return the signed-in user's Firebase uid, or raise 401."""
    uid = getattr(request.user, "uid", None)
    if not isinstance(uid, str) or not uid:
        raise NotAuthenticated
    return uid
