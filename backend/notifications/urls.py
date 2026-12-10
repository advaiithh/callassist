"""Reminder routes."""

from __future__ import annotations

from django.urls import path

from notifications.views import RemindersCronView

urlpatterns = [
    path("api/cron/reminders/", RemindersCronView.as_view(), name="cron-reminders"),
]
