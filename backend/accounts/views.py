"""Account endpoints: consent, personal details and "delete my data"."""

from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.consent import CURRENT_NOTICE_VERSION, ConsentIn
from accounts.personal import PersonalDetails
from ai.usage import get_usage_store
from cases.repository import get_repository
from core.api import current_uid, parse_body


class ConsentView(APIView):
    """``POST`` records consent; ``GET`` returns the latest one and the current notice version."""

    def get(self, request: Request) -> Response:
        """Return ``{"current_version": ..., "latest": <record or null>}``."""
        latest = get_repository().latest_consent(current_uid(request))
        return Response(
            {
                "current_version": CURRENT_NOTICE_VERSION,
                "latest": latest.model_dump(mode="json") if latest else None,
            }
        )

    def post(self, request: Request) -> Response:
        """Record that the user accepted a notice version in a language."""
        consent = parse_body(ConsentIn, request.data)
        record = get_repository().add_consent(current_uid(request), consent)
        return Response(record.model_dump(mode="json"), status=status.HTTP_201_CREATED)


class MeView(APIView):
    """``DELETE /api/me/`` erases everything stored for the user."""

    def delete(self, request: Request) -> Response:
        """Delete cases, personal details, consents and AI usage counts."""
        uid = current_uid(request)
        get_repository().delete_user(uid)
        get_usage_store().delete_user(uid)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonalListView(APIView):
    """``POST`` stores a new set of personal details."""

    def post(self, request: Request) -> Response:
        """Create a personal-details document and return it with its id."""
        details = parse_body(PersonalDetails, request.data)
        record = get_repository().save_personal(current_uid(request), details)
        return Response(record.model_dump(mode="json"), status=status.HTTP_201_CREATED)


class PersonalDetailView(APIView):
    """Read or replace one personal-details document."""

    def get(self, request: Request, doc_id: str) -> Response:
        """Return the document."""
        record = get_repository().get_personal(current_uid(request), doc_id)
        if record is None:
            raise NotFound(_("We could not find those details."))
        return Response(record.model_dump(mode="json"))

    def put(self, request: Request, doc_id: str) -> Response:
        """Replace the document's contents."""
        uid = current_uid(request)
        details = parse_body(PersonalDetails, request.data)
        repository = get_repository()
        if repository.get_personal(uid, doc_id) is None:
            raise NotFound(_("We could not find those details."))
        record = repository.save_personal(uid, details, doc_id=doc_id)
        return Response(record.model_dump(mode="json"))
