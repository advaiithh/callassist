"""The committed datasets are complete and consistent; broken ones are refused clearly."""

from __future__ import annotations

import json
from collections import Counter
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from evaluation.datasets import (
    DATASETS,
    LANGUAGES,
    REPO_ROOT,
    DatasetError,
    ExpectedExtraction,
    fingerprint,
    load_audio_items,
    load_closure_cases,
    load_scenarios,
    load_text_items,
)


class TestCommittedDatasets:
    def test_sixty_scenarios_in_five_languages(self) -> None:
        items = load_text_items()

        assert len(load_scenarios()) == 60
        assert len(items) == 300
        assert Counter(item.language for item in items) == dict.fromkeys(LANGUAGES, 60)
        assert all(item.reference_transcript.strip() for item in items)

    def test_expectations_follow_the_scoring_rules(self) -> None:
        for scenario in load_scenarios():
            scored = scenario.expected_extraction.scored()
            kind = scored["request_type"]
            if kind == "excluded":
                assert "authority" not in scored
                assert "government_level" not in scored
            elif scored["government_level"] == "state":
                assert scored["state"]
                assert scored["authority"] is None
            else:
                assert scored["authority"], scenario.id
                assert scored["state"] is None
            if scored["life_or_liberty"]:
                assert kind == "rti_application"

    def test_every_kind_of_request_is_covered(self) -> None:
        kinds = Counter(s.expected_extraction.request_type for s in load_scenarios())
        assert set(kinds) == {
            "grievance",
            "rti_application",
            "first_appeal",
            "second_appeal",
            "cpgrams_appeal",
            "excluded",
        }

    def test_no_item_is_marked_reviewed_before_the_owner_reviews_it(self) -> None:
        assert not any(item.reviewed for item in load_text_items())
        assert not any(case.reviewed for case in load_closure_cases())

    def test_audio_manifest_plans_100_clips_with_matching_references(self) -> None:
        clips = load_audio_items()
        texts = {(item.scenario, item.language): item for item in load_text_items()}

        assert len(clips) == 100
        assert Counter(clip.language for clip in clips) == dict.fromkeys(LANGUAGES, 20)
        for clip in clips:
            text = texts[(clip.scenario, clip.language)]
            assert clip.reference_transcript == text.reference_transcript
            assert clip.audio_path is not None
            assert clip.audio_path.suffix == ".wav"
        assert len(load_audio_items(languages=["hi"])) == 20

    def test_recording_checklist_lists_every_clip_with_its_sentence(self) -> None:
        checklist = (REPO_ROOT / "eval" / "RECORDING_CHECKLIST.md").read_text("utf-8")
        for clip in load_audio_items():
            assert clip.audio_path is not None
            name = clip.audio_path.relative_to(DATASETS / "audio").as_posix()
            assert f"| `{name}` |" in checklist
            assert clip.reference_transcript in checklist

    def test_closure_set_includes_every_scripted_fixture_verbatim(self) -> None:
        fixtures_file = resources.files("ai").joinpath("fake_data", "replies.json")
        fixtures = json.loads(fixtures_file.read_text(encoding="utf-8"))["closure"]
        cases = {case.id: case for case in load_closure_cases()}

        assert len(cases) == 25
        for fixture in fixtures:
            assert cases[fixture["id"]].reply == fixture["text"]
            assert cases[fixture["id"]].expected_verdict == fixture["verdict"]

    def test_fingerprint_is_short_and_stable(self) -> None:
        first = fingerprint()
        assert len(first) == 12
        assert first == fingerprint()


SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "e01",
        "reference_english": "My pension has stopped.",
        "expected_extraction": {
            "request_type": "grievance",
            "exclusion_reason": None,
            "state": None,
            "life_or_liberty": False,
            "government_level": "central",
            "authority": "Department of Pension and Pensioners' Welfare",
        },
        "reviewed": True,
    },
    {
        "id": "e02",
        "reference_english": "My court case is pending.",
        "expected_extraction": {"request_type": "excluded", "exclusion_reason": "court"},
    },
]


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf-8")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A tiny, valid dataset tree."""
    _write(tmp_path / "text" / "scenarios.jsonl", SCENARIOS)
    for code in LANGUAGES[1:]:
        rows: list[dict[str, Any]] = [
            {"id": "e01", "reference_transcript": f"{code} pension", "reviewed": True},
            {"id": "e02", "reference_transcript": f"{code} court"},
        ]
        _write(tmp_path / "text" / f"{code}.jsonl", rows)
    clip = {"id": "a001", "scenario": "e01", "language": "hi",
            "audio_path": "clips/hi/e01.wav", "condition": "quiet"}  # fmt: skip
    _write(tmp_path / "audio" / "manifest.jsonl", [clip])
    case = {"id": "c1", "points": ["Pension stopped."], "reply": "Paid.",
            "expected_verdict": "resolved"}  # fmt: skip
    _write(tmp_path / "closure" / "closure.jsonl", [case])
    return tmp_path


class TestLoading:
    def test_records_take_the_documented_shape(self, root: Path) -> None:
        items = load_text_items(root, ["en", "hi"])

        assert [item.id for item in items] == ["e01-en", "e02-en", "e01-hi", "e02-hi"]
        english, hindi = items[0], items[2]
        assert english.reference_transcript == english.reference_english
        assert hindi.reference_transcript == "hi pension"
        assert hindi.reference_english == "My pension has stopped."
        assert hindi.reviewed is True
        assert items[3].reviewed is False

    def test_unset_fields_are_not_scored(self, root: Path) -> None:
        excluded = load_scenarios(root)[1].expected_extraction.scored()
        assert excluded == {"request_type": "excluded", "exclusion_reason": "court"}

    def test_audio_items_carry_their_paths(self, root: Path) -> None:
        (clip,) = load_audio_items(root)
        assert clip.id == "a001"
        assert clip.audio_path == root / "audio" / "clips" / "hi" / "e01.wav"
        assert clip.condition == "quiet"
        assert load_audio_items(root, ["ta"]) == []

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(DatasetError, match="missing dataset file"):
            load_scenarios(tmp_path)

    def test_malformed_line_names_the_line(self, root: Path) -> None:
        path = root / "closure" / "closure.jsonl"
        path.write_text(path.read_text("utf-8") + "\n{not json}\n", "utf-8")
        with pytest.raises(DatasetError, match=r"closure.jsonl line 3"):
            load_closure_cases(root)

    def test_repeated_id(self, root: Path) -> None:
        _write(root / "text" / "scenarios.jsonl", [SCENARIOS[0], SCENARIOS[0]])
        with pytest.raises(DatasetError, match="repeats an id"):
            load_scenarios(root)

    def test_translation_must_cover_every_scenario(self, root: Path) -> None:
        _write(root / "text" / "ta.jsonl", [{"id": "e01", "reference_transcript": "x"}])
        with pytest.raises(DatasetError, match=r"ta\.jsonl does not match .*missing \['e02'\]"):
            load_text_items(root, ["ta"])

    def test_unknown_language(self, root: Path) -> None:
        with pytest.raises(DatasetError, match="unknown language"):
            load_text_items(root, ["xx"])

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"authority": "Ministry of Magic"}, "allowed authority"),
            ({"state": "bihar"}, "canonical name"),
            ({"request_type": "excluded"}, "exclusion_reason must be set"),
        ],
    )
    def test_bad_expectations(self, change: dict[str, Any], message: str) -> None:
        values = {"request_type": "grievance", **change}
        with pytest.raises(ValueError, match=message):
            ExpectedExtraction.model_validate(values)

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"audio_path": "../../secrets.wav"}, "manifest.jsonl line 1"),
            ({"scenario": "e99"}, "unknown scenario e99"),
            ({"language": "xx"}, "unknown language"),
        ],
    )
    def test_bad_audio_entries(self, root: Path, change: dict[str, str], message: str) -> None:
        clip = {"id": "a001", "scenario": "e01", "language": "hi",
                "audio_path": "clips/hi/e01.wav", "condition": "quiet", **change}  # fmt: skip
        _write(root / "audio" / "manifest.jsonl", [clip])
        with pytest.raises(DatasetError, match=message):
            load_audio_items(root)

    def test_unknown_verdict(self, root: Path) -> None:
        case = {"id": "c1", "points": ["x"], "reply": "y", "expected_verdict": "fixed"}
        _write(root / "closure" / "closure.jsonl", [case])
        with pytest.raises(DatasetError, match="verdict must be one of"):
            load_closure_cases(root)
