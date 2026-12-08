"""REST endpoints for cases. Every query is scoped to the signed-in user's uid."""

from __future__ import annotations

from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.models import Case, CaseCreate, CaseUpdate, apply_update
from cases.repository import get_repository
from cases.services import CaseEventCreate, CaseEventError, case_json, record_event
from core.api import current_uid, parse_body
from core.timeutil import utc_now
from legal.escalation import InvalidTransitionError


class ActionNotAllowed(APIException):
    """409: the action does not fit the case's current stage."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "action_not_allowed"


def _get_owned_case(uid: str, case_id: str) -> Case:
    """Load a case owned by ``uid``. Another user's case is a plain 404, never a 403."""
    case = get_repository().get_case(uid, case_id)
    if case is None:
        raise NotFound(_("We could not find that case."))
    return case


def _json(case: Case) -> dict[str, object]:
    return case_json(case, timezone.localdate())


class CaseListView(APIView):
    """``GET`` lists the user's cases (newest first); ``POST`` creates a draft case."""

    def get(self, request: Request) -> Response:
        """List cases."""
        cases = get_repository().list_cases(current_uid(request))
        return Response({"cases": [_json(case) for case in cases]})

    def post(self, request: Request) -> Response:
        """Create a draft case."""
        data = parse_body(CaseCreate, request.data)
        case = get_repository().create_case(current_uid(request), data)
        return Response(_json(case), status=status.HTTP_201_CREATED)


class CaseDetailView(APIView):
    """Read, update or delete one case."""

    def get(self, request: Request, case_id: str) -> Response:
        """Return one case."""
        return Response(_json(_get_owned_case(current_uid(request), case_id)))

    def patch(self, request: Request, case_id: str) -> Response:
        """Change the editable fields of a case."""
        uid = current_uid(request)
        changes = parse_body(CaseUpdate, request.data)
        case = _get_owned_case(uid, case_id)
        updated = apply_update(case, changes, utc_now())
        get_repository().save_case(updated)
        return Response(_json(updated))

    def delete(self, request: Request, case_id: str) -> Response:
        """Delete a case."""
        if not get_repository().delete_case(current_uid(request), case_id):
            raise NotFound(_("We could not find that case."))
        return Response(status=status.HTTP_204_NO_CONTENT)


class CaseEventsView(APIView):
    """``POST /api/cases/{id}/events/``: record that something happened."""

    def post(self, request: Request, case_id: str) -> Response:
        """Move the case up the ladder or record a date, then recompute its deadlines."""
        uid = current_uid(request)
        event = parse_body(CaseEventCreate, request.data)
        case = _get_owned_case(uid, case_id)
        try:
            updated = record_event(case, event, now=utc_now(), today=timezone.localdate())
        except InvalidTransitionError as exc:
            raise ActionNotAllowed(str(exc)) from exc
        except CaseEventError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        get_repository().save_case(updated)
        return Response(_json(updated), status=status.HTTP_201_CREATED)
