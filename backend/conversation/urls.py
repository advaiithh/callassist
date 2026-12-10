"""Conversation routes: voice, analyze and draft, replies and the next draft."""

from __future__ import annotations

from django.urls import path, re_path

from conversation.check_views import CheckClosureView, CheckRtiReplyView, NextDraftView
from conversation.views import AnalyzeView, DraftView, LanguagesView, SpeakView, TranscribeView

urlpatterns = [
    path("api/transcribe/", TranscribeView.as_view(), name="transcribe"),
    path("api/speak/", SpeakView.as_view(), name="speak"),
    path("api/languages/", LanguagesView.as_view(), name="languages"),
    path("api/analyze/", AnalyzeView.as_view(), name="analyze"),
    path("api/draft/", DraftView.as_view(), name="draft"),
    path("api/check-closure/", CheckClosureView.as_view(), name="check-closure"),
    path("api/check-rti-reply/", CheckRtiReplyView.as_view(), name="check-rti-reply"),
    re_path(
        r"^api/cases/(?P<case_id>[0-9a-f]{32})/next-draft/$",
        NextDraftView.as_view(),
        name="case-next-draft",
    ),
]
