"""URL routes for the CallAssist AI API. Every route lives under ``/api/``."""

from __future__ import annotations

from django.urls import path

from core.views import HealthView

urlpatterns = [
    path("api/health/", HealthView.as_view(), name="health"),
]

handler404 = "core.views.not_found"
handler500 = "core.views.server_error"
