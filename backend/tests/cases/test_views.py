"""Tests for the case REST endpoints."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun import freeze_time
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
            {"registration_no": "DARPG/E/2026/0001234", "authority": "Department of Posts"},
            format="json",
        )
        assert patched.status_code == 200
        body = patched.json()
        assert body["registration_no"] == "DARPG/E/2026/0001234"
        assert body["events"][-1] == {
            "at": body["updated_at"],
            "action": "updated",
            "detail": "authority, registration_no",
            "on": None,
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
        [
            {"status": "DONE"},
            {"deadlines": {"x": "2027-01-01"}},
            {"uid": "bob"},
            {"events": []},
            {"filed_on": "2026-12-01"},
            {"facts": {"reply_on": "2026-12-01"}},
        ],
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


def record(client: APIClient, case_id: str, **body: Any) -> Any:
    return client.post(f"/api/cases/{case_id}/events/", body, format="json")


@freeze_time("2026-12-20 10:00:00+05:30")
class TestEvents:
    def test_a_new_draft_offers_only_its_own_filing(self, alice: APIClient) -> None:
        case = create(alice)

        assert case["allowed_actions"] == ["file_grievance", "close"]
        assert case["next_steps"] == []
        assert case["deadline_details"] == []

    def test_filing_an_rti_computes_deadlines_and_the_next_step(self, alice: APIClient) -> None:
        case = create(alice, kind="rti_application", government_level="central")

        response = record(
            alice, case["id"], action="file_rti", on="2026-12-01", registration_no="DOPAT/R/1"
        )

        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "RTI_FILED"
        assert body["filed_on"] == "2026-12-01"
        assert body["registration_no"] == "DOPAT/R/1"
        assert body["deadlines"] == {
            "reply_due": "2026-12-31",
            "first_appeal_last_day": "2027-01-30",
        }
        assert body["events"][-1]["action"] == "file_rti"
        assert body["events"][-1]["on"] == "2026-12-01"
        reply = body["deadline_details"][0]
        assert reply["key"] == "reply_due"
        assert reply["days_left"] == 11
        assert reply["section"].endswith("Section 7(1)")
        assert body["next_steps"] == [
            {
                "action": "file_first_appeal",
                "rule": body["next_steps"][0]["rule"],
                "earliest": "2026-12-31",
                "last_day": "2027-01-30",
                "verified": True,
                "missed": False,
                "days_left": 41,
            }
        ]
        assert body["allowed_actions"] == [
            "file_first_appeal",
            "mark_resolved",
            "close",
            "record_transfer",
            "record_reply",
        ]
        assert alice.get(f"/api/cases/{case['id']}/").json() == body

    def test_the_full_grievance_ladder(self, alice: APIClient) -> None:
        case_id = create(alice)["id"]

        steps = [
            ("file_grievance", "2026-10-01", "GRIEVANCE_FILED"),
            ("record_closure", "2026-10-20", "CLOSURE_CHECKED"),
            ("file_cpgrams_appeal", "2026-10-25", "CPGRAMS_APPEAL_FILED"),
            ("file_rti", "2026-11-01", "RTI_FILED"),
            ("record_reply", "2026-11-20", "RTI_FILED"),
            ("file_first_appeal", "2026-11-25", "FIRST_APPEAL_FILED"),
            ("record_faa_order", "2026-12-10", "FIRST_APPEAL_FILED"),
            ("file_second_appeal", "2026-12-15", "SECOND_APPEAL_FILED"),
            ("mark_resolved", "2026-12-19", "DONE"),
        ]
        for action, on, stage in steps:
            response = record(alice, case_id, action=action, on=on)
            assert response.status_code == 201, (action, response.json())
            assert response.json()["status"] == stage

        final = alice.get(f"/api/cases/{case_id}/").json()
        assert final["kind"] == "second_appeal"
        assert final["filed_on"] == "2026-10-01"
        assert final["next_steps"] == []
        assert final["allowed_actions"] == []
        assert final["facts"]["reply_on"] == "2026-11-20"
        assert final["deadlines"]["second_appeal_last_day"] == "2027-03-10"

    def test_a_move_off_the_ladder_is_409(self, alice: APIClient) -> None:
        case = create(alice)

        response = record(alice, case["id"], action="record_closure", on="2026-12-01")

        assert response.status_code == 409
        assert response.json()["detail"] == "Cannot record closure when the case is DRAFT."

    def test_a_draft_is_filed_as_what_it_is(self, alice: APIClient) -> None:
        case = create(alice)

        response = record(alice, case["id"], action="file_rti", on="2026-12-01")

        assert response.status_code == 409
        assert response.json()["detail"] == (
            "This draft is a grievance. Record it as filed as a grievance."
        )

    def test_a_fact_in_the_wrong_stage_is_409(self, alice: APIClient) -> None:
        case = create(alice)

        assert record(alice, case["id"], action="record_reply", on="2026-12-01").status_code == 409

    @pytest.mark.parametrize(
        ("events", "message"),
        [
            ([("file_grievance", "2026-12-21")], "That date is in the future. Please check it."),
            (
                [("file_grievance", "2026-12-10"), ("record_closure", "2026-12-01")],
                "That date is before an earlier step of this case. Please check it.",
            ),
        ],
    )
    def test_dates_that_do_not_fit_are_400(
        self, alice: APIClient, events: list[tuple[str, str]], message: str
    ) -> None:
        case_id = create(alice)["id"]
        *setup, (action, on) = events
        for earlier_action, earlier_on in setup:
            assert record(alice, case_id, action=earlier_action, on=earlier_on).status_code == 201

        response = record(alice, case_id, action=action, on=on)

        assert response.status_code == 400
        assert response.json()["detail"] == message

    def test_a_reply_before_the_filing_is_400(self, alice: APIClient) -> None:
        case_id = create(alice, kind="rti_application")["id"]
        record(alice, case_id, action="file_rti", on="2026-12-10")

        response = record(alice, case_id, action="record_reply", on="2026-12-01")

        assert response.status_code == 400
        assert response.json()["detail"] == "These dates do not fit together. Please check them."

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {"action": "file_grievance"},
            {"action": "teleport", "on": "2026-12-01"},
            {"action": "file_grievance", "on": "yesterday"},
            {"action": "file_grievance", "on": "2026-12-01", "status": "DONE"},
        ],
    )
    def test_invalid_bodies_are_400(self, alice: APIClient, body: dict[str, Any]) -> None:
        case_id = create(alice)["id"]

        response = alice.post(f"/api/cases/{case_id}/events/", body, format="json")

        assert response.status_code == 400
        assert response.json()["errors"]

    def test_another_users_case_is_404(self, alice: APIClient, bob: APIClient) -> None:
        case_id = create(alice)["id"]

        assert record(bob, case_id, action="file_grievance", on="2026-12-01").status_code == 404
        assert alice.get(f"/api/cases/{case_id}/").json()["status"] == "DRAFT"

    def test_needs_sign_in(self, alice: APIClient, anonymous: APIClient) -> None:
        case_id = create(alice)["id"]

        assert record(anonymous, case_id, action="close", on="2026-12-01").status_code == 401
