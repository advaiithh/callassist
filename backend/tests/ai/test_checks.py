"""Tests for reading replies: photos, closure verdicts, PIO reply assessments, masking."""

from __future__ import annotations

import pytest

from ai.base import Providers
from ai.checks import NO_POINTS, assess_rti_reply, check_closure, read_letter
from ai.errors import AIConfigurationError, AllProvidersFailedError, ProviderError
from ai.fakes import FakeVision, load_fake_replies
from ai.images import InvalidImageError, sniff_image
from ai.redact import mask_known, restore
from ai.schemas import DocumentText
from tests.ai.conftest import fake_providers

CLOSURE_VERDICTS = {
    "blank": "unclear",
    "unreadable": "unclear",
    "partial_pension": "partially_resolved",
    "partial_civic": "partially_resolved",
    "fixed_pension": "resolved",
    "fixed_road": "resolved",
    "fixed_ration": "resolved",
    "forwarded_state": "transferred",
    "forwarded_department": "transferred",
    "not_pertaining": "rejected_with_reason",
    "rejected_eligibility": "rejected_with_reason",
    "rejected_documents": "rejected_with_reason",
    "under_examination": "generic_reply",
    "necessary_action": "generic_reply",
    "disposed": "generic_reply",
}
POINTS = ["The pension stopped in March.", "The arrears are unpaid."]


def closure_fixtures() -> list[tuple[str, str]]:
    return [(item["id"], item["text"]) for item in load_fake_replies()["closure"]]


def rti_fixtures() -> list[dict[str, object]]:
    return list(load_fake_replies()["rti"])


class TestClosureFixtures:
    def test_there_are_fifteen_and_each_has_an_expected_verdict(self) -> None:
        assert sorted(fixture_id for fixture_id, _ in closure_fixtures()) == sorted(
            CLOSURE_VERDICTS
        )

    @pytest.mark.parametrize(("fixture_id", "text"), closure_fixtures())
    def test_each_reply_gets_its_verdict(self, fixture_id: str, text: str) -> None:
        providers, llm = fake_providers()

        verdict = check_closure(text, POINTS, providers=providers)

        assert verdict.verdict == CLOSURE_VERDICTS[fixture_id]
        assert verdict.reasons
        if fixture_id == "blank":
            assert llm.calls == []  # an empty reply never reaches the model
            return
        assert [check.point for check in verdict.addresses_points] == POINTS
        expected_next = "none" if verdict.verdict in {"resolved", "unclear"} else "cpgrams_appeal"
        assert verdict.recommended_next_step == expected_next

    def test_partial_replies_address_only_the_first_point(self) -> None:
        providers, _llm = fake_providers()

        verdict = check_closure("The drainage work will be taken up later.", POINTS,
                                providers=providers)  # fmt: skip

        assert [check.addressed for check in verdict.addresses_points] == [True, False]

    def test_unknown_replies_fall_back_to_a_generic_verdict(self) -> None:
        providers, _llm = fake_providers()

        assert check_closure("Something else.", [], providers=providers).verdict == "generic_reply"

    def test_the_prompt_fences_points_and_reply(self) -> None:
        providers, llm = fake_providers()

        check_closure("Under examination.", [], providers=providers)

        prompt = llm.calls[0].prompt
        assert f"<<<POINTS\n{NO_POINTS}\nPOINTS>>>" in prompt
        assert "<<<REPLY\nUnder examination.\nREPLY>>>" in prompt


EXPECTED_RTI = {
    "complete": (False, True, True, [True, True]),
    "section8_bare": (True, False, False, [False, False]),
    "section8_clause": (True, True, True, [False, False]),
    "partial": (False, True, True, [True, True, False]),
    "no_faa": (False, True, False, [True, True]),
    "late": (False, True, True, [True, True]),
    "vague_refusal": (True, False, False, [False, False]),
    "no_reply": (False, True, False, []),
}


class TestRtiReplyFixtures:
    def test_there_are_eight(self) -> None:
        assert sorted(str(item["id"]) for item in rti_fixtures()) == sorted(EXPECTED_RTI)

    @pytest.mark.parametrize("fixture", rti_fixtures(), ids=lambda item: str(item["id"]))
    def test_each_reply_is_read_as_scripted(self, fixture: dict[str, object]) -> None:
        refusal, reasons, faa, answered = EXPECTED_RTI[str(fixture["id"])]
        items = ["Item one.", "Item two.", "Item three."][: len(answered) or 2]
        providers, _llm = fake_providers()

        result = assess_rti_reply(str(fixture["text"]), items, providers=providers)

        assert (result.refusal, result.gives_reasons, result.faa_details_present) == (
            refusal,
            reasons,
            faa,
        )
        assert [check.addressed for check in result.addresses_items] == answered
        assert result.summary


class TestReadLetter:
    def test_a_marker_picks_the_fixture_text(self) -> None:
        providers, _llm = fake_providers()
        vision = FakeVision()
        chosen = Providers(llm=providers.llm, embedder=None, live=False, vision=(vision,))

        document = read_letter(b"\x89PNG....FIXTURE:under_examination", "image/png",
                               providers=chosen)  # fmt: skip

        assert document.text.startswith("The matter is under examination")
        assert vision.calls == [(33, "image/png")]

    def test_unreadable_photos_say_so(self) -> None:
        chosen = Providers(llm=(), embedder=None, live=False, vision=(FakeVision(),))

        document = read_letter(b"FIXTURE:unreadable", "image/jpeg", providers=chosen)

        assert document.readable is False

    def test_no_marker_reads_the_default_letter(self) -> None:
        chosen = Providers(llm=(), embedder=None, live=False, vision=(FakeVision(),))

        assert "forwarded" in read_letter(b"photo", "image/png", providers=chosen).text

    def test_needs_a_vision_provider(self) -> None:
        with pytest.raises(AIConfigurationError):
            read_letter(b"x", "image/png", providers=Providers(llm=(), embedder=None, live=False))

    def test_falls_back_and_fails_when_every_provider_fails(self) -> None:
        class Broken:
            name = "broken"

            def read(self, image: bytes, mime_type: str) -> DocumentText:
                raise ProviderError(self.name, "down", retryable=True)

        working = Providers(llm=(), embedder=None, live=False, vision=(Broken(), FakeVision()))
        assert read_letter(b"x", "image/png", providers=working).text

        broken = Providers(llm=(), embedder=None, live=False, vision=(Broken(),))
        with pytest.raises(AllProvidersFailedError):
            read_letter(b"x", "image/png", providers=broken)


class TestSniffImage:
    @pytest.mark.parametrize(
        ("data", "mime_type"),
        [
            (b"\x89PNG\r\n\x1a\n rest", "image/png"),
            (b"\xff\xd8\xff\xe0 jpeg", "image/jpeg"),
            (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        ],
    )
    def test_known_formats(self, data: bytes, mime_type: str) -> None:
        assert sniff_image(data) == mime_type

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            (b"", "No photo"),
            (b"%PDF-1.7", "JPEG, PNG or WebP"),
            (b"XXXX\x00\x00\x00\x00WEBP", "JPEG, PNG or WebP"),
            (b"\xff\xd8\xff" + b"0" * 2_100_000, "larger than 2 MB"),
        ],
    )
    def test_rejects(self, data: bytes, message: str) -> None:
        with pytest.raises(InvalidImageError, match=message):
            sniff_image(data)


class TestMaskKnown:
    def test_masks_whole_values_before_parts_and_restores_them(self) -> None:
        known = {"NAME": ["Ravi Kumar", "Ravi", "Kumar"], "ADDRESS": ["12 Station Road, Pune"]}
        text = "Shri Ravi  KUMAR of 12 Station Road, Pune. Kumar was told. Kumaran is not him."

        masked, vault = mask_known(text, known)

        assert masked == "Shri [NAME_0] of [ADDRESS_0]. [NAME_1] was told. Kumaran is not him."
        assert restore(masked, vault) == text

    def test_short_values_are_ignored(self) -> None:
        masked, vault = mask_known("Om is here", {"NAME": ["Om"]})

        assert masked == "Om is here"
        assert vault == {}
