"""The 25 golden conversation scenarios (fake AI), from first words to final drafts.

For every scenario the citizen also speaks a phone number and an Aadhaar
number, and later types their personal details. The test proves:

* the request type, channel and number of follow-up questions;
* the draft contains the required section text;
* RTI portal text is at most 3,000 allowed characters;
* **nothing personal reaches the (spied) LLM**, in any prompt;
* the personal details do appear in the final English and native letters.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from accounts.personal import PersonalDetails
from ai.redact import verhoeff_check_digit
from cases.repository import InMemoryCaseRepository
from conversation.engine import ConversationError, analyze, draft
from legal import rules
from tests.ai.conftest import fake_providers

AADHAAR = "34567890123" + verhoeff_check_digit("34567890123")
SPOKEN_PHONE = "9876501234"
SPOKEN_EXTRA = f" My phone is {SPOKEN_PHONE} and my Aadhaar is {AADHAAR}."
FOLLOW_UP_ANSWER = "It happened this year."

PERSONAL = PersonalDetails(
    full_name="Kamala Sundaram",
    address="7 Lake View Street, Madurai",
    pin_code="625002",
    phone="+91 9812345678",
    email="kamala@example.net",
)
SECRETS = (
    "Kamala", "Sundaram", "Lake View", "625002", "9812345678", "kamala@example.net",
    SPOKEN_PHONE, AADHAAR,
)  # fmt: skip

REQUIRED_TEXT = {
    "grievance": "Description of the grievance",
    "rti_application": "Section 6(1)",
    "first_appeal": "Section 19(1)",
    "second_appeal": "Section 19(3)",
    "cpgrams_appeal": "Nodal Appellate Authority",
}
PORTAL_ALLOWED = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789\n"
    + rules.PORTAL_ALLOWED_PUNCTUATION
)


@dataclass(frozen=True)
class Golden:
    id: str
    text: str
    language: str
    request_type: str
    channel: str
    follow_ups: int
    drafts: int = 1


GOLDEN = [
    Golden("court_case", "My land case is pending in court and the other side keeps delaying.", "en", "excluded", "legal_aid", 0, 0),
    Golden("employee_transfer", "I am a government clerk and my transfer order is unfair.", "en", "excluded", "departmental", 0, 0),
    Golden("religious_matter", "The temple committee in our village is misusing funds.", "en", "excluded", "legal_aid", 0, 0),
    Golden("first_appeal_no_reply", "I got no reply to my RTI from the railway office and want to appeal.", "en", "first_appeal", "rti_online", 0),
    Golden("second_appeal_cic", "The appellate authority did not decide in 45 days, so I want a second appeal.", "en", "second_appeal", "cic", 0),
    Golden("cpgrams_appeal_closed", "My grievance was closed but nothing was done.", "en", "cpgrams_appeal", "cpgrams", 0),
    Golden("mgnrega_two_subjects", "I want MGNREGA wage records and the PMAY-G house list for my village.", "en", "rti_application", "rti_online", 1, 2),
    Golden("land_records", "I want copies of the mutation done in my land record.", "en", "rti_application", "state_rti_portal", 2),
    Golden("school_admission_rti", "I want the school admission list of the Kendriya Vidyalaya.", "en", "rti_application", "rti_online", 0),
    Golden("water_supply_rti", "हमारी कॉलोनी में पानी की सप्लाई के रिकॉर्ड चाहिए।", "hi", "rti_application", "state_rti_portal", 1),
    Golden("road_spending_rti", "எங்கள் தெருவில் சாலை பழுது பார்க்க செலவான பணத்தின் விவரம் வேண்டும்.", "ta", "rti_application", "state_rti_portal", 1),
    Golden("pension_stopped", "मेरी पेंशन मार्च से बंद है।", "hi", "grievance", "cpgrams", 1),
    Golden("provident_fund", "My provident fund claim is pending for months.", "en", "grievance", "cpgrams", 0),
    Golden("scholarship_delay", "My scholarship has not come.", "en", "grievance", "cpgrams", 2),
    Golden("potholes", "Our road has many potholes.", "en", "grievance", "state_grievance_portal", 1),
    Golden("police_inaction", "The police did not act on my theft complaint.", "en", "grievance", "state_grievance_portal", 1),
    Golden("hospital_negligence", "The hospital refused to treat my mother.", "en", "grievance", "cpgrams", 2),
    Golden("passport_delay", "My passport is not issued yet.", "en", "grievance", "cpgrams", 1),
    Golden("train_refund", "I did not get my ticket refund for the cancelled train.", "en", "grievance", "cpgrams", 0),
    Golden("lpg_subsidy", "My LPG subsidy has stopped.", "en", "grievance", "cpgrams", 1),
    Golden("pm_kisan", "My PM Kisan money has not come.", "en", "grievance", "cpgrams", 0),
    Golden("aadhaar_update", "My Aadhaar update for a new address keeps getting rejected.", "en", "grievance", "cpgrams", 0),
    Golden("bank_loan", "The bank loan under Mudra is not sanctioned.", "en", "grievance", "cpgrams", 1),
    Golden("electricity_bill", "My electricity bill is too high.", "en", "grievance", "state_grievance_portal", 1),
    Golden("ration_card", "எனக்கு ரேஷன் அட்டை இன்னும் வரவில்லை.", "ta", "grievance", "cpgrams", 2),
]  # fmt: skip


def test_there_are_25_distinct_scenarios() -> None:
    assert len(GOLDEN) == 25
    assert len({golden.id for golden in GOLDEN}) == 25


@pytest.mark.parametrize("golden", GOLDEN, ids=lambda golden: golden.id)
def test_golden_scenario(golden: Golden) -> None:
    providers, llm = fake_providers()
    repository = InMemoryCaseRepository()
    uid = f"citizen-{golden.id}"

    result = analyze(
        uid, golden.text + SPOKEN_EXTRA, golden.language, repository=repository, providers=providers
    )
    asked = 0
    while result.next_question is not None:
        asked += 1
        assert result.next_question.text, "every question is translated"
        result = analyze(
            uid, FOLLOW_UP_ANSWER, golden.language, session_id=result.session.id,
            repository=repository, providers=providers,
        )  # fmt: skip

    assert result.extraction.request_type == golden.request_type
    assert result.route.channel.value == golden.channel
    assert asked == golden.follow_ups
    assert result.session.state == "CONFIRMING"

    if golden.request_type == "excluded":
        assert result.excluded is True
        with pytest.raises(ConversationError):
            draft(uid, result.session.id, repository=repository, providers=providers)
    else:
        record = repository.save_personal(uid, PERSONAL)
        outcome = draft(
            uid,
            result.session.id,
            personal_ref=record.id,
            repository=repository,
            providers=providers,
        )

        assert len(outcome.drafts) == golden.drafts
        for document in outcome.drafts:
            assert REQUIRED_TEXT[golden.request_type] in document.english_full
            assert "Kamala Sundaram" in document.english_full
            assert "Kamala Sundaram" in document.native_full
            assert "+91 9812345678" in document.english_full
            assert "625002" in document.english_full
            assert "[APPLICANT_" not in document.english_full + document.native_full
            assert document.portal_length <= rules.PORTAL_TEXT_LIMIT
            if golden.channel in ("rti_online", "state_rti_portal"):
                assert set(document.english_portal) <= PORTAL_ALLOWED
        if golden.language != "en":
            assert outcome.drafts[0].native_full != outcome.drafts[0].english_full

    prompts = "\n".join(call.prompt for call in llm.calls)
    for secret in SECRETS:
        assert secret not in prompts, f"{secret!r} reached the LLM"
    assert "[AADHAAR_0]" in prompts, "the spoken Aadhaar number was masked"
    assert "[PHONE_0]" in prompts, "the spoken phone number was masked"
