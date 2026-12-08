"""Conversation routes (voice now; analyze and draft in Phase 5)."""

from __future__ import annotations

from django.urls import path

from conversation.views import LanguagesView, SpeakView, TranscribeView

urlpatterns = [
    path("api/transcribe/", TranscribeView.as_view(), name="transcribe"),
    path("api/speak/", SpeakView.as_view(), name="speak"),
    path("api/languages/", LanguagesView.as_view(), name="languages"),
]
