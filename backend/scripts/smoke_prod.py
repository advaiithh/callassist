"""Post-deploy smoke test: is the deployed CallAssist up, locked down and able to think?

Usage (from ``backend/``, or ``make smoke-prod`` from the repository root)::

    python -m scripts.smoke_prod --api https://callassist-api.onrender.com \\
        --app https://callassist-ai.web.app
    python -m scripts.smoke_prod --api ... --app ... --live     # plus one real extraction
    python -m scripts.smoke_prod --api http://127.0.0.1:8000 --fake-flow   # a local demo server

Each check prints ``OK``, ``FAIL`` or ``SKIP``; the exit code is 1 if any failed.

1. **health:** ``GET /api/health/`` answers ``ok``, waiting for a sleeping instance;
   production must report ``ai_mode=live``.
2. **headers:** API responses carry ``no-store``, ``nosniff`` and a ``default-src 'none'``
   CSP, plus HSTS over HTTPS.
3. **cors:** a preflight from the app's origin is allowed; one from elsewhere is not.
4. **auth:** a protected endpoint refuses a missing token and, in production, the
   demo-only ``Bearer test:`` token.
5. **app** (with ``--app``): the web app answers with its CSP and its manifest.
6. **fake flow** (``--fake-flow``, demo servers only): consent, analyze, draft, save a
   case, then "delete all my data".
7. **live extraction** (``--live``): one real ``/api/analyze/`` call as a throwaway
   anonymous Firebase user (``SMOKE_FIREBASE_API_KEY`` or ``VITE_FIREBASE_API_KEY``,
   the public web key), or as ``SMOKE_ID_TOKEN`` if set. The user's data and the
   anonymous account are deleted afterwards. The sample text has no personal details.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 90.0
IDENTITY_TOOLKIT = "https://identitytoolkit.googleapis.com/v1"
#: An origin that must never be allowed by CORS.
FOREIGN_ORIGIN = "https://not-callassist.example"
REQUEST_TYPES = {
    "grievance",
    "rti_application",
    "first_appeal",
    "second_appeal",
    "cpgrams_appeal",
    "excluded",
}
FAKE_FLOW_TEXT = "My family pension has stopped since March and nobody tells me why."
#: Hindi, no personal details: "My pension has not come for three months."
LIVE_TEXT = "मेरी पेंशन तीन महीने से नहीं आई है, कृपया मदद करें।"


class SmokeError(Exception):
    """A check did not get the answer a healthy deployment gives."""


@dataclass(frozen=True)
class Reply:
    """One HTTP response, headers lower-cased."""

    status: int
    headers: Mapping[str, str]
    body: bytes

    def json(self) -> Any:
        """The body as JSON, or ``None`` when it is not JSON."""
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None


def request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    data: Any = None,
    timeout: float = 30.0,
) -> Reply:
    """Send one request; HTTP error statuses are returned, network failures raise."""
    if not url.startswith(("http://", "https://")):
        msg = f"URLs must start with http:// or https:// (got {url!r})."
        raise SmokeError(msg)
    payload = None if data is None else json.dumps(data).encode("utf-8")
    sent = {"Accept": "application/json", **(headers or {})}
    if payload is not None:
        sent["Content-Type"] = "application/json"
    prepared = urllib.request.Request(url, data=payload, method=method, headers=sent)  # noqa: S310
    try:
        with urllib.request.urlopen(prepared, timeout=timeout) as response:  # noqa: S310
            return Reply(response.status, _lower(response.headers.items()), response.read())
    except urllib.error.HTTPError as exc:
        return Reply(exc.code, _lower(exc.headers.items()), exc.read())
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        msg = f"{method} {url}: {exc}"
        raise SmokeError(msg) from exc


def _lower(items: Any) -> dict[str, str]:
    return {str(key).lower(): str(value) for key, value in items}


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeError(message)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- checks


def check_health(api: str, *, production: bool, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> str:
    """The health endpoint is up (and live in production)."""
    reply = request("GET", f"{api}/api/health/", timeout=timeout)
    body = reply.json()
    _expect(
        reply.status == HTTPStatus.OK and isinstance(body, dict) and body.get("status") == "ok",
        f"health answered {reply.status}: {reply.body[:200]!r}",
    )
    if production:
        _expect(body.get("ai_mode") == "live", f"production must run AI_MODE=live, not {body}")
    return f"ai_mode={body.get('ai_mode')} version={body.get('version')}"


def check_headers(api: str) -> str:
    """API responses are never cached, never sniffed, never rendered."""
    reply = request("GET", f"{api}/api/health/")
    headers = reply.headers
    _expect("no-store" in headers.get("cache-control", ""), "API responses must be no-store")
    _expect(headers.get("x-content-type-options") == "nosniff", "nosniff is missing")
    _expect(
        "default-src 'none'" in headers.get("content-security-policy", ""),
        "the API's default-src 'none' CSP is missing",
    )
    if api.startswith("https://"):
        _expect("max-age=" in headers.get("strict-transport-security", ""), "HSTS is missing")
        return "no-store, nosniff, CSP, HSTS"
    return "no-store, nosniff, CSP (HSTS only over HTTPS)"


def check_cors(api: str, origin: str) -> str:
    """The app's origin may call the API from a browser; other sites may not."""

    def preflight(from_origin: str) -> Reply:
        return request(
            "OPTIONS",
            f"{api}/api/analyze/",
            headers={
                "Origin": from_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

    allowed = preflight(origin).headers.get("access-control-allow-origin")
    _expect(
        allowed == origin, f"{origin} is not allowed (got {allowed!r}); check CORS_ALLOWED_ORIGINS"
    )
    foreign = preflight(FOREIGN_ORIGIN).headers.get("access-control-allow-origin")
    _expect(foreign is None, f"a foreign origin was allowed ({foreign!r})")
    return f"{origin} allowed, others refused"


def check_auth(api: str, *, production: bool) -> str:
    """Protected endpoints need a real sign-in."""
    body = {"text": "test", "language": "en"}
    missing = request("POST", f"{api}/api/analyze/", data=body)
    _expect(missing.status == HTTPStatus.UNAUTHORIZED, f"no token gave {missing.status}, not 401")
    if not production:
        return "a missing token is refused"
    demo = request("POST", f"{api}/api/analyze/", data=body, headers=_bearer("test:smoke"))
    _expect(
        demo.status == HTTPStatus.UNAUTHORIZED,
        f"the demo-only test: token gave {demo.status}, not 401",
    )
    return "missing and demo tokens are refused"


def check_app(app: str) -> str:
    """The web app is served with its CSP, and installable."""
    page = request("GET", f"{app}/", headers={"Accept": "text/html"})
    _expect(page.status == HTTPStatus.OK, f"the app answered {page.status}")
    csp = page.headers.get("content-security-policy", "")
    _expect("script-src 'self'" in csp, "the app's CSP is missing (check firebase.json headers)")
    manifest = request("GET", f"{app}/manifest.webmanifest").json()
    _expect(
        isinstance(manifest, dict) and manifest.get("name") == "CallAssist AI",
        "the web app manifest is missing",
    )
    return "page, CSP and manifest"


def run_fake_flow(api: str, uid: str) -> str:
    """The whole journey on a demo server, with a ``test:`` token."""
    auth = _bearer(f"test:{uid}")
    try:
        version = request("GET", f"{api}/api/consent/", headers=auth).json()["current_version"]
        consent = request(
            "POST", f"{api}/api/consent/", headers=auth, data={"version": version, "language": "en"}
        )
        _expect(consent.status == HTTPStatus.CREATED, f"consent gave {consent.status}")
        turn = request(
            "POST", f"{api}/api/analyze/", headers=auth,
            data={"text": FAKE_FLOW_TEXT, "language": "en"},
        )  # fmt: skip
        _expect(turn.status == HTTPStatus.OK, f"analyze gave {turn.status}: {turn.body[:200]!r}")
        session = turn.json()["session"]["id"]
        drafted = request("POST", f"{api}/api/draft/", headers=auth, data={"session_id": session})
        _expect(
            drafted.status == HTTPStatus.OK, f"draft gave {drafted.status}: {drafted.body[:200]!r}"
        )
        drafts = drafted.json()["drafts"]
        _expect(bool(drafts), "draft returned no documents")
        case = request(
            "POST", f"{api}/api/cases/", headers=auth,
            data={"kind": drafts[0]["kind"], "title": "Smoke test", "language": "en"},
        )  # fmt: skip
        _expect(case.status == HTTPStatus.CREATED, f"saving the case gave {case.status}")
    finally:
        deleted = request("DELETE", f"{api}/api/me/", headers=auth)
    _expect(deleted.status == HTTPStatus.NO_CONTENT, f"deleting the data gave {deleted.status}")
    return f"consent, analyze, draft ({len(drafts)}), case, delete"


IdentityCall = Callable[[str, Mapping[str, Any]], Reply]


def identity_call(path: str, data: Mapping[str, Any], *, api_key: str) -> Reply:
    """Call the Firebase Auth REST API with the public web key."""
    query = urllib.parse.urlencode({"key": api_key})
    return request("POST", f"{IDENTITY_TOOLKIT}/{path}?{query}", data=dict(data))


def run_live_extraction(api: str, token: str) -> str:
    """One real extraction as a signed-in user; the user's data is deleted afterwards."""
    auth = _bearer(token)
    try:
        version = request("GET", f"{api}/api/consent/", headers=auth).json()["current_version"]
        request(
            "POST", f"{api}/api/consent/", headers=auth, data={"version": version, "language": "hi"}
        )
        started = time.perf_counter()
        turn = request(
            "POST", f"{api}/api/analyze/", headers=auth,
            data={"text": LIVE_TEXT, "language": "hi"}, timeout=120,
        )  # fmt: skip
        seconds = time.perf_counter() - started
        _expect(turn.status == HTTPStatus.OK, f"analyze gave {turn.status}: {turn.body[:300]!r}")
        kind = turn.json()["extraction"]["request_type"]
        _expect(kind in REQUEST_TYPES, f"unexpected request_type {kind!r}")
    finally:
        request("DELETE", f"{api}/api/me/", headers=auth)
    return f"request_type={kind} in {seconds:.1f} s"


def live_token(call: IdentityCall) -> tuple[str, Callable[[], None]]:
    """A throwaway anonymous user's ID token, and a function that deletes the account."""
    reply = call("accounts:signUp", {"returnSecureToken": True})
    body = reply.json()
    _expect(
        reply.status == HTTPStatus.OK and isinstance(body, dict) and "idToken" in body,
        f"anonymous sign-up failed ({reply.status}); enable Anonymous sign-in in Firebase",
    )
    token = str(body["idToken"])

    def delete() -> None:
        call("accounts:delete", {"idToken": token})

    return token, delete


# ---------------------------------------------------------------- runner


def _origin(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """The command-line options."""
    parser = argparse.ArgumentParser(
        prog="python -m scripts.smoke_prod", description="Smoke-test a deployed CallAssist."
    )
    parser.add_argument("--api", required=True, help="the API's base URL")
    parser.add_argument("--app", help="the web app's URL (checks the app and CORS)")
    parser.add_argument("--origin", help="the origin for the CORS check (default: --app's)")
    parser.add_argument("--fake-flow", action="store_true", help="demo servers: the full journey")
    parser.add_argument("--live", action="store_true", help="one real extraction")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    call: IdentityCall | None = None,
) -> int:
    """Run every applicable check; return 0 only if none failed."""
    args = parse_args(argv)
    env = os.environ if environ is None else environ
    api = args.api.rstrip("/")
    production = not args.fake_flow
    origin = args.origin or (_origin(args.app) if args.app else None)
    results: list[tuple[str, str, str]] = []

    def run(name: str, check: Callable[[], str]) -> None:
        try:
            results.append(("OK", name, check()))
        except SmokeError as exc:
            results.append(("FAIL", name, str(exc)))

    run("health", lambda: check_health(api, production=production, timeout=args.timeout))
    run("headers", lambda: check_headers(api))
    if origin:
        run("cors", lambda: check_cors(api, origin))
    else:
        results.append(("SKIP", "cors", "pass --app or --origin"))
    run("auth", lambda: check_auth(api, production=production))
    if args.app:
        run("app", lambda: check_app(args.app.rstrip("/")))
    else:
        results.append(("SKIP", "app", "pass --app"))
    if args.fake_flow:
        run("fake flow", lambda: run_fake_flow(api, f"smoke-{int(time.time())}"))
    if args.live:
        _live(api, env, call, run, results)
    else:
        results.append(("SKIP", "live extraction", "pass --live"))

    for outcome, name, detail in results:
        print(f"{outcome:<5} {name:<16} {detail}")
    return 1 if any(outcome == "FAIL" for outcome, _, _ in results) else 0


def _live(
    api: str,
    env: Mapping[str, str],
    call: IdentityCall | None,
    run: Callable[[str, Callable[[], str]], None],
    results: list[tuple[str, str, str]],
) -> None:
    token = env.get("SMOKE_ID_TOKEN", "")
    if token:
        run("live extraction", lambda: run_live_extraction(api, token))
        return
    api_key = env.get("SMOKE_FIREBASE_API_KEY") or env.get("VITE_FIREBASE_API_KEY", "")
    if not api_key:
        results.append(
            ("FAIL", "live extraction", "set SMOKE_FIREBASE_API_KEY (the public web key)")
        )
        return
    identity = call or (lambda path, data: identity_call(path, data, api_key=api_key))
    try:
        anonymous, delete = live_token(identity)
    except SmokeError as exc:
        results.append(("FAIL", "live extraction", str(exc)))
        return
    try:
        run("live extraction", lambda: run_live_extraction(api, anonymous))
    finally:
        delete()


if __name__ == "__main__":
    sys.exit(main())
