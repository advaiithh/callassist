"""URL routes for the CallAssist AI API. Every route lives under ``/api/``."""

from __future__ import annotations

from django.urls import include, path

from core.views import HealthView

urlpatterns = [
    path("api/health/", HealthView.as_view(), name="health"),
    path("", include("accounts.urls")),
    path("", include("cases.urls")),
    path("", include("conversation.urls")),
    path("", include("notifications.urls")),
]

handler404 = "core.views.not_found"
handler500 = "core.views.server_error"
