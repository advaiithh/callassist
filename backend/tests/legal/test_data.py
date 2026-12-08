"""The JSON reference data is valid, complete and searchable."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from legal.data import (
    Authority,
    authority_names,
    find_language,
    find_state,
    load_authorities,
    load_cpgrams_config,
    load_languages,
    load_states,
    search_authorities,
)

SCHEDULED = {
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "ks", "kok", "mai", "ml", "mni", "mr", "ne",
    "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}  # fmt: skip


def test_all_22_scheduled_languages_plus_english() -> None:
    languages = load_languages()
    scheduled = {language.code for language in languages if language.scheduled}

    assert scheduled == SCHEDULED
    assert find_language("en") is not None
    assert find_language("xx") is None


def test_language_probe_flags_start_false() -> None:
    assert not any(language.gemini_asr_tested for language in load_languages())
    assert not any(language.gemini_tts_supported for language in load_languages())


def test_right_to_left_scripts() -> None:
    rtl = {language.code for language in load_languages() if language.direction == "rtl"}

    assert rtl == {"ks", "sd", "ur"}


def test_28_states_and_8_union_territories() -> None:
    states = load_states()

    assert sum(state.kind == "state" for state in states) == 28
    assert sum(state.kind == "union_territory" for state in states) == 8
    assert len({state.id for state in states}) == len(states)


def test_no_state_value_is_verified_and_no_fee_is_guessed() -> None:
    assert all(state.verified is False for state in load_states())
    assert all(state.rti_fee_rupees is None for state in load_states())


def test_every_state_has_its_own_commission() -> None:
    for state in load_states():
        if state.kind == "state":
            assert state.has_own_commission, state.name


@pytest.mark.parametrize("query", ["Tamil Nadu", "tamil-nadu", " TAMIL  nadu "])
def test_find_state_ignores_case_and_punctuation(query: str) -> None:
    state = find_state(query)

    assert state is not None
    assert state.id == "tamil-nadu"


@pytest.mark.parametrize("query", [None, "", "Atlantis"])
def test_find_state_misses(query: str | None) -> None:
    assert find_state(query) is None


def test_authorities_are_unique_and_central() -> None:
    authorities = load_authorities()

    assert len(authority_names()) == len(authorities) >= 50
    assert all(authority.level == "central" for authority in authorities)


def test_keyword_search_ranks_the_right_authority_first() -> None:
    assert search_authorities("My pension stopped and the PPO is lost")[0].short_name == "DoPPW"
    assert search_authorities("ration card not issued at the fair price shop")[0].short_name == (
        "DFPD"
    )
    assert search_authorities("train ticket refund")[0].name == "Ministry of Railways"


def test_search_always_returns_a_full_shortlist() -> None:
    assert len(search_authorities("nothing matches this at all", limit=25)) == 25
    assert len(search_authorities("pension", limit=3)) == 3


def test_keywords_must_be_lower_case() -> None:
    with pytest.raises(ValidationError, match="lower case"):
        Authority(
            name="Ministry of Examples",
            short_name="MoE",
            parent=None,
            level="central",
            keywords=("Pension",),
        )


def test_cpgrams_appeal_window_is_unknown_and_unverified() -> None:
    config = load_cpgrams_config()

    assert config.appeal_filing_window_days is None
    assert config.verified is False
