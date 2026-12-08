"""Tests for Firebase ID-token authentication."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_django.fixtures import Settings
from rest_framework.test import APIClient

from accounts import auth
from accounts.auth import (
    FakeFirebaseVerifier,
    FirebaseTokenVerifier,
    FirebaseUser,
    InvalidTokenError,
    get_verifier,
)

CASES_URL = "/api/cases/"


class TestFirebaseUser:
    def test_is_authenticated_for_drf(self) -> None:
        assert FirebaseUser(uid="u1").is_authenticated is True

    @pytest.mark.parametrize(("provider", "guest"), [("anonymous", True), ("google.com", False)])
    def test_guest_means_anonymous_firebase_sign_in(self, provider: str, guest: bool) -> None:
        assert FirebaseUser(uid="u1", sign_in_provider=provider).is_guest is guest


class TestFakeVerifier:
    def test_accepts_test_tokens(self) -> None:
        user = FakeFirebaseVerifier().verify("test:alice")

        assert user == FirebaseUser(uid="alice", sign_in_provider="fake")

    def test_guest_prefix_marks_an_anonymous_session(self) -> None:
        assert FakeFirebaseVerifier().verify("test:guest-1").is_guest

    @pytest.mark.parametrize("token", ["alice", "test:", "test:bad uid", "test:" + "a" * 129])
    def test_rejects_anything_else(self, token: str) -> None:
        with pytest.raises(InvalidTokenError):
            FakeFirebaseVerifier().verify(token)


class TestFirebaseTokenVerifier:
    def test_returns_uid_and_provider(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_verify(token: str, **_kwargs: Any) -> dict[str, Any]:
            assert token == "real-token"
            return {"uid": "u42", "firebase": {"sign_in_provider": "google.com"}}

        monkeypatch.setattr("firebase_admin.auth.verify_id_token", fake_verify)
        monkeypatch.setattr("core.firebase.get_firebase_app", object)

        user = FirebaseTokenVerifier().verify("real-token")

        assert user == FirebaseUser(uid="u42", sign_in_provider="google.com")

    def test_missing_provider_is_unknown(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("firebase_admin.auth.verify_id_token", lambda *_a, **_k: {"uid": "u"})
        monkeypatch.setattr("core.firebase.get_firebase_app", object)

        assert FirebaseTokenVerifier().verify("t").sign_in_provider == "unknown"

    def test_library_errors_become_invalid_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def broken(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            msg = "Token expired"
            raise ValueError(msg)

        monkeypatch.setattr("firebase_admin.auth.verify_id_token", broken)
        monkeypatch.setattr("core.firebase.get_firebase_app", object)

        with pytest.raises(InvalidTokenError):
            FirebaseTokenVerifier().verify("t")

    def test_token_without_uid_is_invalid(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("firebase_admin.auth.verify_id_token", lambda *_a, **_k: {})
        monkeypatch.setattr("core.firebase.get_firebase_app", object)

        with pytest.raises(InvalidTokenError):
            FirebaseTokenVerifier().verify("t")


class TestVerifierSelection:
    def test_fake_mode(self, settings: Settings) -> None:
        settings.AUTH_MODE = "fake"

        assert isinstance(get_verifier(), FakeFirebaseVerifier)

    def test_firebase_mode(self, settings: Settings) -> None:
        settings.AUTH_MODE = "firebase"

        assert isinstance(get_verifier(), FirebaseTokenVerifier)


class TestAuthenticationOverHttp:
    def test_valid_token_is_accepted(self, alice: APIClient) -> None:
        assert alice.get(CASES_URL).status_code == 200

    def test_missing_token_is_401_with_challenge(self, anonymous: APIClient) -> None:
        response = anonymous.get(CASES_URL)

        assert response.status_code == 401
        assert response["WWW-Authenticate"].startswith("Bearer")

    @pytest.mark.parametrize(
        "header",
        ["Bearer not-a-test-token", "Bearer", "Bearer a b", "Bearer tÃ©st:alice"],
    )
    def test_bad_tokens_are_401(self, header: str) -> None:
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=header)

        assert client.get(CASES_URL).status_code == 401

    def test_other_schemes_are_ignored_and_need_sign_in(self) -> None:
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Basic dXNlcjpwYXNz")

        assert client.get(CASES_URL).status_code == 401

    def test_real_mode_rejects_fake_tokens(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With AUTH_MODE=firebase a ``test:`` token goes to firebase-admin and fails."""
        settings.AUTH_MODE = "firebase"
        seen: list[str] = []

        def refuse(_self: Any, token: str) -> FirebaseUser:
            seen.append(token)
            raise InvalidTokenError

        monkeypatch.setattr(auth.FirebaseTokenVerifier, "verify", refuse)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer test:alice")

        assert client.get(CASES_URL).status_code == 401
        assert seen == ["test:alice"]
