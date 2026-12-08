"""Tests for consent, personal details and ``DELETE /api/me/``."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.consent import CURRENT_NOTICE_VERSION
from cases.repository import get_repository

PERSONAL = {
    "full_name": "Asha Devi",
    "address": "12 Gandhi Road, Madurai",
    "pin_code": "625001",
    "phone": "+91 9876543210",
    "email": "asha@example.org",
    "is_bpl": True,
}
CASE = {"kind": "rti_application", "title": "Road repair spending", "language": "ta"}


class TestConsent:
    def test_records_and_returns_latest(self, alice: APIClient) -> None:
        empty = alice.get("/api/consent/").json()
        assert empty == {"current_version": CURRENT_NOTICE_VERSION, "latest": None}

        created = alice.post(
            "/api/consent/", {"version": CURRENT_NOTICE_VERSION, "language": "hi"}, format="json"
        )

        assert created.status_code == 201
        record = created.json()
        assert record["version"] == CURRENT_NOTICE_VERSION
        assert record["language"] == "hi"
        assert record["accepted_at"]
        assert alice.get("/api/consent/").json()["latest"] == record

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {"version": "v1"},
            {"version": "v1", "language": "Hindi"},
            {"version": "", "language": "hi"},
        ],
    )
    def test_rejects_invalid_bodies(self, alice: APIClient, body: dict[str, Any]) -> None:
        response = alice.post("/api/consent/", body, format="json")

        assert response.status_code == 400
        assert response.json()["errors"]

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert anonymous.post("/api/consent/", {}, format="json").status_code == 401


class TestPersonalDetails:
    def test_create_read_replace(self, alice: APIClient) -> None:
        created = alice.post("/api/me/personal/", PERSONAL, format="json")
        assert created.status_code == 201
        doc_id = created.json()["id"]

        fetched = alice.get(f"/api/me/personal/{doc_id}/").json()
        assert fetched["full_name"] == "Asha Devi"

        replaced = alice.put(
            f"/api/me/personal/{doc_id}/", {**PERSONAL, "full_name": "Asha K"}, format="json"
        )
        assert replaced.status_code == 200
        assert replaced.json()["full_name"] == "Asha K"
        assert replaced.json()["id"] == doc_id

    @pytest.mark.parametrize(
        ("field", "value"),
        [("pin_code", "12345"), ("phone", "12345"), ("email", "not-an-email"), ("full_name", "")],
    )
    def test_rejects_invalid_values(self, alice: APIClient, field: str, value: str) -> None:
        response = alice.post("/api/me/personal/", {**PERSONAL, field: value}, format="json")

        assert response.status_code == 400
        assert response.json()["errors"][0]["field"] == field

    def test_other_users_details_are_invisible(self, alice: APIClient, bob: APIClient) -> None:
        doc_id = alice.post("/api/me/personal/", PERSONAL, format="json").json()["id"]

        assert bob.get(f"/api/me/personal/{doc_id}/").status_code == 404
        assert bob.put(f"/api/me/personal/{doc_id}/", PERSONAL, format="json").status_code == 404


class TestDeleteMe:
    def test_removes_cases_personal_details_and_consents(
        self, alice: APIClient, bob: APIClient
    ) -> None:
        alice.post("/api/cases/", CASE, format="json")
        doc_id = alice.post("/api/me/personal/", PERSONAL, format="json").json()["id"]
        alice.post("/api/consent/", {"version": "v1", "language": "ta"}, format="json")
        bob.post("/api/cases/", CASE, format="json")

        response = alice.delete("/api/me/")

        assert response.status_code == 204
        repository = get_repository()
        assert repository.list_cases("alice") == []
        assert repository.get_personal("alice", doc_id) is None
        assert repository.latest_consent("alice") is None
        assert len(repository.list_cases("bob")) == 1, "other users are untouched"

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert anonymous.delete("/api/me/").status_code == 401
