"""Account routes."""

from __future__ import annotations

from django.urls import path, re_path

from accounts.views import ConsentView, MeView, PersonalDetailView, PersonalListView

urlpatterns = [
    path("api/consent/", ConsentView.as_view(), name="consent"),
    path("api/me/", MeView.as_view(), name="me"),
    path("api/me/personal/", PersonalListView.as_view(), name="personal-list"),
    re_path(
        r"^api/me/personal/(?P<doc_id>[0-9a-f]{32})/$",
        PersonalDetailView.as_view(),
        name="personal-detail",
    ),
]
