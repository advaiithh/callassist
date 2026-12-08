"""Conversation routes: voice, analyze and draft."""

from __future__ import annotations

from django.urls import path

from conversation.views import AnalyzeView, DraftView, LanguagesView, SpeakView, TranscribeView

urlpatterns = [
    path("api/transcribe/", TranscribeView.as_view(), name="transcribe"),
    path("api/speak/", SpeakView.as_view(), name="speak"),
    path("api/languages/", LanguagesView.as_view(), name="languages"),
    path("api/analyze/", AnalyzeView.as_view(), name="analyze"),
    path("api/draft/", DraftView.as_view(), name="draft"),
]
