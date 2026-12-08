"""Tests for the case REST endpoints."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

CASE = {"kind": "grievance", "title": "Pension stopped since March", "language": "hi"}


def create(client: APIClient, **overrides: Any) -> dict[str, Any]:
    response = client.post("/api/cases/", {**CASE, **overrides}, format="json")
    assert response.status_code == 201, response.content
    body: dict[str, Any] = response.json()
    return body


class TestCreateAndList:
    def test_create_returns_a_draft_with_a_created_event(self, alice: APIClient) -> None:
        case = create(alice)

        assert case["status"] == "DRAFT"
        assert case["uid"] == "alice"
        assert case["deadlines"] == {}
        assert [event["action"] for event in case["events"]] == ["created"]
        assert len(case["id"]) == 32

    def test_list_is_newest_first_and_per_user(self, alice: APIClient, bob: APIClient) -> None:
        first = create(alice, title="First")
        second = create(alice, title="Second")
        create(bob, title="Bob's")

        titles = [case["title"] for case in alice.get("/api/cases/").json()["cases"]]

        assert titles == [second["title"], first["title"]]

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {**CASE, "kind": "complaint"},
            {**CASE, "language": "Hindi"},
            {**CASE, "title": ""},
            {**CASE, "status": "DONE"},
            {**CASE, "deadlines": {"reply_due": "2027-01-01"}},
        ],
    )
    def test_rejects_invalid_bodies(self, alice: APIClient, body: dict[str, Any]) -> None:
        response = alice.post("/api/cases/", body, format="json")

        assert response.status_code == 400
        assert response.json()["detail"]


class TestDetail:
    def test_get_patch_delete(self, alice: APIClient) -> None:
        case = create(alice)
        url = f"/api/cases/{case['id']}/"

        assert alice.get(url).json()["title"] == CASE["title"]

        patched = alice.patch(
            url,
            {"registration_no": "DARPG/E/2026/0001234", "filed_on": "2026-12-01"},
            format="json",
        )
        assert patched.status_code == 200
        body = patched.json()
        assert body["registration_no"] == "DARPG/E/2026/0001234"
        assert body["filed_on"] == "2026-12-01"
        assert body["events"][-1] == {
            "at": body["updated_at"],
            "action": "updated",
            "detail": "filed_on, registration_no",
        }

        assert alice.delete(url).status_code == 204
        assert alice.get(url).status_code == 404
        assert alice.delete(url).status_code == 404

    def test_patch_updates_drafts(self, alice: APIClient) -> None:
        case = create(alice)

        body = alice.patch(
            f"/api/cases/{case['id']}/",
            {"drafts": {"english_portal": "Text", "english_full": "Full", "native_full": "पूरा"}},
            format="json",
        ).json()

        assert body["drafts"]["native_full"] == "पूरा"

    def test_empty_patch_changes_nothing(self, alice: APIClient) -> None:
        case = create(alice)

        body = alice.patch(f"/api/cases/{case['id']}/", {}, format="json").json()

        assert body == case

    @pytest.mark.parametrize(
        "body",
        [{"status": "DONE"}, {"deadlines": {"x": "2027-01-01"}}, {"uid": "bob"}, {"events": []}],
    )
    def test_computed_and_owner_fields_cannot_be_patched(
        self, alice: APIClient, body: dict[str, Any]
    ) -> None:
        case = create(alice)

        assert alice.patch(f"/api/cases/{case['id']}/", body, format="json").status_code == 400

    def test_user_cannot_see_or_touch_another_users_case(
        self, alice: APIClient, bob: APIClient
    ) -> None:
        url = f"/api/cases/{create(alice)['id']}/"

        assert bob.get(url).status_code == 404
        assert bob.patch(url, {"title": "mine now"}, format="json").status_code == 404
        assert bob.delete(url).status_code == 404
        assert alice.get(url).status_code == 200

    def test_malformed_ids_are_404(self, alice: APIClient) -> None:
        assert alice.get("/api/cases/not-a-real-id/").status_code == 404

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert anonymous.get("/api/cases/").status_code == 401
        assert anonymous.post("/api/cases/", CASE, format="json").status_code == 401
