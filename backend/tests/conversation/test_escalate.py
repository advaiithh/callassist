"""Tests for closure checks, RTI reply checks and the next-rung drafts."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from accounts.personal import PersonalDetails
from ai.fakes import load_fake_replies
from cases.models import Case, CaseCreate, CaseKind
from cases.repository import InMemoryCaseRepository
from cases.services import CaseEventCreate, CaseEventError, record_event
from conversation.escalate import (
    DEEMED_REFUSAL,
    NO_FAA_ORDER,
    build_next_draft,
    check_case_closure,
    check_case_reply,
    known_values,
)
from legal.escalation import Action, InvalidTransitionError
from tests.ai.conftest import fake_providers

NOW = datetime(2026, 12, 10, 5, 0, tzinfo=UTC)
TODAY = date(2026, 12, 10)
SECRETS = ("Ravi", "Kumar", "Station Road", "9876543210", "411001")
PERSONAL = PersonalDetails(
    full_name="Ravi Kumar", address="12 Station Road, Pune", pin_code="411001",
    phone="9876543210",
)  # fmt: skip


def reply_text(fixture_id: str, kind: str = "closure") -> str:
    return next(str(item["text"]) for item in load_fake_replies()[kind] if item["id"] == fixture_id)


@pytest.fixture
def repo() -> InMemoryCaseRepository:
    return InMemoryCaseRepository()


def make_case(  # noqa: PLR0913 - test builder with sensible defaults
    repo: InMemoryCaseRepository,
    kind: CaseKind = "grievance",
    events: tuple[tuple[str, str, str | None], ...] = (("file_grievance", "2026-11-01", "G/1"),),
    *,
    language: str = "en",
    level: str = "central",
    personal: bool = True,
    points: tuple[str, ...] = ("Ravi Kumar's pension stopped.", "Call 9876543210."),
) -> Case:
    record = repo.save_personal("u", PERSONAL) if personal else None
    case = repo.create_case(
        "u",
        CaseCreate.model_validate(
            {
                "kind": kind,
                "title": "Pension",
                "language": language,
                "government_level": level,
                "state": "Kerala" if level == "state" else None,
                "authority": "Department of Posts",
                "personal_ref": record.id if record else None,
                "points": list(points),
            }
        ),
    )
    for action, on, number in events:
        body = {"action": action, "on": on, **({"registration_no": number} if number else {})}
        case = record_event(case, CaseEventCreate.model_validate(body), now=NOW, today=TODAY)
    repo.save_case(case)
    return case


def assert_private(prompts: list[str]) -> None:
    for prompt in prompts:
        for secret in SECRETS:
            assert secret not in prompt, secret


class TestCheckClosure:
    def test_masks_the_citizen_labels_the_reply_and_decides_by_rule(
        self, repo: InMemoryCaseRepository
    ) -> None:
        case = make_case(repo)
        providers, llm = fake_providers()
        reply = f"Dear Shri Ravi Kumar, 12 Station Road, Pune. {reply_text('forwarded_state')}"

        result = check_case_closure(
            "u", case, reply, closed_on=date(2026, 11, 20), today=TODAY, now=NOW,
            repository=repo, providers=providers,
        )  # fmt: skip

        assert_private([call.prompt for call in llm.calls])
        assert "[NAME_0]" in llm.calls[0].prompt
        assert result.verdict.verdict == "transferred"
        assert result.verdict.addresses_points[0].point == "Ravi Kumar's pension stopped."
        assert result.decision.primary is Action.FILE_CPGRAMS_APPEAL
        assert result.decision.alternatives == (Action.FILE_RTI,)
        assert result.decision.verified is False  # the CPGRAMS appeal window is unconfirmed
        assert result.explanation.startswith("The grievance was forwarded")
        saved = repo.get_case("u", case.id)
        assert saved is not None
        assert saved.events[-1].action == "closure_checked"
        assert saved.events[-1].detail == "transferred"
        assert saved.events[-1].on == date(2026, 11, 20)
        assert saved.status == "GRIEVANCE_FILED"

    def test_after_a_cpgrams_appeal_the_next_step_is_rti(
        self, repo: InMemoryCaseRepository
    ) -> None:
        case = make_case(
            repo,
            events=(
                ("file_grievance", "2026-10-01", "G/1"),
                ("record_closure", "2026-10-20", None),
                ("file_cpgrams_appeal", "2026-10-25", None),
            ),
        )
        providers, _llm = fake_providers()

        result = check_case_closure(
            "u", case, reply_text("under_examination"), closed_on=None, today=TODAY, now=NOW,
            repository=repo, providers=providers,
        )  # fmt: skip

        assert result.decision.primary is Action.FILE_RTI

    def test_a_resolved_reply_suggests_closing_the_case(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()

        result = check_case_closure(
            "u", make_case(repo, personal=False), reply_text("fixed_road"), closed_on=None,
            today=TODAY, now=NOW, repository=repo, providers=providers,
        )  # fmt: skip

        assert result.decision.primary is Action.MARK_RESOLVED

    @pytest.mark.parametrize(
        ("closed_on", "error"),
        [(date(2026, 12, 11), "future"), (date(2026, 10, 1), "before the grievance")],
    )
    def test_bad_dates(self, repo: InMemoryCaseRepository, closed_on: date, error: str) -> None:
        providers, _llm = fake_providers()

        with pytest.raises(CaseEventError, match=error):
            check_case_closure(
                "u", make_case(repo), "Under examination.", closed_on=closed_on, today=TODAY,
                now=NOW, repository=repo, providers=providers,
            )  # fmt: skip

    def test_only_after_filing(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()

        with pytest.raises(InvalidTransitionError):
            check_case_closure(
                "u", make_case(repo, events=()), "x", closed_on=None, today=TODAY, now=NOW,
                repository=repo, providers=providers,
            )  # fmt: skip


RTI_EVENTS = (("file_rti", "2026-11-01", "R/9"),)


class TestCheckReply:
    def test_a_bare_section_8_refusal_gets_grounds_and_a_first_appeal(
        self, repo: InMemoryCaseRepository
    ) -> None:
        case = make_case(repo, "rti_application", RTI_EVENTS, language="hi")
        providers, llm = fake_providers()

        result = check_case_reply(
            "u", case, f"To Ravi Kumar. {reply_text('section8_bare', 'rti')}",
            reply_on=date(2026, 11, 20), today=TODAY, now=NOW, repository=repo,
            providers=providers,
        )  # fmt: skip

        assert_private([call.prompt for call in llm.calls])
        assert result.review.codes == (
            "refusal_without_clause",
            "refusal_without_reasons",
            "missing_faa_details",
        )
        assert result.first_appeal_last_day == date(2026, 12, 20)
        assert result.draft is not None
        assert result.draft.kind == "first_appeal"
        assert "Section 19(1)" in result.draft.english_full
        assert "without naming the specific clause" in result.draft.english_full
        assert "20-11-2026" not in result.draft.english_full  # summary comes from the reply
        assert "01-11-2026, R/9" in result.draft.english_full
        assert "Ravi Kumar" in result.draft.native_full
        assert result.draft.native_full.startswith("(Hindi)")
        saved = repo.get_case("u", case.id)
        assert saved is not None
        assert saved.events[-1].action == "reply_checked"
        assert saved.events[-1].detail.startswith("refusal_without_clause")

    def test_no_reply_is_a_deemed_refusal(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, "rti_application", RTI_EVENTS)
        providers, llm = fake_providers()

        result = check_case_reply(
            "u", case, "", reply_on=None, today=TODAY, now=NOW, repository=repo,
            providers=providers,
        )  # fmt: skip

        assert result.review.codes == ("no_reply",)
        assert result.draft is not None
        assert "No reply was received." in result.draft.english_full
        assert "deemed a refusal" in result.draft.english_full
        assert llm.calls == []  # nothing to read; the English letter needs no translation

    def test_a_good_reply_needs_no_appeal(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, "rti_application", RTI_EVENTS)
        providers, _llm = fake_providers()

        result = check_case_reply(
            "u", case, reply_text("complete", "rti"), reply_on=date(2026, 11, 20), today=TODAY,
            now=NOW, repository=repo, providers=providers,
        )  # fmt: skip

        assert result.review.codes == ()
        assert result.draft is None
        saved = repo.get_case("u", case.id)
        assert saved is not None
        assert saved.events[-1].detail == "no_problems"

    def test_a_late_reply_is_flagged_from_the_dates(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, "rti_application", RTI_EVENTS, points=())
        providers, _llm = fake_providers()

        result = check_case_reply(
            "u", case, reply_text("late", "rti"), reply_on=date(2026, 12, 5), today=TODAY,
            now=NOW, repository=repo, providers=providers,
        )  # fmt: skip

        assert result.review.codes == ("late_reply",)

    def test_bad_dates_and_stages(self, repo: InMemoryCaseRepository) -> None:
        providers, _llm = fake_providers()
        rti = make_case(repo, "rti_application", RTI_EVENTS)

        with pytest.raises(CaseEventError, match="before the application"):
            check_case_reply(
                "u", rti, "x", reply_on=date(2026, 10, 1), today=TODAY, now=NOW,
                repository=repo, providers=providers,
            )  # fmt: skip
        with pytest.raises(CaseEventError, match="future"):
            check_case_reply(
                "u", rti, "x", reply_on=date(2026, 12, 25), today=TODAY, now=NOW,
                repository=repo, providers=providers,
            )  # fmt: skip
        with pytest.raises(InvalidTransitionError):
            check_case_reply(
                "u", make_case(repo), "x", reply_on=None, today=TODAY, now=NOW,
                repository=repo, providers=providers,
            )  # fmt: skip


class TestNextDraft:
    def test_cpgrams_appeal_from_the_timeline(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(
            repo,
            events=(("file_grievance", "2026-11-01", "DOPPW/E/2026/7"),
                    ("record_closure", "2026-11-20", None)),
        )  # fmt: skip

        draft = build_next_draft(
            "u", case, "cpgrams_appeal", reasons=["The grievance was only forwarded."],
            repository=repo, providers=fake_providers()[0],
        )  # fmt: skip

        text = draft.english_full
        assert "Nodal Appellate Authority" in text
        assert "registration number DOPPW/E/2026/7, filed on 01-11-2026" in text
        assert "was closed on 20-11-2026" in text
        assert "1. The grievance was only forwarded." in text
        assert "Ravi Kumar" in text
        assert draft.kind == "cpgrams_appeal"
        assert draft.warnings == []

    def test_rti_on_the_grievance_asks_for_the_file_notings(
        self, repo: InMemoryCaseRepository
    ) -> None:
        case = make_case(repo, events=(("file_grievance", "2026-11-01", "DARPG/E/1"),))

        draft = build_next_draft(
            "u", case, "rti_on_grievance", repository=repo, providers=fake_providers()[0]
        )

        assert (
            "Certified copies of the file notings, correspondence and action taken report on "
            "grievance registration no. DARPG/E/1."
        ) in draft.english_full
        assert "Section 6(1)" in draft.english_full
        assert "Rs 10" in draft.english_full
        assert draft.english_portal.startswith("Please provide the following information")
        assert draft.portal_length <= 3000
        assert draft.kind == "rti_application"

    def test_first_appeal_defaults_to_a_deemed_refusal(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, "rti_application", RTI_EVENTS)

        draft = build_next_draft(
            "u", case, "first_appeal", repository=repo, providers=fake_providers()[0]
        )

        assert DEEMED_REFUSAL in draft.english_full
        assert "No reply was received." in draft.english_full

    @pytest.mark.parametrize(
        ("level", "commission"),
        [("central", "Central Information Commission"),
         ("state", "State Information Commission, Kerala")],
    )  # fmt: skip
    def test_second_appeal_goes_to_the_right_commission(
        self, repo: InMemoryCaseRepository, level: str, commission: str
    ) -> None:
        case = make_case(
            repo, "rti_application",
            (("file_rti", "2026-10-01", "R/1"), ("file_first_appeal", "2026-11-05", None)),
            level=level,
        )  # fmt: skip

        draft = build_next_draft(
            "u", case, "second_appeal", repository=repo, providers=fake_providers()[0]
        )

        assert commission in draft.english_full
        assert "Section 19(3)" in draft.english_full
        assert NO_FAA_ORDER in draft.english_full
        assert "6. First appeal date:\n05-11-2026" in draft.english_full

    def test_translation_never_sees_the_citizen(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, language="ta",
                         events=(("file_grievance", "2026-11-01", "G/1"),
                                 ("record_closure", "2026-11-20", None)))  # fmt: skip
        providers, llm = fake_providers()

        reason = "Ravi Kumar was told to wait at 12 Station Road."
        draft = build_next_draft(
            "u", case, "cpgrams_appeal", reasons=[reason], repository=repo, providers=providers
        )

        assert_private([call.prompt for call in llm.calls])
        assert draft.native_full.startswith("(Tamil)")
        assert "Ravi Kumar was told to wait at 12 Station Road." in draft.native_full

    def test_warns_about_missing_numbers_and_details(self, repo: InMemoryCaseRepository) -> None:
        case = make_case(repo, personal=False, events=(("file_grievance", "2026-11-01", None),))

        draft = build_next_draft(
            "u", case, "rti_on_grievance", repository=repo, providers=fake_providers()[0]
        )

        assert "Add the grievance registration number before you file." in draft.warnings
        assert "Add your name and address before you file." in draft.warnings

    def test_drafts_must_fit_the_stage(self, repo: InMemoryCaseRepository) -> None:
        with pytest.raises(InvalidTransitionError):
            build_next_draft(
                "u", make_case(repo), "second_appeal", repository=repo,
                providers=fake_providers()[0],
            )  # fmt: skip


def test_known_values_split_the_address_into_useful_parts() -> None:
    record = InMemoryCaseRepository().save_personal("u", PERSONAL)

    known = known_values(record)

    assert known["NAME"] == ["Ravi Kumar", "Ravi", "Kumar"]
    assert known["ADDRESS"] == ["12 Station Road, Pune", "12 Station Road"]
    assert known_values(None) == {}
