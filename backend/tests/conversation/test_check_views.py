"""Tests for /api/check-closure/, /api/check-rti-reply/ and /api/cases/{id}/next-draft/."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from freezegun import freeze_time
from rest_framework.test import APIClient

import conversation.check_views  # noqa: F401 - build its Pydantic models before time is frozen
from ai.errors import AllProvidersFailedError

PERSONAL = {"full_name": "Ravi Kumar", "address": "12 Station Road, Pune"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def png_with(fixture_id: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(
        "reply.png", PNG + f"FIXTURE:{fixture_id}".encode(), content_type="image/png"
    )


def filed_case(
    client: APIClient, kind: str = "grievance", events: tuple[dict[str, Any], ...] | None = None
) -> str:
    personal = client.post("/api/me/personal/", PERSONAL, format="json").json()["id"]
    case = client.post(
        "/api/cases/",
        {
            "kind": kind,
            "title": "Pension",
            "language": "en",
            "personal_ref": personal,
            "points": ["The pension stopped.", "Arrears are unpaid."],
            "authority": "Department of Posts",
        },
        format="json",
    ).json()
    default = (
        {"action": "file_grievance", "on": "2026-11-01", "registration_no": "G/1"}
        if kind == "grievance"
        else {"action": "file_rti", "on": "2026-11-01", "registration_no": "R/1"}
    )
    for event in events or (default,):
        response = client.post(f"/api/cases/{case['id']}/events/", event, format="json")
        assert response.status_code == 201, response.json()
    return str(case["id"])


@freeze_time("2026-12-10 10:00:00+05:30")
class TestCheckClosure:
    def test_pasted_text(self, alice: APIClient) -> None:
        case_id = filed_case(alice)

        response = alice.post(
            "/api/check-closure/",
            {"case_id": case_id, "text": "The matter is under examination.", "on": "2026-11-25"},
            format="json",
        )

        assert response.status_code == 200, response.json()
        body = response.json()
        assert body["verdict"] == "generic_reply"
        assert body["explanation"].startswith("The reply is a standard message")
        assert [point["point"] for point in body["addresses_points"]] == [
            "The pension stopped.",
            "Arrears are unpaid.",
        ]
        assert body["decision"] == {
            "action": "file_cpgrams_appeal",
            "alternatives": ["file_rti"],
            "rule": body["decision"]["rule"],
            "last_day": None,
            "days_left": None,
            "verified": False,
        }
        assert body["ai_suggestion"] == "cpgrams_appeal"
        assert body["text_read"] is None
        assert body["case"]["events"][-1]["action"] == "closure_checked"

    def test_a_photo_is_read_then_checked(self, alice: APIClient) -> None:
        case_id = filed_case(alice)

        response = alice.post(
            "/api/check-closure/",
            {"case_id": case_id, "image": png_with("fixed_road")},
            format="multipart",
        )

        assert response.status_code == 200, response.json()
        assert response.json()["verdict"] == "resolved"
        assert response.json()["text_read"].startswith("The road has been repaired")
        assert response.json()["decision"]["action"] == "mark_resolved"

    def test_an_unreadable_photo_is_unclear(self, alice: APIClient) -> None:
        case_id = filed_case(alice)

        response = alice.post(
            "/api/check-closure/",
            {"case_id": case_id, "image": png_with("unreadable")},
            format="multipart",
        )

        assert response.json()["verdict"] == "unclear"
        assert response.json()["decision"]["action"] is None

    @pytest.mark.parametrize(
        ("fields", "status", "message"),
        [
            ({}, 400, "Paste the reply"),
            ({"text": "x", "on": "2026-12-25"}, 400, "future"),
            ({"image": SimpleUploadedFile("a.pdf", b"%PDF-1.4", "application/pdf")}, 400,
             "JPEG, PNG or WebP"),
        ],
    )  # fmt: skip
    def test_bad_requests(
        self, alice: APIClient, fields: dict[str, Any], status: int, message: str
    ) -> None:
        case_id = filed_case(alice)

        response = alice.post(
            "/api/check-closure/", {"case_id": case_id, **fields}, format="multipart"
        )

        assert response.status_code == status
        assert message in response.json()["detail"]

    def test_too_large_is_413(self, alice: APIClient) -> None:
        case_id = filed_case(alice)
        big = SimpleUploadedFile("big.png", PNG + b"\x00" * (2 * 1024 * 1024 + 70_000), "image/png")

        response = alice.post(
            "/api/check-closure/", {"case_id": case_id, "image": big}, format="multipart"
        )

        assert response.status_code == 413

    def test_draft_cases_are_409_and_other_users_404(
        self, alice: APIClient, bob: APIClient
    ) -> None:
        draft = alice.post(
            "/api/cases/", {"kind": "grievance", "title": "T", "language": "en"}, format="json"
        ).json()["id"]
        filed = filed_case(alice)

        assert alice.post("/api/check-closure/", {"case_id": draft, "text": "x"},
                          format="json").status_code == 409  # fmt: skip
        assert bob.post("/api/check-closure/", {"case_id": filed, "text": "x"},
                        format="json").status_code == 404  # fmt: skip
        assert alice.post("/api/check-closure/", {"case_id": "nope", "text": "x"},
                          format="json").status_code == 400  # fmt: skip

    def test_ai_outage_is_503(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        case_id = filed_case(alice)

        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.check_views.check_case_closure", down)
        monkeypatch.setattr("conversation.check_views.read_letter", down)

        assert alice.post("/api/check-closure/", {"case_id": case_id, "text": "x"},
                          format="json").status_code == 503  # fmt: skip
        assert alice.post("/api/check-closure/", {"case_id": case_id, "image": png_with("x")},
                          format="multipart").status_code == 503  # fmt: skip

    def test_needs_sign_in(self, anonymous: APIClient) -> None:
        assert anonymous.post("/api/check-closure/", {}, format="json").status_code == 401


@freeze_time("2026-12-10 10:00:00+05:30")
class TestCheckRtiReply:
    def test_flags_and_a_first_appeal(self, alice: APIClient) -> None:
        case_id = filed_case(alice, "rti_application")

        response = alice.post(
            "/api/check-rti-reply/",
            {
                "case_id": case_id,
                "text": "The information sought is exempted under Section 8 of the RTI Act.",
                "on": "2026-11-20",
            },
            format="json",
        )

        assert response.status_code == 200, response.json()
        body = response.json()
        assert [flag["code"] for flag in body["flags"]] == [
            "refusal_without_clause",
            "refusal_without_reasons",
            "missing_faa_details",
        ]
        assert body["appeal_advised"] is True
        assert body["first_appeal_last_day"] == "2026-12-20"
        assert body["days_left"] == 10
        assert body["draft"]["kind"] == "first_appeal"
        assert "Ravi Kumar" in body["draft"]["english_full"]
        assert body["case"]["events"][-1]["action"] == "reply_checked"

    def test_a_good_reply_has_no_draft(self, alice: APIClient) -> None:
        case_id = filed_case(alice, "rti_application")

        body = alice.post(
            "/api/check-rti-reply/",
            {"case_id": case_id, "image": png_with("complete"), "on": "2026-11-20"},
            format="multipart",
        ).json()

        assert body["flags"] == []
        assert body["draft"] is None
        assert body["text_read"].startswith("Point 1: Copies")

    def test_errors(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        grievance = filed_case(alice)
        rti = filed_case(alice, "rti_application")

        assert alice.post("/api/check-rti-reply/", {"case_id": grievance, "text": "x"},
                          format="json").status_code == 409  # fmt: skip
        assert alice.post("/api/check-rti-reply/",
                          {"case_id": rti, "text": "x", "on": "2026-10-01"},
                          format="json").status_code == 400  # fmt: skip

        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.check_views.check_case_reply", down)
        assert alice.post("/api/check-rti-reply/", {"case_id": rti, "text": "x"},
                          format="json").status_code == 503  # fmt: skip


@freeze_time("2026-12-10 10:00:00+05:30")
class TestNextDraft:
    @pytest.mark.parametrize(
        ("kind", "events", "document", "marker"),
        [
            ("grievance", None, "cpgrams_appeal", "Nodal Appellate Authority"),
            ("grievance", None, "rti_on_grievance", "file notings"),
            ("rti_application", None, "first_appeal", "Section 19(1)"),
            ("rti_application",
             ({"action": "file_rti", "on": "2026-10-01"},
              {"action": "file_first_appeal", "on": "2026-11-05"}),
             "second_appeal", "Section 19(3)"),
        ],
    )  # fmt: skip
    def test_each_document(
        self,
        alice: APIClient,
        kind: str,
        events: tuple[dict[str, Any], ...] | None,
        document: str,
        marker: str,
    ) -> None:
        case_id = filed_case(alice, kind, events)

        response = alice.post(
            f"/api/cases/{case_id}/next-draft/",
            {"document": document, "reasons": ["The reply did not help."]},
            format="json",
        )

        assert response.status_code == 200, response.json()
        assert marker in response.json()["english_full"]
        assert response.json()["language"] == "en"

    def test_errors(self, alice: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
        case_id = filed_case(alice)
        url = f"/api/cases/{case_id}/next-draft/"

        assert alice.post(url, {"document": "letter"}, format="json").status_code == 400
        assert alice.post(url, {"document": "second_appeal"}, format="json").status_code == 409

        def down(*_args: Any, **_kwargs: Any) -> Any:
            msg = "down"
            raise AllProvidersFailedError(msg)

        monkeypatch.setattr("conversation.check_views.build_next_draft", down)
        assert alice.post(url, {"document": "cpgrams_appeal"}, format="json").status_code == 503
