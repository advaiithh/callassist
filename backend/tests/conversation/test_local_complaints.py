"""'No water since morning': drafted for the local office, with its channels for one-tap sending."""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

from ai.schemas import Extraction
from conversation.engine import local_complaint_for


def start(client: APIClient, text: str) -> str:
    response = client.post("/api/analyze/", {"text": text, "language": "en"}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["extraction"]["request_type"] == "grievance"
    return str(body["session"]["id"])


def draft(client: APIClient, session: str, **extra: Any) -> Any:
    response = client.post("/api/draft/", {"session_id": session, **extra}, format="json")
    assert response.status_code == 200, response.content
    return response.json()


def save_details(client: APIClient, **details: str) -> str:
    body = {"full_name": "Ravi Kumar", "address": "12 Station Road", **details}
    response = client.post("/api/me/personal/", body, format="json")
    assert response.status_code == 201
    return str(response.json()["id"])


class TestDraftApi:
    def test_the_pin_code_finds_the_office_and_its_channels(self, alice: APIClient) -> None:
        session = start(alice, "No water since morning.")
        personal = save_details(alice, pin_code="400050")

        body = draft(alice, session, personal_ref=personal)

        local = body["local"]
        assert local["service"] == "water"
        office = local["office"]
        assert office["id"] == "mumbai-bmc-water"
        assert office["matched_by"] == "pin"
        assert office["verified"] is False
        assert {"kind": "phone", "value": "1916", "label": "24-hour civic helpline"} in office[
            "channels"
        ]
        assert office["sources"]
        assert body["authority"] == office["name"]
        letter = body["drafts"][0]["english_full"]
        assert letter.startswith(f"To: {office['name']}")
        assert "Ministry / Department" not in letter
        assert "Ravi Kumar" in letter
        assert "Check the office's phone number" in " ".join(body["drafts"][0]["warnings"])

    def test_a_city_named_in_the_conversation_is_enough(self, alice: APIClient) -> None:
        session = start(alice, "No water since morning in Andheri, Mumbai.")

        body = draft(alice, session)

        assert body["local"]["office"]["id"] == "mumbai-bmc-water"
        assert body["local"]["office"]["matched_by"] == "place"

    def test_an_unknown_area_still_gets_a_letter_and_says_so(self, alice: APIClient) -> None:
        session = start(alice, "No water since morning.")

        body = draft(alice, session)

        assert body["local"] == {"service": "water", "office": None}
        assert body["authority"] == "The officer in charge of water supply"
        warnings = " ".join(body["drafts"][0]["warnings"])
        assert "municipal office or gram panchayat" in warnings
        assert "right authority and portal" not in warnings

    def test_central_grievances_are_unchanged(self, alice: APIClient) -> None:
        session = start(alice, "My family pension stopped in March.")

        body = draft(alice, session)

        assert body["local"] is None
        assert "Ministry / Department" in body["drafts"][0]["english_full"]


def extraction(**values: object) -> Extraction:
    base: dict[str, object] = {
        "request_type": "grievance",
        "summary_en": "No water since morning.",
        "government_level": "state",
        "confidence": 0.9,
    }
    return Extraction.model_validate(base | values)


class TestWhoIsLocal:
    def test_central_matters_and_other_requests_are_not_local(self) -> None:
        assert local_complaint_for(extraction(government_level="central"), [], None) is None
        assert local_complaint_for(extraction(request_type="rti_application"), [], None) is None
        assert local_complaint_for(extraction(summary_en="Pension stopped."), [], None) is None

    def test_the_citizens_own_words_count(self) -> None:
        local = local_complaint_for(
            extraction(summary_en="Supply stopped."), ["सुबह से पानी नहीं आया"], None
        )
        assert local is not None
        assert local.service == "water"
        assert local.match is None
