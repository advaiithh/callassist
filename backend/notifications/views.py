"""``POST /api/cron/reminders/``: the daily job, called by GitHub Actions.

It sends today's deadline reminders, then deletes conversations (and their
vaults) unused for ``SESSION_RETENTION_DAYS``.

Protected by the ``X-Cron-Secret`` header (compared in constant time). With
no ``CRON_SECRET`` configured the endpoint refuses every call. Calling it
also wakes a sleeping Render instance before the morning's first citizen.
"""

from __future__ import annotations

import hmac
import logging
from collections.abc import Sequence
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.repository import get_repository
from core.timeutil import utc_now
from notifications.jobs import run_reminders

logger = logging.getLogger("callassist.retention")


def _send(subject: str, body: str, to_address: str) -> None:
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to_address], fail_silently=False)


class RemindersCronView(APIView):
    """Run the reminder job once."""

    authentication_classes: Sequence[type] = ()
    permission_classes: Sequence[type[BasePermission]] = (AllowAny,)

    def post(self, request: Request) -> Response:
        """Check the secret, then send today's reminders."""
        expected = settings.CRON_SECRET
        given = request.headers.get("X-Cron-Secret", "")
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            raise PermissionDenied
        repository = get_repository()
        run = run_reminders(
            repository, today=timezone.localdate(), app_url=settings.APP_URL, send=_send
        )
        cutoff = utc_now() - timedelta(days=settings.SESSION_RETENTION_DAYS)
        purged = repository.purge_sessions(cutoff)
        logger.info("retention sessions_purged=%d", purged)
        return Response(
            {
                "date": timezone.localdate().isoformat(),
                "cases_checked": run.cases_checked,
                "sent": run.sent,
                "no_email": run.no_email,
                "failed": run.failed,
                "sessions_purged": purged,
            }
        )
