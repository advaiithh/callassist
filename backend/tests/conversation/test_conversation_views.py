"""Tests for POST /api/analyze/ and POST /api/draft/."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from ai.errors import AllProvidersFailedError

PERSONAL = {"full_name": "Ravi Kumar", "address": "12 Station Road, Pune", "pin_code": "411001"}


def analyze(client: APIClient, **body: Any) -> Any:
    return client.post("/api/analyze/", {"language": "en", **body}, format="json")


class TestAnalyze:
    def test_first_turn_asks_one_follow_up(self, alice: APIClient) -> None:
        response = analyze(alice, text="My family pension stopped in March. Call 9876543210.")

        assert response.status_code == 200
        body = response.json()
        assert body["session"]["state"] == "CLARIFYING"
        assert body["session"]["follow_ups"] == 1
        assert body["extraction"]["request_type"] == "grievance"
        assert body["channel"]["channel"] == "cpgrams"
        assert body["channel"]["portal_url"] == "https://pgportal.gov.in"
        assert body["next_question"]["field"] == "reference_number"
        assert body["excluded"] is False

    def test_answering_moves_to_confirming(self, alice: APIClient) -> None:
        first = analyze(alice, text="My pension stopped.").json()

        second = analyze(
            alice, text="It happened this year.", session_id=first["session"]["id"]
        ).json()

        assert second["session"]["state"] == "CONFIRMING"
        assert second["next_question"] is None

    def test_excluded_matters_explain_the_alternative(self, alice: APIClient) -> None:
        body = analyze(alice, text="My case is pending in court.").json()

        assert body["excluded"] is True
        assert body["channel"]["channel"] == "legal_aid"
        assert "Court" in body["channel"]["reason"]

    @pytest.mark.parametrize(
        "body",
        [
            {"text": ""},
            {"text": "x", "language": "xx"},
            {"text": "x", "session_id": "bad"},
            {"text": "x", "extra": 1},
        ],
    )
    def test_invalid_bodies(self, alice: APIClient, body: dict[str, Any]) -> None:
        assert (
            alice.post("/api/analyze/", {"language": "en", **body}, format="json").status_code
            == 400
        )

    def test_unknown_session_is_a_friendly_400(self, alice: APIClient) -> None:
        response = analyze(alice, text="x", session_id="0" * 32)

        assert response.status_code == 400
        assert "start again" in response.json()["detail"]

    def test_ai_outage_is_503(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.views.analyze", down)

        assert analyze(alice, text="x").status_code == 503

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert analyze(anonymous, text="x").status_code == 401


class TestDraft:
    def confirmed_session(
        self, client: APIClient, text: str = "My provident fund claim is pending."
    ) -> str:
        body = analyze(client, text=text).json()
        assert body["session"]["state"] == "CONFIRMING"
        session_id: str = body["session"]["id"]
        return session_id

    def test_full_flow_with_personal_details(self, alice: APIClient) -> None:
        session_id = self.confirmed_session(alice)
        personal_ref = alice.post("/api/me/personal/", PERSONAL, format="json").json()["id"]

        response = alice.post(
            "/api/draft/", {"session_id": session_id, "personal_ref": personal_ref}, format="json"
        )

        assert response.status_code == 200
        body = response.json()
        (document,) = body["drafts"]
        assert "Ravi Kumar" in document["english_full"]
        assert "411001" in document["english_full"]
        assert document["kind"] == "grievance"
        assert body["deep_link"] == "https://pgportal.gov.in"
        assert body["authority"] == "Ministry of Labour and Employment"

    def test_edited_items_are_used(self, alice: APIClient) -> None:
        session_id = self.confirmed_session(alice)
        first = alice.post("/api/draft/", {"session_id": session_id}, format="json").json()
        (document,) = first["drafts"]
        assert document["items"]
        edits = [{"items": [*document["items"], "Wages for May are also unpaid."]}]

        response = alice.post(
            "/api/draft/", {"session_id": session_id, "edits": edits}, format="json"
        )

        assert response.status_code == 200
        (edited,) = response.json()["drafts"]
        assert edited["items"][-1] == "Wages for May are also unpaid."
        assert "Wages for May are also unpaid." in edited["english_full"]

    @pytest.mark.parametrize(
        "edits",
        [[], [{"items": []}], [{"items": ["x" * 501]}], [{"items": ["a"], "extra": 1}]],
    )
    def test_invalid_edits(self, alice: APIClient, edits: list[dict[str, Any]]) -> None:
        session_id = self.confirmed_session(alice)

        response = alice.post(
            "/api/draft/", {"session_id": session_id, "edits": edits}, format="json"
        )

        assert response.status_code == 400

    def test_excluded_cannot_be_drafted(self, alice: APIClient) -> None:
        session_id = analyze(alice, text="My case is pending in court.").json()["session"]["id"]

        response = alice.post("/api/draft/", {"session_id": session_id}, format="json")

        assert response.status_code == 400
        assert "cannot be filed here" in response.json()["detail"]

    def test_another_users_session_is_not_found(self, alice: APIClient, bob: APIClient) -> None:
        session_id = self.confirmed_session(alice)

        assert bob.post("/api/draft/", {"session_id": session_id}, format="json").status_code == 400

    def test_ai_outage_is_503(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        session_id = self.confirmed_session(alice)

        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.views.draft", down)

        assert (
            alice.post("/api/draft/", {"session_id": session_id}, format="json").status_code == 503
        )

    def test_invalid_body(self, alice: APIClient) -> None:
        assert alice.post("/api/draft/", {"session_id": "nope"}, format="json").status_code == 400
