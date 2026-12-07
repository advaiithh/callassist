"""Project-level views: the health probe and JSON error handlers."""

from __future__ import annotations

from collections.abc import Sequence

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from core.version import get_version


class HealthView(APIView):
    """Report that the API is up, which AI mode it runs in, and its build version.

    Public on purpose: Render's health check, CI and the frontend's
    cold-start screen all call it without a token.
    """

    authentication_classes: Sequence[type[BaseAuthentication]] = ()
    permission_classes: Sequence[type[BasePermission]] = (AllowAny,)
    throttle_classes: Sequence[type[BaseThrottle]] = ()

    def get(self, request: Request) -> Response:  # noqa: ARG002 - DRF signature
        """Return ``{"status": "ok", "ai_mode": ..., "version": ...}``."""
        payload = {"status": "ok", "ai_mode": settings.AI_MODE, "version": get_version()}
        return Response(payload, headers={"Cache-Control": "no-store"})


def not_found(request: HttpRequest, exception: Exception) -> JsonResponse:  # noqa: ARG001
    """Answer unknown URLs with JSON instead of Django's HTML page."""
    return JsonResponse({"detail": _("Not found.")}, status=404)


def server_error(request: HttpRequest) -> JsonResponse:  # noqa: ARG001
    """Answer unhandled errors with a plain-language JSON message."""
    message = _("Something went wrong on our side. Please try again in a minute.")
    return JsonResponse({"detail": message}, status=500)
