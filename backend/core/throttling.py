"""Rate limits: per IP address, per signed-in user, and a tighter one for AI calls.

Rates are read from ``settings.THROTTLE_RATES`` on every request rather than
when DRF is imported, so operators and tests can change them without a reload.
Counters live in Django's cache (one process on the free Render plan).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle

if TYPE_CHECKING:  # DRF imports these throttles while loading rest_framework.views
    from rest_framework.request import Request
    from rest_framework.views import APIView


class _Throttle(SimpleRateThrottle):
    def get_rate(self) -> str | None:
        if self.scope is None:  # pragma: no cover - every subclass sets a scope
            return None
        rate: str | None = settings.THROTTLE_RATES.get(self.scope)
        return rate


class IpThrottle(_Throttle):
    """Every request, keyed by client IP (``NUM_PROXIES`` decides which forwarded hop)."""

    scope = "ip"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        del view
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class UserThrottle(_Throttle):
    """Every signed-in request, keyed by Firebase uid."""

    scope = "user"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        del view
        uid = getattr(request.user, "uid", None)
        if not uid:
            return None
        return self.cache_format % {"scope": self.scope, "ident": uid}


class AiThrottle(UserThrottle):
    """Calls that reach an AI provider, keyed by uid (on top of the daily AI quota)."""

    scope = "ai"


#: For views that call an AI provider.
AI_THROTTLES: tuple[type[SimpleRateThrottle], ...] = (IpThrottle, UserThrottle, AiThrottle)
