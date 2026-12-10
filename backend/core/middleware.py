"""Request limits and response headers for the API.

- ``RequestSizeLimitMiddleware`` refuses a body declared larger than its limit
  before Django reads it (413, JSON): ``MAX_REQUEST_BYTES`` for multipart
  uploads (a recording or a photo), ``DATA_UPLOAD_MAX_MEMORY_SIZE`` for the rest.
- ``ApiSecurityHeadersMiddleware`` marks API responses as never cacheable
  (they can carry personal data), forbids rendering them as documents, and
  switches off browser features the API never needs.
"""

from __future__ import annotations

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

Handler = Callable[[HttpRequest], HttpResponse]

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


class RequestSizeLimitMiddleware:
    """413 for bodies over the limit for their content type (declared ``Content-Length``)."""

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        try:
            declared = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            return JsonResponse({"detail": "Invalid Content-Length."}, status=400)
        multipart = request.META.get("CONTENT_TYPE", "").startswith("multipart/")
        limit = settings.MAX_REQUEST_BYTES if multipart else settings.DATA_UPLOAD_MAX_MEMORY_SIZE
        if declared > limit:
            return JsonResponse(
                {"detail": "The request is too large. Please send less at a time."}, status=413
            )
        return self.get_response(request)


class ApiSecurityHeadersMiddleware:
    """Security headers for every ``/api/`` response."""

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
            response.setdefault("Content-Security-Policy", API_CSP)
            response.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
