"""Guard-rail tests for security-relevant settings."""

from __future__ import annotations

from django.conf import settings


def test_tests_always_run_in_fake_ai_mode() -> None:
    assert settings.AI_MODE == "fake"


def test_api_is_deny_by_default() -> None:
    """Every new view needs auth unless it opts out explicitly (as /api/health/ does)."""
    permissions = settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]

    assert permissions == ["rest_framework.permissions.IsAuthenticated"]


def test_api_speaks_json_only() -> None:
    renderers = settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"]

    assert renderers == ["rest_framework.renderers.JSONRenderer"]


def test_no_sql_database_is_configured() -> None:
    """Data lives in Firestore; Django falls back to its no-op "dummy" backend."""
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.dummy"


def test_wsgi_application_loads() -> None:
    from core.wsgi import application  # noqa: PLC0415 - import is the thing under test

    assert callable(application)
