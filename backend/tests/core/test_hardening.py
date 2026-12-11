"""Phase 10 hardening: rate limits, size limits, headers, CORS, HTTPS, logs, hosting CSP."""

from __future__ import annotations

import io
import json
import logging
import logging.config
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from rest_framework.test import APIClient

from core.env import check_allowed_hosts, check_cors_origins
from core.logfilter import RedactPersonalData

REPO = Path(__file__).resolve().parents[3]
BACKEND = REPO / "backend"


@pytest.fixture
def rates(settings: Any) -> Iterator[dict[str, str]]:
    """Small limits for one test; the counters start empty."""
    cache.clear()
    settings.THROTTLE_RATES = {"ip": "1000/min", "user": "1000/min", "ai": "1000/min"}
    yield settings.THROTTLE_RATES
    cache.clear()


class TestThrottling:
    def test_per_ip(self, anonymous: APIClient, rates: dict[str, str]) -> None:
        rates["ip"] = "3/min"

        codes = [anonymous.get("/api/languages/").status_code for _ in range(4)]

        assert codes == [200, 200, 200, 429]
        assert int(anonymous.get("/api/languages/")["Retry-After"]) > 0

    def test_health_is_never_throttled(self, anonymous: APIClient, rates: dict[str, str]) -> None:
        # Render's health checks and the app's "server is starting" screen poll it.
        rates["ip"] = "1/min"

        assert [anonymous.get("/api/health/").status_code for _ in range(3)] == [200, 200, 200]

    def test_per_user_and_independent_of_other_users(
        self, alice: APIClient, bob: APIClient, rates: dict[str, str]
    ) -> None:
        rates["user"] = "2/min"

        alice_codes = [alice.get("/api/cases/").status_code for _ in range(3)]

        assert alice_codes == [200, 200, 429]
        assert bob.get("/api/cases/").status_code == 200

    def test_ai_calls_have_a_tighter_limit(self, alice: APIClient, rates: dict[str, str]) -> None:
        rates["ai"] = "1/min"
        body = {"text": "My pension stopped", "language": "en"}

        first = alice.post("/api/analyze/", body, format="json")
        second = alice.post("/api/analyze/", body, format="json")

        assert (first.status_code, second.status_code) == (200, 429)
        assert alice.get("/api/cases/").status_code == 200  # other calls still work

    def test_anonymous_requests_are_not_counted_per_user(
        self, anonymous: APIClient, rates: dict[str, str]
    ) -> None:
        rates["user"] = "1/min"

        assert [anonymous.get("/api/languages/").status_code for _ in range(3)] == [200, 200, 200]


class TestSizeLimits:
    def test_json_over_one_megabyte_is_413(self, alice: APIClient) -> None:
        body = json.dumps({"text": "x" * (1024 * 1024)})

        response = alice.post("/api/analyze/", body, content_type="application/json")

        assert response.status_code == 413
        assert response.json()["detail"].startswith("The request is too large")

    def test_uploads_get_the_larger_limit(self, alice: APIClient, settings: Any) -> None:
        settings.MAX_REQUEST_BYTES = 1000
        too_big = "x" * 2000

        response = alice.generic(
            "POST", "/api/transcribe/", too_big, content_type="multipart/form-data; boundary=x"
        )

        assert response.status_code == 413

    def test_a_bad_content_length_is_400(self, anonymous: APIClient) -> None:
        assert anonymous.get("/api/health/", CONTENT_LENGTH="nope").status_code == 400


class TestHeaders:
    def test_api_responses(self, anonymous: APIClient) -> None:
        response = anonymous.get("/api/health/")

        assert response["Cache-Control"] == "no-store"
        assert response["Content-Security-Policy"].startswith("default-src 'none'")
        assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
        assert response["Permissions-Policy"].startswith("camera=()")
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["X-Frame-Options"] == "DENY"
        assert response["Referrer-Policy"] == "same-origin"
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"

    def test_errors_carry_them_too(self, anonymous: APIClient) -> None:
        response = anonymous.get("/api/no-such-thing/")

        assert response.status_code == 404
        assert response["Cache-Control"] == "no-store"


class TestCors:
    def preflight(self, client: APIClient, origin: str) -> Any:
        return client.options(
            "/api/cases/",
            HTTP_ORIGIN=origin,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, content-type",
        )

    def test_the_app_origin_may_call(self, anonymous: APIClient) -> None:
        response = self.preflight(anonymous, "http://localhost:5173")

        assert response["Access-Control-Allow-Origin"] == "http://localhost:5173"
        assert "authorization" in response["Access-Control-Allow-Headers"]
        assert "Access-Control-Allow-Credentials" not in response

    def test_other_origins_may_not(self, anonymous: APIClient) -> None:
        response = self.preflight(anonymous, "https://evil.example")

        assert "Access-Control-Allow-Origin" not in response

    @pytest.mark.parametrize("origin", ["*", "http://app.example", "app.example"])
    def test_production_refuses_loose_origins(self, origin: str) -> None:
        with pytest.raises(ImproperlyConfigured, match="https://"):
            check_cors_origins([origin], debug=False)

    def test_production_accepts_https_and_development_anything(self) -> None:
        check_cors_origins(["https://callassist.web.app"], debug=False)
        check_cors_origins(["*", "http://localhost:5173"], debug=True)


PRODUCTION_ENV = {
    "DJANGO_DEBUG": "0",
    "DJANGO_SECRET_KEY": "x" * 50,
    "ALLOWED_HOSTS": "api.example",
    "AI_MODE": "live",
    "AUTH_MODE": "firebase",
    "DATA_BACKEND": "firestore",
    "CORS_ALLOWED_ORIGINS": "https://callassist.web.app",
    "DJANGO_SETTINGS_MODULE": "core.settings",
}


def production_settings(**extra: str) -> subprocess.CompletedProcess[str]:
    script = (
        "import json, django; from django.conf import settings as s; django.setup(); "
        "print(json.dumps({k: getattr(s, k, None) for k in ("
        "'SECURE_HSTS_SECONDS', 'SECURE_SSL_REDIRECT', 'SECURE_HSTS_PRELOAD', "
        "'SECURE_REDIRECT_EXEMPT', 'SECURE_PROXY_SSL_HEADER', 'SESSION_COOKIE_SECURE', "
        "'CSRF_COOKIE_SECURE', 'ALLOWED_HOSTS')}))"
    )
    env = {**os.environ, **PRODUCTION_ENV, **extra}
    return subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", script], cwd=BACKEND, env=env, capture_output=True, text=True,
        check=False, timeout=120,
    )  # fmt: skip


class TestProductionHttps:
    def test_hsts_and_https_redirect_are_on(self) -> None:
        result = production_settings()

        assert result.returncode == 0, result.stderr
        values = json.loads(result.stdout.strip().splitlines()[-1])
        assert values["SECURE_HSTS_SECONDS"] == 31_536_000
        assert values["SECURE_SSL_REDIRECT"] is True
        assert values["SECURE_HSTS_PRELOAD"] is True
        assert values["SECURE_REDIRECT_EXEMPT"] == ["^api/health/$"]
        assert values["SECURE_PROXY_SSL_HEADER"] == ["HTTP_X_FORWARDED_PROTO", "https"]
        assert values["SESSION_COOKIE_SECURE"] is True
        assert values["CSRF_COOKIE_SECURE"] is True
        assert values["ALLOWED_HOSTS"] == ["api.example"]

    def test_render_hostname_is_allowed_automatically(self) -> None:
        result = production_settings(RENDER_EXTERNAL_HOSTNAME="callassist-api.onrender.com")

        assert result.returncode == 0, result.stderr
        values = json.loads(result.stdout.strip().splitlines()[-1])
        assert values["ALLOWED_HOSTS"] == ["api.example", "callassist-api.onrender.com"]

    def test_a_wildcard_host_stops_the_deploy(self) -> None:
        result = production_settings(ALLOWED_HOSTS="*")

        assert result.returncode != 0
        assert "ALLOWED_HOSTS must name the API's hosts" in result.stderr

    def test_development_may_use_a_wildcard_host(self) -> None:
        check_allowed_hosts(["*"], debug=True)
        with pytest.raises(ImproperlyConfigured, match="not '\\*'"):
            check_allowed_hosts(["api.example", "*"], debug=False)

    def test_a_plain_http_cors_origin_stops_the_deploy(self) -> None:
        result = production_settings(CORS_ALLOWED_ORIGINS="http://callassist.web.app")

        assert result.returncode != 0
        assert "CORS_ALLOWED_ORIGINS must list https://" in result.stderr


class TestLogFilter:
    def record(self, message: str, *args: object) -> logging.LogRecord:
        return logging.LogRecord("t", logging.INFO, __file__, 1, message, args, None)

    def test_masks_personal_data_in_messages_and_arguments(self) -> None:
        record = self.record("call %s or mail %s", "9876543210", "ravi@example.org")

        assert RedactPersonalData().filter(record) is True
        assert record.getMessage() == "call [PHONE_0] or mail [EMAIL_0]"

    def test_leaves_clean_and_malformed_lines_alone(self) -> None:
        clean = self.record("reminders checked=%d sent=%d", 3, 1)
        broken = self.record("%d apples", "not a number")

        assert RedactPersonalData().filter(clean) is True
        assert clean.args == (3, 1)
        assert RedactPersonalData().filter(broken) is True

    def test_the_configured_handler_masks_every_line(self) -> None:
        stream = io.StringIO()
        config = json.loads(json.dumps(django_settings.LOGGING))
        config["handlers"]["console"]["stream"] = stream
        try:
            logging.config.dictConfig(config)
            logging.getLogger("somebody.else").warning(
                "Aadhaar 2345 6789 0124 and PAN ABCDE1234F for %s", "a@b.example"
            )
        finally:
            logging.config.dictConfig(django_settings.LOGGING)

        line = stream.getvalue()
        assert "2345 6789 0124" not in line
        assert "ABCDE1234F" not in line
        assert "a@b.example" not in line
        assert "[PAN_0]" in line


class TestHostingConfig:
    def headers(self) -> dict[str, str]:
        hosting = json.loads((REPO / "firebase.json").read_text(encoding="utf-8"))["hosting"]
        everything = next(block for block in hosting["headers"] if block["source"] == "**")
        return {header["key"]: header["value"] for header in everything["headers"]}

    def test_csp_is_strict(self) -> None:
        csp = self.headers()["Content-Security-Policy"]
        directives = {part.split()[0]: part.split()[1:] for part in csp.split("; ")}

        assert directives["default-src"] == ["'self'"]
        assert directives["object-src"] == ["'none'"]
        assert directives["frame-ancestors"] == ["'none'"]
        assert "'unsafe-inline'" not in directives["script-src"]
        assert "'unsafe-eval'" not in csp
        assert "media-src" in directives  # read-aloud audio plays from blob: URLs
        assert "upgrade-insecure-requests" in directives

    def test_other_headers(self) -> None:
        headers = self.headers()

        assert headers["Strict-Transport-Security"].startswith("max-age=31536000")
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "microphone=(self)" in headers["Permissions-Policy"]
        # Google sign-in uses a popup, which needs this exact opener policy.
        assert headers["Cross-Origin-Opener-Policy"] == "same-origin-allow-popups"

    def test_the_app_shell_is_never_served_stale(self) -> None:
        hosting = json.loads((REPO / "firebase.json").read_text(encoding="utf-8"))["hosting"]

        assert hosting["public"] == "frontend/dist"
        assert hosting["rewrites"] == [{"source": "**", "destination": "/index.html"}]
        no_cache = next(block for block in hosting["headers"] if "sw.js" in block["source"])
        assert no_cache["headers"] == [{"key": "Cache-Control", "value": "no-cache"}]
