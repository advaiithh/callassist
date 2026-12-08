"""Firebase ID-token authentication for Django REST Framework.

Every request carries ``Authorization: Bearer <Firebase ID token>``. The token
is verified with firebase-admin, and the request's user becomes a light
``FirebaseUser``; there are no Django user rows.

``AUTH_MODE=fake`` swaps in ``FakeFirebaseVerifier``, which accepts
``Bearer test:<uid>``. It exists for tests and the offline demo; settings refuse
it whenever ``DJANGO_DEBUG`` is off (see ``core.env.ensure_safe_for_production``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Protocol

from django.conf import settings
from django.utils.translation import gettext as _
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

FAKE_TOKEN_PREFIX = "test:"  # noqa: S105 - a prefix, not a secret
_UID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}")


@dataclass(frozen=True)
class FirebaseUser:
    """The signed-in caller. ``is_authenticated`` satisfies DRF's ``IsAuthenticated``."""

    uid: str
    sign_in_provider: str = "unknown"
    is_authenticated: bool = True

    @property
    def is_guest(self) -> bool:
        """True for Firebase anonymous ("draft without an account") sessions."""
        return self.sign_in_provider == "anonymous"


class InvalidTokenError(Exception):
    """The bearer token is missing, malformed, expired or not ours."""


class TokenVerifier(Protocol):
    """Turns a bearer token into a ``FirebaseUser`` or raises ``InvalidTokenError``."""

    def verify(self, token: str) -> FirebaseUser:
        """Verify ``token`` and return the user it belongs to."""
        ...


class FakeFirebaseVerifier:
    """Test/demo verifier: ``test:<uid>`` signs in as ``<uid>``. Never used in production."""

    def verify(self, token: str) -> FirebaseUser:
        """Accept ``test:<uid>`` where uid is 1-128 URL-safe characters."""
        if not token.startswith(FAKE_TOKEN_PREFIX):
            raise InvalidTokenError
        uid = token.removeprefix(FAKE_TOKEN_PREFIX)
        if not _UID_PATTERN.fullmatch(uid):
            raise InvalidTokenError
        provider = "anonymous" if uid.startswith("guest-") else "fake"
        return FirebaseUser(uid=uid, sign_in_provider=provider)


class FirebaseTokenVerifier:
    """Verifies real Firebase ID tokens (signature, expiry, audience) with firebase-admin."""

    def verify(self, token: str) -> FirebaseUser:
        """Verify a Firebase ID token; any failure becomes ``InvalidTokenError``."""
        from firebase_admin import auth  # noqa: PLC0415 - heavy import, real mode only
        from firebase_admin.exceptions import FirebaseError  # noqa: PLC0415

        from core.firebase import get_firebase_app  # noqa: PLC0415

        try:
            decoded: dict[str, Any] = auth.verify_id_token(
                token, app=get_firebase_app(), clock_skew_seconds=10
            )
        except (ValueError, FirebaseError) as exc:
            raise InvalidTokenError from exc
        uid = decoded.get("uid")
        if not isinstance(uid, str) or not uid:
            raise InvalidTokenError
        firebase_claims = decoded.get("firebase") or {}
        provider = str(firebase_claims.get("sign_in_provider", "unknown"))
        return FirebaseUser(uid=uid, sign_in_provider=provider)


def get_verifier() -> TokenVerifier:
    """Return the verifier for the configured ``AUTH_MODE``."""
    if settings.AUTH_MODE == "fake":
        return FakeFirebaseVerifier()
    return FirebaseTokenVerifier()


class FirebaseAuthentication(BaseAuthentication):
    """DRF authentication class: ``Authorization: Bearer <token>``."""

    def authenticate(self, request: Request) -> tuple[FirebaseUser, None] | None:
        """Return ``(user, None)``; ``None`` when no bearer header is present."""
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:  # noqa: PLR2004 - "Bearer" plus exactly one token
            raise AuthenticationFailed(_("The sign-in token is malformed."))
        try:
            token = parts[1].decode("ascii")
            user = get_verifier().verify(token)
        except (UnicodeDecodeError, InvalidTokenError) as exc:
            raise AuthenticationFailed(
                _("Your sign-in has expired. Please sign in again.")
            ) from exc
        return (user, None)

    def authenticate_header(self, request: Request) -> str:  # noqa: ARG002 - DRF signature
        """Make unauthenticated requests answer 401 (with this challenge), not 403."""
        return 'Bearer realm="api"'
