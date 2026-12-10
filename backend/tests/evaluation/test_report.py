"""Report metrics and rendering, from hand-built runs (no AI involved)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from evaluation.datasets import EvalItem, load_closure_cases, load_text_items
from evaluation.report import (
    DatasetStatus,
    EvalRun,
    closure_accuracy,
    commentary,
    headline,
    latency_by_stage,
    render_json,
    render_markdown,
    routing_score,
    speech_scores,
    translation_scores,
    write_report,
)
from evaluation.runner import ClosureOutcome, PipelineOutcome, SpeechOutcome, TextOutcome

PENSION = "Department of Pension and Pensioners' Welfare"


def item(item_id: str) -> EvalItem:
    return next(entry for entry in load_text_items() if entry.id == item_id)


def perfect(item_id: str, **changes: object) -> TextOutcome:
    """An outcome that predicts exactly what the item expects."""
    entry = item(item_id)
    expected = entry.expected_extraction
    outcome = TextOutcome(
        item=entry,
        predicted=expected.scored(),
        ranked=[expected.authority] if expected.authority else [],
        route_ok=True,
        seconds={"extract": 1.0},
    )
    return replace(outcome, **changes)  # type: ignore[arg-type]


def status(*, reviewed: bool = False) -> DatasetStatus:
    return DatasetStatus(
        fingerprint="abc123def456",
        scenarios=60,
        scenarios_reviewed=60 if reviewed else 0,
        translations=240,
        translations_reviewed=240 if reviewed else 0,
        closure=25,
        closure_reviewed=0,
        clips_listed=100,
        clips_recorded=2,
    )


def run(mode: str = "fake", **parts: object) -> EvalRun:
    result = EvalRun(
        mode=mode,
        run_date=date(2026, 12, 10),
        models={"Gemini model": "gemini-x"} if mode == "live" else {"providers": "scripted fakes"},
        status=status(reviewed=bool(parts.pop("reviewed", False))),
        languages=["en", "hi"],
    )
    for name, value in parts.items():
        setattr(result, name, value)
    return result


def closure(case_id: str, verdict: str | None, error: str | None = None) -> ClosureOutcome:
    case = next(case for case in load_closure_cases() if case.id == case_id)
    return ClosureOutcome(case=case, verdict=verdict, seconds=None if error else 2.0, error=error)


class TestMetrics:
    def test_speech_scores_per_language_and_provider(self) -> None:
        hindi = item("e01-hi")
        words = hindi.reference_transcript.split()
        outcomes = [
            SpeechOutcome(item=hindi, provider="gemini", transcript=hindi.reference_transcript),
            SpeechOutcome(item=hindi, provider="groq", transcript=" ".join(words[1:])),
            SpeechOutcome(item=hindi, provider="groq", error="ProviderError: down"),
        ]

        scores = speech_scores(outcomes)

        assert scores[("hi", "gemini")].wer == 0.0
        assert scores[("hi", "groq")].wer == pytest.approx(1 / len(words))
        assert scores[("hi", "groq")].clips == 1

    def test_translation_scores_skip_english_and_missing_directions(self) -> None:
        hindi = item("e01-hi")
        outcomes = [
            perfect("e01-en"),
            perfect("e01-hi", to_english=hindi.reference_english),
        ]

        scores = translation_scores(outcomes)

        assert list(scores) == ["hi"]
        assert scores["hi"].into_english == 100.0
        assert scores["hi"].from_english is None
        assert scores["hi"].items == 1

    def test_routing_counts_authority_only_where_one_is_expected(self) -> None:
        outcomes = [
            perfect("e01-en"),
            perfect("e02-en", ranked=["Department of Posts", "Ministry of Railways"]),
            perfect("e24-en", route_ok=False),  # a state matter: no central authority
        ]

        score = routing_score(outcomes)

        assert score.top1 == 0.5
        assert score.top3 == 1.0
        assert score.route == pytest.approx(2 / 3)
        assert (score.with_authority, score.items) == (2, 3)

    def test_closure_accuracy_counts_failures_as_misses(self) -> None:
        outcomes = [
            closure("fixed_road", "resolved"),
            closure("disposed", "resolved"),
            closure("blank", None, "InvalidAIOutputError: bad"),
        ]
        assert closure_accuracy(outcomes) == pytest.approx(1 / 3)

    def test_latency_and_headline(self) -> None:
        result = run(
            text=[perfect("e01-en"), perfect("e02-en", seconds={"extract": 3.0})],
            closure=[closure("fixed_road", "resolved")],
            speech=[
                SpeechOutcome(item=item("e01-hi"), provider="fake", transcript="x", seconds=0.5)
            ],
            pipeline=[
                PipelineOutcome(item_id="e01-en", language="en", path="typed", seconds=4.0),
                PipelineOutcome(item_id="a001", language="hi", path="spoken", seconds=12.0),
                PipelineOutcome(item_id="a002", language="hi", path="spoken", error="boom"),
            ],
        )

        stages = latency_by_stage(result)
        top = headline(result)

        assert set(stages) == {
            "extract",
            "closure_check",
            "transcribe (fake)",
            "first draft, typed",
            "first draft, spoken",
        }
        assert stages["extract"].p50 == 2.0
        assert stages["first draft, spoken"].count == 1
        assert top.extraction_f1 == 1.0
        assert (top.top1, top.top3, top.route_accuracy) == (1.0, 1.0, 1.0)
        assert (top.typed_p95, top.spoken_p95) == (4.0, 12.0)
        assert top.wer == {"hi": 1.0}


class TestMarkdown:
    def test_fake_runs_are_labelled_plumbing_checks(self) -> None:
        text = render_markdown(run(text=[perfect("e01-en")]))

        assert text.startswith("# Evaluation report: 2026-12-10 (fake mode)")
        assert "Plumbing check, not a quality measurement" in text
        assert "## Headline (fake mode: plumbing only)" in text
        assert "`AI_MODE=fake`" in text
        assert "No clips recorded yet" in text
        assert "No translations were run." in text
        assert "## Errors\n\nNone." in text
        assert "2 of 100 audio clips recorded" in text

    def test_live_runs_name_their_models_and_list_failures(self) -> None:
        hindi = item("e01-hi")
        failures = [
            perfect("e02-en", predicted={}, ranked=[], error=f"ProviderError: {n}|x")
            for n in range(30)
        ]
        result = run(
            "live",
            text=[
                perfect("e01-en"),
                perfect("e01-hi", to_english=hindi.reference_english),
                *failures,
            ],
            closure=[closure("fixed_road", "generic_reply")],
            speech=[
                SpeechOutcome(
                    item=hindi,
                    provider="gemini",
                    transcript=hindi.reference_transcript,
                    seconds=1.0,
                )
            ],
        )

        text = render_markdown(result)

        assert "(live)" in text
        assert "Gemini model: `gemini-x`" in text
        assert "Measured against the live providers" in text
        assert "| Hindi | gemini | 0.0% | 0.0% | 1 |" in text
        assert "| `fixed_road` | resolved | generic_reply |" in text
        assert "30 call(s) failed" in text
        assert "ProviderError: 0/x" in text  # table pipes are escaped
        assert "... and 5 more in the JSON file." in text


class TestCommentary:
    def test_provisional_weak_fields_and_closure_mistakes(self) -> None:
        notes = "\n".join(
            commentary(
                run(
                    text=[
                        perfect("e01-en"),
                        perfect("e01-hi", predicted={"request_type": "rti_application"}),
                    ],
                    closure=[closure("disposed", "resolved")],
                )
            )
        )

        assert "treat these numbers as provisional" in notes
        assert "weakest in Hindi (micro-F1 0.00) and strongest in English (1.00)" in notes
        assert "Fields below 0.80 F1: `request_type`" in notes
        assert "reads `generic_reply` as `resolved` (1x)" in notes
        assert "No journeys to first draft were timed." in notes
        assert "Speech is not measured" in notes

    def test_clean_reviewed_run(self) -> None:
        result = run(
            reviewed=True,
            text=[perfect("e01-en")],
            speech=[SpeechOutcome(item=item("e01-hi"), provider="fake", transcript="x")],
            pipeline=[PipelineOutcome(item_id="a1", language="hi", path="spoken", seconds=3.0)],
        )

        notes = "\n".join(commentary(result))

        assert "provisional" not in notes
        assert "Every field reaches at least 0.80 F1." in notes
        assert "p95 3.00 s, within the 10 s target" in notes

    @pytest.mark.parametrize(
        ("journey", "expected"),
        [
            (
                PipelineOutcome(item_id="a1", language="hi", path="spoken", seconds=11.0),
                "over the 10 s target",
            ),
            (
                PipelineOutcome(item_id="e1", language="en", path="typed", seconds=2.0),
                "Typed message to first draft: p95 2.00 s",
            ),
        ],
    )
    def test_latency_notes(self, journey: PipelineOutcome, expected: str) -> None:
        assert expected in "\n".join(commentary(run(pipeline=[journey])))


class TestFiles:
    def test_json_and_file_names(self, tmp_path: Path) -> None:
        fake = run(text=[perfect("e01-en")], closure=[closure("fixed_road", "resolved")])

        path = write_report(fake, tmp_path / "reports")

        assert path.name == "2026-12-10-fake.md"
        data = json.loads((tmp_path / "reports" / "2026-12-10-fake.json").read_text("utf-8"))
        assert data["mode"] == "fake"
        assert data["text"][0]["predicted"]["authority"] == PENSION
        assert data["closure"][0]["verdict"] == "resolved"
        assert write_report(run("live"), tmp_path).name == "2026-12-10.md"
        assert b"\r\n" not in path.read_bytes()

    def test_json_lists_every_kind_of_outcome(self) -> None:
        result = run(
            speech=[SpeechOutcome(item=item("e01-hi"), provider="fake", transcript="x")],
            pipeline=[PipelineOutcome(item_id="a1", language="hi", path="spoken", seconds=1.0)],
        )

        data = json.loads(render_json(result))

        assert data["speech"][0]["provider"] == "fake"
        assert data["pipeline"][0]["path"] == "spoken"
