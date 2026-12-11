"""Typed helpers for reading configuration from environment variables.

Settings are read once, at startup. Every helper fails fast with
``ImproperlyConfigured`` and a message naming the variable, so a bad deploy
stops at boot instead of misbehaving at request time.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from django.core.exceptions import ImproperlyConfigured

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})

#: Values of DJANGO_SECRET_KEY that mean "not configured".
PLACEHOLDER_SECRET_KEYS = frozenset({"", "change-me"})

#: Signing key used only when DEBUG is on and no real key is configured.
DEV_SECRET_KEY = "django-insecure-local-development-only"  # noqa: S105 - deliberate dev-only key


def env_str(name: str, default: str = "") -> str:
    """Return the variable with surrounding whitespace removed, or ``default``."""
    return os.environ.get(name, default).strip()


def env_bool(name: str, *, default: bool) -> bool:
    """Parse ``1/0``, ``true/false``, ``yes/no`` or ``on/off`` (any case).

    Unset or blank values return ``default``; anything else is a configuration error.
    """
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE_VALUES:
        return True
    if raw in _FALSE_VALUES:
        return False
    msg = f"{name} must be one of 1/0, true/false, yes/no or on/off (got {raw!r})."
    raise ImproperlyConfigured(msg)


def env_int(name: str, *, default: int, minimum: int | None = None) -> int:
    """Parse a whole number; blank means ``default``. Values below ``minimum`` are refused."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        msg = f"{name} must be a whole number (got {raw!r})."
        raise ImproperlyConfigured(msg) from None
    if minimum is not None and value < minimum:
        msg = f"{name} must be at least {minimum} (got {value})."
        raise ImproperlyConfigured(msg)
    return value


def env_list(name: str, default: Sequence[str] = ()) -> list[str]:
    """Parse a comma-separated list, trimming items and dropping empty ones.

    An unset variable returns a copy of ``default``; a variable set to an empty
    string returns an empty list (an explicit "none").
    """
    raw = os.environ.get(name)
    if raw is None:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_choice(name: str, choices: Sequence[str], *, default: str) -> str:
    """Return the lower-cased value if it is one of ``choices``; blank means ``default``."""
    value = env_str(name).lower() or default
    if value not in choices:
        allowed = ", ".join(choices)
        msg = f"{name} must be one of: {allowed} (got {value!r})."
        raise ImproperlyConfigured(msg)
    return value


def ensure_safe_for_production(*, debug: bool, auth_mode: str, data_backend: str) -> None:
    """Refuse demo-only modes outside DEBUG.

    ``AUTH_MODE=fake`` accepts unsigned ``test:<uid>`` tokens and
    ``DATA_BACKEND=memory`` loses every case on restart; neither may run in
    production.
    """
    if debug:
        return
    if auth_mode == "fake":
        msg = "AUTH_MODE=fake is for tests and local demos only; it is refused when DEBUG is off."
        raise ImproperlyConfigured(msg)
    if data_backend == "memory":
        msg = "DATA_BACKEND=memory loses data on restart; it is refused when DEBUG is off."
        raise ImproperlyConfigured(msg)


def resolve_secret_key(raw: str, *, debug: bool) -> str:
    """Return the signing key, refusing placeholder values outside DEBUG."""
    if raw not in PLACEHOLDER_SECRET_KEYS:
        return raw
    if debug:
        return DEV_SECRET_KEY
    msg = "DJANGO_SECRET_KEY must be set to a long random value when DJANGO_DEBUG is off."
    raise ImproperlyConfigured(msg)


def check_allowed_hosts(hosts: Sequence[str], *, debug: bool) -> None:
    """Refuse the ``*`` wildcard outside development: the API would answer for any domain."""
    if not debug and "*" in hosts:
        msg = "ALLOWED_HOSTS must name the API's hosts in production, not '*'."
        raise ImproperlyConfigured(msg)


def check_cors_origins(origins: Sequence[str], *, debug: bool) -> None:
    """Refuse a wildcard or plain-HTTP origin outside development."""
    if debug:
        return
    for origin in origins:
        if origin == "*" or not origin.startswith("https://"):
            msg = f"CORS_ALLOWED_ORIGINS must list https:// origins in production, not {origin!r}."
            raise ImproperlyConfigured(msg)
