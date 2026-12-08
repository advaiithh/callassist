"""Case routes."""

from __future__ import annotations

from django.urls import path, re_path

from cases.views import CaseDetailView, CaseListView

urlpatterns = [
    path("api/cases/", CaseListView.as_view(), name="case-list"),
    re_path(
        r"^api/cases/(?P<case_id>[0-9a-f]{32})/$", CaseDetailView.as_view(), name="case-detail"
    ),
]
