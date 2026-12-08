"""Tests for the Firebase app and Firestore client factories."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ImproperlyConfigured
from pytest_django.fixtures import Settings

from core import firebase

ACCOUNT = {"type": "service_account", "project_id": "callassist-prod", "client_email": "x@y"}


@pytest.fixture(autouse=True)
def _clear_caches() -> Iterator[None]:
    firebase.get_firebase_app.cache_clear()
    firebase.get_firestore_client.cache_clear()
    yield
    firebase.get_firebase_app.cache_clear()
    firebase.get_firestore_client.cache_clear()


class TestLoadServiceAccount:
    def test_blank_means_none(self) -> None:
        assert firebase.load_service_account("  ") is None

    def test_inline_json(self) -> None:
        assert firebase.load_service_account(json.dumps(ACCOUNT)) == ACCOUNT

    def test_file_path(self, tmp_path: Path) -> None:
        path = tmp_path / "sa.json"
        path.write_text(json.dumps(ACCOUNT), encoding="utf-8")

        assert firebase.load_service_account(str(path)) == ACCOUNT

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(ImproperlyConfigured, match="missing file"):
            firebase.load_service_account(str(tmp_path / "nope.json"))

    def test_invalid_json(self) -> None:
        with pytest.raises(ImproperlyConfigured, match="not valid JSON"):
            firebase.load_service_account("{not json")

    def test_json_must_be_an_object(self, tmp_path: Path) -> None:
        path = tmp_path / "list.json"
        path.write_text("[1, 2]", encoding="utf-8")

        with pytest.raises(ImproperlyConfigured, match="JSON object"):
            firebase.load_service_account(str(path))


class TestFirebaseApp:
    def test_uses_service_account_and_its_project(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.FIREBASE_SERVICE_ACCOUNT_JSON = json.dumps(ACCOUNT)
        settings.FIREBASE_PROJECT_ID = ""
        calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr("firebase_admin.credentials.Certificate", lambda data: ("cert", data))
        monkeypatch.setattr(
            "firebase_admin.initialize_app", lambda *args, **kw: calls.append((args, kw))
        )

        firebase.get_firebase_app()

        assert calls == [
            ((("cert", ACCOUNT), {"projectId": "callassist-prod"}), {"name": firebase.APP_NAME})
        ]

    def test_project_id_alone_is_enough_for_token_checks(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.FIREBASE_SERVICE_ACCOUNT_JSON = ""
        settings.FIREBASE_PROJECT_ID = "callassist-dev"
        calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr(
            "firebase_admin.initialize_app", lambda *args, **_kw: calls.append(args)
        )

        firebase.get_firebase_app()

        assert calls == [(None, {"projectId": "callassist-dev"})]

    def test_no_configuration_at_all(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.FIREBASE_SERVICE_ACCOUNT_JSON = ""
        settings.FIREBASE_PROJECT_ID = ""
        calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr(
            "firebase_admin.initialize_app", lambda *args, **_kw: calls.append(args)
        )

        firebase.get_firebase_app()

        assert calls == [(None, {})]


class TestFirestoreClient:
    def test_emulator_uses_anonymous_credentials(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.USE_FIRESTORE_EMULATOR = True
        settings.FIRESTORE_EMULATOR_HOST = "localhost:9999"
        settings.FIREBASE_PROJECT_ID = ""
        monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
        created: dict[str, Any] = {}

        def fake_client(**kwargs: Any) -> str:
            created.update(kwargs)
            return "client"

        monkeypatch.setattr("google.cloud.firestore.Client", fake_client)

        assert firebase.get_firestore_client() == "client"  # type: ignore[comparison-overlap]
        assert created["project"] == firebase.EMULATOR_PROJECT_ID
        assert type(created["credentials"]).__name__ == "AnonymousCredentials"
        import os  # noqa: PLC0415

        assert os.environ["FIRESTORE_EMULATOR_HOST"] == "localhost:9999"

    def test_production_uses_the_admin_app(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.USE_FIRESTORE_EMULATOR = False
        settings.FIREBASE_SERVICE_ACCOUNT_JSON = ""
        monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "stale:1")
        monkeypatch.setattr("firebase_admin.initialize_app", lambda *_a, **_k: "app")
        monkeypatch.setattr("firebase_admin.firestore.client", lambda app: f"client-for-{app}")

        assert firebase.get_firestore_client() == "client-for-app"  # type: ignore[comparison-overlap]
        import os  # noqa: PLC0415

        assert "FIRESTORE_EMULATOR_HOST" not in os.environ
