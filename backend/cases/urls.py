"""Case routes."""

from __future__ import annotations

from django.urls import path, re_path

from cases.views import CaseDetailView, CaseEventsView, CaseListView

_CASE = r"^api/cases/(?P<case_id>[0-9a-f]{32})"

urlpatterns = [
    path("api/cases/", CaseListView.as_view(), name="case-list"),
    re_path(rf"{_CASE}/$", CaseDetailView.as_view(), name="case-detail"),
    re_path(rf"{_CASE}/events/$", CaseEventsView.as_view(), name="case-events"),
]
