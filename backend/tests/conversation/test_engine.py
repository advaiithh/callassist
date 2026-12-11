"""Unit tests for the conversation engine's edge cases."""

from __future__ import annotations

import json
from typing import Any

import pytest

from accounts.personal import PersonalDetails
from ai.base import LLMRequest
from ai.fakes import default_responder, load_fake_data
from ai.prompts import prompt_id
from ai.schemas import Extraction
from cases.repository import InMemoryCaseRepository
from conversation.engine import (
    BLANK,
    ConversationError,
    DraftEdit,
    analyze,
    draft,
    restore_extraction,
)
from conversation.models import MAX_FOLLOW_UPS
from tests.ai.conftest import fake_providers

PENSION = "Department of Pension and Pensioners' Welfare"


def scripted(extraction: dict[str, Any], items: list[str] | None = None) -> Any:
    """A responder that returns ``extraction`` for extract and ``items`` for drafting."""

    def respond(request: LLMRequest) -> str:
        name = prompt_id(request.prompt)
        if name == "extract.v1":
            return json.dumps(extraction)
        if name == "draft_items.v1" and items is not None:
            return json.dumps({"items": items, "subject": "Subject", "relief": "Relief"})
        return default_responder(request)

    return respond


def base_extraction(**overrides: Any) -> dict[str, Any]:
    scenarios = load_fake_data()["scenarios"]
    pension = next(item for item in scenarios if item["id"] == "pension_stopped")
    extraction = dict(pension["extraction"])
    return {**extraction, **overrides}


@pytest.fixture
def repo() -> InMemoryCaseRepository:
    return InMemoryCaseRepository()


class TestAnalyze:
    def test_at_most_four_follow_ups(self, repo: InMemoryCaseRepository) -> None:
        many = [f"field_{index}" for index in range(7)]
        providers, _llm = fake_providers(scripted(base_extraction(missing_fields=many)))

        result = analyze("u", "my pension", "en", repository=repo, providers=providers)
        questions = 0
        while result.next_question:
            questions += 1
            result = analyze(
                "u",
                "answer",
                "en",
                session_id=result.session.id,
                repository=repo,
                providers=providers,
            )

        assert questions == MAX_FOLLOW_UPS
        assert result.session.state == "CONFIRMING"

    def test_english_questions_are_not_translated(self, repo: InMemoryCaseRepository) -> None:
        providers, llm = fake_providers()

        result = analyze("u", "my pension stopped", "en", repository=repo, providers=providers)

        assert result.next_question is not None
        assert result.next_question.text == result.next_question.text_en
        assert not any(prompt_id(call.prompt) == "translate.v1" for call in llm.calls)

    def test_non_english_questions_are_translated(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()

        result = analyze("u", "मेरी पेंशन बंद है", "hi", repository=repo, providers=providers)

        assert result.next_question is not None
        assert result.next_question.text.startswith("(Hindi)")

    def test_the_english_translation_is_what_gets_analysed(
        self, repo: InMemoryCaseRepository
    ) -> None:
        providers, llm = fake_providers()

        analyze(
            "u",
            "मेरा पासपोर्ट",
            "hi",
            english="My passport is late",
            repository=repo,
            providers=providers,
        )

        assert "My passport is late" in llm.calls[0].prompt
        assert "मेरा पासपोर्ट" not in llm.calls[0].prompt

    def test_display_extraction_has_values_restored_but_storage_stays_masked(
        self, repo: InMemoryCaseRepository
    ) -> None:
        facts = base_extraction(grievance_facts=["Call me on [PHONE_0]."])
        providers, _llm = fake_providers(scripted(facts))

        result = analyze(
            "u", "pension, phone 9876543210", "en", repository=repo, providers=providers
        )

        assert result.extraction.grievance_facts == ["Call me on 9876543210."]
        stored = repo.get_session("u", result.session.id)
        assert stored is not None
        assert stored.extraction is not None
        assert stored.extraction.grievance_facts == ["Call me on [PHONE_0]."]
        assert "9876543210" not in json.dumps(stored.model_dump(mode="json"))
        assert repo.get_vault("u", result.session.id) == {"[PHONE_0]": "9876543210"}

    @pytest.mark.parametrize("text", ["", "   "])
    def test_empty_turns_are_refused(self, repo: InMemoryCaseRepository, text: str) -> None:
        providers, _llm = fake_providers()

        with pytest.raises(ConversationError, match="a few words"):
            analyze("u", text, "en", repository=repo, providers=providers)

    def test_unknown_session(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()

        with pytest.raises(ConversationError, match="could not find"):
            analyze("u", "x", "en", session_id="0" * 32, repository=repo, providers=providers)

    def test_finished_sessions_cannot_continue(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers(scripted(base_extraction(missing_fields=[])))
        result = analyze("u", "pension", "en", repository=repo, providers=providers)
        draft("u", result.session.id, repository=repo, providers=providers)

        with pytest.raises(ConversationError, match="finished"):
            analyze(
                "u",
                "more",
                "en",
                session_id=result.session.id,
                repository=repo,
                providers=providers,
            )

    def test_sessions_are_per_user(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()
        result = analyze("alice", "pension", "en", repository=repo, providers=providers)

        with pytest.raises(ConversationError):
            analyze(
                "bob", "x", "en", session_id=result.session.id, repository=repo, providers=providers
            )


class TestDraft:
    def confirmed(
        self,
        repo: InMemoryCaseRepository,
        extraction: dict[str, Any],
        items: list[str] | None = None,
        language: str = "en",
    ) -> tuple[str, Any]:
        providers, _llm = fake_providers(scripted({**extraction, "missing_fields": []}, items))
        result = analyze("u", "pension", language, repository=repo, providers=providers)
        return result.session.id, providers

    def test_before_any_analysis(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()

        with pytest.raises(ConversationError, match="first"):
            draft("u", "0" * 32, repository=repo, providers=providers)

    def test_without_personal_details_leaves_blanks_and_warns(
        self, repo: InMemoryCaseRepository
    ) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())

        (document,) = draft("u", session_id, repository=repo, providers=providers).drafts

        assert f"Name: {BLANK}" in document.english_full
        assert "Add your name and address before you file." in document.warnings

    def test_unknown_personal_reference(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())

        with pytest.raises(ConversationError, match="saved details"):
            draft("u", session_id, personal_ref="f" * 32, repository=repo, providers=providers)

    def test_bpl_applicants_get_the_fee_exemption(self, repo: InMemoryCaseRepository) -> None:
        extraction = base_extraction(
            request_type="rti_application", information_sought=["Copies of orders."]
        )
        session_id, providers = self.confirmed(repo, extraction)
        record = repo.save_personal("u", PersonalDetails(full_name="A", address="B", is_bpl=True))

        (document,) = draft(
            "u", session_id, personal_ref=record.id, repository=repo, providers=providers
        ).drafts

        assert "Section 7(5)" in document.english_full

    def test_a_chosen_authority_must_be_known(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())

        with pytest.raises(ConversationError, match="suggested authorities"):
            draft(
                "u", session_id, authority="Ministry of Magic", repository=repo, providers=providers
            )

    def test_a_chosen_authority_is_used(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())

        result = draft(
            "u",
            session_id,
            authority="Department of Financial Services",
            repository=repo,
            providers=providers,
        )

        assert result.authority == "Department of Financial Services"
        assert "Department of Financial Services" in result.drafts[0].english_full

    def test_without_candidates_the_route_body_or_a_generic_office_is_used(
        self, repo: InMemoryCaseRepository
    ) -> None:
        state_rti = base_extraction(
            request_type="rti_application", government_level="state", state="Gujarat",
            authority_candidates=[], information_sought=["Copies of the records."],
        )  # fmt: skip
        session_id, providers = self.confirmed(repo, state_rti)
        assert draft("u", session_id, repository=repo, providers=providers).authority == "Gujarat"

        unknown = base_extraction(authority_candidates=[], government_level="unknown")
        session_id, providers = self.confirmed(InMemoryCaseRepository(), unknown)
        repo2 = InMemoryCaseRepository()
        session_id, providers = self.confirmed(repo2, unknown)
        assert (
            draft("u", session_id, repository=repo2, providers=providers).authority
            == "The concerned office"
        )

    def test_long_rti_text_is_cut_for_the_portal_and_flagged(
        self, repo: InMemoryCaseRepository
    ) -> None:
        extraction = base_extraction(
            request_type="rti_application", information_sought=["Records."]
        )
        long_items = [f"Certified copies of record set {index} " + "x" * 280 for index in range(15)]
        session_id, providers = self.confirmed(repo, extraction, items=long_items[:10])

        (document,) = draft("u", session_id, repository=repo, providers=providers).drafts

        assert document.needs_pdf_attachment is True
        assert document.portal_length <= 3000
        assert any("attach the full letter as a PDF" in warning for warning in document.warnings)

    def test_unconfirmed_routes_life_or_liberty_and_state_fees_are_warned(
        self, repo: InMemoryCaseRepository
    ) -> None:
        extraction = base_extraction(
            request_type="rti_application", government_level="state", state="Kerala",
            authority_candidates=[], information_sought=["Records."], life_or_liberty=True,
        )  # fmt: skip
        session_id, providers = self.confirmed(repo, extraction, items=["Records — “with” quotes."])

        (document,) = draft("u", session_id, repository=repo, providers=providers).drafts

        joined = " ".join(document.warnings)
        assert "right authority" in joined
        assert "fee" in joined
        assert "48 hours" in joined
        assert "characters the portal does not accept" in joined

    def test_the_citizens_edits_replace_the_ai_items_and_stay_masked(
        self, repo: InMemoryCaseRepository
    ) -> None:
        providers, llm = fake_providers(scripted({**base_extraction(), "missing_fields": []}))
        session_id = analyze("u", "pension", "hi", repository=repo, providers=providers).session.id
        llm.calls.clear()
        edit = DraftEdit(
            items=["Pension stopped in March.", "Call me on 9876543210 for details."],
            subject="Pension stopped",
            relief="Restart my pension",
        )

        (document,) = draft(
            "u", session_id, edits=[edit], repository=repo, providers=providers
        ).drafts

        assert [prompt_id(call.prompt) for call in llm.calls] == ["translate.v1"]
        assert all("9876543210" not in call.prompt for call in llm.calls)
        assert document.items == edit.items
        assert (document.subject, document.relief) == ("Pension stopped", "Restart my pension")
        assert "9876543210" in document.english_full
        assert "9876543210" in document.native_full
        assert "9876543210" in repo.get_vault("u", session_id).values()

    def test_drafts_report_their_items_for_editing(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction(), items=["One.", "Two."])

        (document,) = draft("u", session_id, repository=repo, providers=providers).drafts

        assert document.items == ["One.", "Two."]
        assert (document.subject, document.relief) == ("Subject", "Relief")

    def test_edits_must_match_the_drafts(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())
        edit = DraftEdit(items=["One."])

        with pytest.raises(ConversationError, match="review them again"):
            draft("u", session_id, edits=[edit, edit], repository=repo, providers=providers)

    def test_an_edit_needs_one_item(self, repo: InMemoryCaseRepository) -> None:
        session_id, providers = self.confirmed(repo, base_extraction())

        with pytest.raises(ConversationError, match="at least one item"):
            draft(
                "u", session_id, edits=[DraftEdit(items=["  "])], repository=repo,
                providers=providers,
            )  # fmt: skip

    def test_appeals_fill_their_templates(self, repo: InMemoryCaseRepository) -> None:
        for kind, marker in [("first_appeal", "Section 19(1)"), ("second_appeal", "Section 19(3)"),
                             ("cpgrams_appeal", "Nodal Appellate Authority")]:  # fmt: skip
            local = InMemoryCaseRepository()
            session_id, providers = self.confirmed(local, base_extraction(request_type=kind))
            (document,) = draft("u", session_id, repository=local, providers=providers).drafts
            assert marker in document.english_full
            assert "{{" not in document.english_full


def test_restore_extraction_walks_every_string() -> None:
    extraction = Extraction.model_validate(
        base_extraction(
            entities={"locations": ["[PIN_0]"], "dates": [], "reference_numbers": [], "offices": []}
        )
    )

    restored = restore_extraction(extraction, {"[PIN_0]": "625001"})

    assert restored.entities.locations == ["625001"]
    assert restored.authority_candidates[0].name == PENSION
