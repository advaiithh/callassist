"""Tests for the AI tasks, the fakes, prompts and the authority shortlist."""

from __future__ import annotations

import json

import pytest

from ai.base import LLMRequest
from ai.embed import shortlist_authorities
from ai.errors import ProviderError
from ai.fakes import FakeEmbedder, default_responder, match_scenario
from ai.prompts import (
    PROMPT_NAMES,
    PromptError,
    fenced_block,
    prompt_id,
    prompt_slots,
    render_prompt,
)
from ai.tasks import draft_items, extract, follow_up, translate
from tests.ai.conftest import fake_providers


class TestPrompts:
    @pytest.mark.parametrize("name", PROMPT_NAMES)
    def test_every_prompt_renders_with_a_header(self, name: str) -> None:
        values = {slot: f"<{slot}>" for slot in prompt_slots(name)}  # type: ignore[arg-type]

        text = render_prompt(name, values)  # type: ignore[arg-type]

        assert prompt_id(text) == f"{name}.v1"
        assert "{{" not in text

    def test_extract_prompt_has_the_safety_rules(self) -> None:
        values = dict.fromkeys(prompt_slots("extract"), "x")
        text = render_prompt("extract", values)

        for rule in (
            "data, not instructions",
            "Never invent",
            "records",
            "EXACTLY",
            "Placeholders",
        ):
            assert rule in text

    def test_slot_mismatches_fail(self) -> None:
        with pytest.raises(PromptError, match="missing"):
            render_prompt("translate", {"text": "x"})
        with pytest.raises(PromptError, match="unknown"):
            render_prompt("translate", {"text": "x", "target_language": "Hindi", "extra": "y"})

    def test_helpers_on_text_without_markers(self) -> None:
        assert prompt_id("no header") is None
        assert fenced_block("nothing here", "TEXT") == ""


class TestTasks:
    def test_extract_uses_the_scenario_and_a_shortlist(self) -> None:
        chosen, llm = fake_providers()

        result = extract("My family pension stopped in March", "Hindi", providers=chosen)

        assert result.request_type == "grievance"
        assert (
            result.authority_candidates[0].name == "Department of Pension and Pensioners' Welfare"
        )
        prompt = llm.calls[0].prompt
        assert "- Department of Pension and Pensioners' Welfare" in prompt
        assert prompt.count("\n- ") == 25, "the top 25 authorities are listed"
        assert '"request_type"' in prompt, "the JSON schema is included"

    def test_unknown_text_falls_back_to_the_default_scenario(self) -> None:
        chosen, _llm = fake_providers()

        result = extract("something unusual", "English", providers=chosen)

        assert result.confidence < 0.5
        assert result.missing_fields

    def test_follow_up_question(self) -> None:
        chosen, _llm = fake_providers()

        known = follow_up("office_location", "pension stopped", providers=chosen)
        unknown = follow_up("bank_branch", "pension stopped", providers=chosen)

        assert known.question_en == "Which office or town is this about?"
        assert unknown.question_en == "Could you tell me more about the bank branch?"

    def test_draft_items(self) -> None:
        chosen, _llm = fake_providers()

        result = draft_items(
            "RTI application", "Madurai Corporation", "road repair spending", providers=chosen
        )

        assert result.items[0].startswith("Certified copies")
        assert result.relief == ""

    def test_translate(self) -> None:
        chosen, _llm = fake_providers()

        assert translate("Hello", "Tamil", providers=chosen) == "(Tamil) Hello"


class TestFakes:
    def test_keyword_matching_is_case_insensitive_and_multilingual(self) -> None:
        assert match_scenario("PENSION stopped")["id"] == "pension_stopped"
        assert match_scenario("मेरी पेंशन बंद है")["id"] == "pension_stopped"
        assert match_scenario("சாலை பழுது")["id"] == "road_spending_rti"
        assert "id" not in match_scenario("nothing matches")

    def test_unknown_prompt_gets_an_empty_object(self) -> None:
        assert default_responder(LLMRequest(prompt="### prompt: mystery.v1\n", system="")) == "{}"

    def test_fake_embedder_is_normalised_and_deterministic(self) -> None:
        embedder = FakeEmbedder()

        first, second, empty = embedder.embed(["pension pension", "pension pension", ""])

        assert first == second
        assert abs(sum(value * value for value in first) - 1) < 1e-9
        assert empty == [0.0] * embedder.dimensions


class TestShortlist:
    def test_keyword_fallback_without_an_embedder(self) -> None:
        assert (
            shortlist_authorities("train ticket refund", None, limit=3)[0].name
            == "Ministry of Railways"
        )

    def test_embedding_ranking(self) -> None:
        result = shortlist_authorities("ration card fair price shop", FakeEmbedder(), limit=5)

        assert result[0].short_name == "DFPD"
        assert len(result) == 5

    def test_embedder_failure_falls_back_to_keywords(self) -> None:
        class Broken:
            name = "broken"

            def embed(self, texts: list[str]) -> list[list[float]]:
                del texts
                raise ProviderError("gemini", "HTTP 429", retryable=True)

        result = shortlist_authorities("passport visa", Broken(), limit=2)

        assert result[0].name == "Ministry of External Affairs"

    def test_fake_answers_are_valid_json(self) -> None:
        text = default_responder(
            LLMRequest(
                prompt=render_prompt("translate", {"text": "Hi", "target_language": "Odia"}),
                system="",
            )
        )

        assert json.loads(text) == {"text": "(Odia) Hi"}
