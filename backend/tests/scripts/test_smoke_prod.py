"""Tests for ``scripts.smoke_prod``, the post-deploy smoke test."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Any

import pytest
from pytest_django.fixtures import Settings

from scripts import smoke_prod
from scripts.smoke_prod import Reply, SmokeError

APP_ORIGIN = "http://localhost:5173"


@pytest.fixture
def demo_api(api_server: str, settings: Settings) -> str:
    """The real API (fake AI, fake sign-in) with the app's origin allowed by CORS."""
    settings.CORS_ALLOWED_ORIGINS = [APP_ORIGIN]
    return api_server


def lines(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    """``{check name: "OUTCOME detail"}`` from the printed report."""
    report: dict[str, str] = {}
    for line in capsys.readouterr().out.splitlines():
        outcome, rest = line[:5].strip(), line[6:]
        name, detail = rest[:16].strip(), rest[17:]
        report[name] = f"{outcome} {detail}"
    return report


class TestAgainstTheRealApi:
    def test_a_demo_server_passes_the_fake_flow(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = smoke_prod.main(["--api", demo_api, "--origin", APP_ORIGIN, "--fake-flow"])

        report = lines(capsys)
        assert code == 0, report
        assert report["health"].startswith("OK ai_mode=fake version=")
        assert report["headers"].startswith("OK no-store, nosniff, CSP")
        assert report["cors"] == f"OK {APP_ORIGIN} allowed, others refused"
        assert report["auth"] == "OK a missing token is refused"
        assert report["fake flow"].startswith("OK consent, analyze, draft (")
        assert report["app"] == "SKIP pass --app"
        assert report["live extraction"] == "SKIP pass --live"

    def test_production_expectations_fail_on_a_demo_server(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = smoke_prod.main(["--api", demo_api])

        report = lines(capsys)
        assert code == 1
        assert report["health"].startswith("FAIL production must run AI_MODE=live")
        assert report["auth"].startswith("FAIL the demo-only test: token gave 200")
        assert report["cors"] == "SKIP pass --app or --origin"

    def test_live_extraction_with_a_given_token(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = smoke_prod.main(
            ["--api", demo_api, "--fake-flow", "--live"],
            environ={"SMOKE_ID_TOKEN": "test:live-smoke"},
        )

        report = lines(capsys)
        assert code == 0, report
        assert report["live extraction"].startswith("OK request_type=")

    def test_live_extraction_as_an_anonymous_user(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        calls: list[tuple[str, Mapping[str, Any]]] = []

        def identity(path: str, data: Mapping[str, Any]) -> Reply:
            calls.append((path, data))
            return Reply(200, {}, json.dumps({"idToken": "test:anonymous-smoke"}).encode())

        code = smoke_prod.main(
            ["--api", demo_api, "--fake-flow", "--live"],
            environ={"SMOKE_FIREBASE_API_KEY": "public-web-key"},
            call=identity,
        )

        assert code == 0
        assert [path for path, _ in calls] == ["accounts:signUp", "accounts:delete"]
        assert calls[1][1] == {"idToken": "test:anonymous-smoke"}
        assert lines(capsys)["live extraction"].startswith("OK request_type=")


class TestLiveSetup:
    def test_needs_a_key_or_a_token(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = smoke_prod.main(["--api", demo_api, "--fake-flow", "--live"], environ={})

        assert code == 1
        assert "set SMOKE_FIREBASE_API_KEY" in lines(capsys)["live extraction"]

    def test_a_refused_sign_up_says_what_to_enable(
        self, demo_api: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def refuse(path: str, data: Mapping[str, Any]) -> Reply:
            return Reply(400, {}, b'{"error": {"message": "ADMIN_ONLY_OPERATION"}}')

        code = smoke_prod.main(
            ["--api", demo_api, "--fake-flow", "--live"],
            environ={"VITE_FIREBASE_API_KEY": "k"},
            call=refuse,
        )

        assert code == 1
        assert "enable Anonymous sign-in" in lines(capsys)["live extraction"]

    def test_identity_calls_carry_the_public_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[str] = []

        def fake_request(method: str, url: str, **kwargs: Any) -> Reply:
            seen.append(f"{method} {url} {kwargs['data']}")
            return Reply(200, {}, b"{}")

        monkeypatch.setattr(smoke_prod, "request", fake_request)

        smoke_prod.identity_call("accounts:signUp", {"returnSecureToken": True}, api_key="k 1")

        assert seen == [
            "POST https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=k+1 "
            "{'returnSecureToken': True}"
        ]


def canned(replies: Mapping[str, Reply]) -> Any:
    """A ``request`` stand-in answering by URL."""

    def fake_request(method: str, url: str, **_kwargs: Any) -> Reply:
        return replies[url]

    return fake_request


APP_HEADERS = {"content-security-policy": "default-src 'self'; script-src 'self' https://x"}


class TestHttpsOnlyChecks:
    def test_hsts_is_required_over_https(self, monkeypatch: pytest.MonkeyPatch) -> None:
        good = {
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
            "content-security-policy": "default-src 'none'",
            "strict-transport-security": "max-age=31536000",
        }
        url = "https://api.example/api/health/"
        monkeypatch.setattr(smoke_prod, "request", canned({url: Reply(200, good, b"{}")}))
        assert smoke_prod.check_headers("https://api.example") == "no-store, nosniff, CSP, HSTS"

        bare = {key: value for key, value in good.items() if key != "strict-transport-security"}
        monkeypatch.setattr(smoke_prod, "request", canned({url: Reply(200, bare, b"{}")}))
        with pytest.raises(SmokeError, match="HSTS is missing"):
            smoke_prod.check_headers("https://api.example")

    def test_the_app_serves_its_csp_and_manifest(self, monkeypatch: pytest.MonkeyPatch) -> None:
        manifest = json.dumps({"name": "CallAssist AI"}).encode()
        replies = {
            "https://app.example/": Reply(200, APP_HEADERS, b"<html>"),
            "https://app.example/manifest.webmanifest": Reply(200, {}, manifest),
        }
        monkeypatch.setattr(smoke_prod, "request", canned(replies))

        assert smoke_prod.check_app("https://app.example") == "page, CSP and manifest"

    def test_an_app_without_its_csp_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        replies = {"https://app.example/": Reply(200, {}, b"<html>")}
        monkeypatch.setattr(smoke_prod, "request", canned(replies))

        with pytest.raises(SmokeError, match="CSP is missing"):
            smoke_prod.check_app("https://app.example")

    def test_a_foreign_origin_allowed_by_cors_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def wide_open(method: str, url: str, **kwargs: Any) -> Reply:
            origin = kwargs["headers"]["Origin"]
            return Reply(200, {"access-control-allow-origin": origin}, b"")

        monkeypatch.setattr(smoke_prod, "request", wide_open)

        with pytest.raises(SmokeError, match="a foreign origin was allowed"):
            smoke_prod.check_cors("https://api.example", "https://app.example")

    def test_the_app_checks_run_with_app(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def offline(method: str, url: str, **_kwargs: Any) -> Reply:
            raise SmokeError(f"{method} {url}: offline")

        monkeypatch.setattr(smoke_prod, "request", offline)

        assert (
            smoke_prod.main(["--api", "https://api.example", "--app", "https://app.example"]) == 1
        )
        report = lines(capsys)
        assert report["app"] == "FAIL GET https://app.example/: offline"
        assert report["cors"].startswith("FAIL OPTIONS https://api.example/api/analyze/")


class TestRequest:
    def test_refuses_non_http_urls(self) -> None:
        with pytest.raises(SmokeError, match="http"):
            smoke_prod.request("GET", "file:///etc/passwd")

    def test_network_failures_raise(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def refuse(*_args: Any, **_kwargs: Any) -> Any:
            raise urllib.error.URLError("connection refused")

        monkeypatch.setattr(urllib.request, "urlopen", refuse)

        with pytest.raises(SmokeError, match="connection refused"):
            smoke_prod.request("GET", "http://127.0.0.1:9/api/health/")

    def test_non_json_bodies_read_as_none(self) -> None:
        assert Reply(200, {}, b"<html>").json() is None
        assert Reply(200, {}, b'{"a": 1}').json() == {"a": 1}
