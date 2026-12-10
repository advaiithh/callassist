"""Turn an evaluation run into ``eval/reports/<date>.md``, plus a JSON file with every item.

Failures count against the model: an item whose call failed scores as an
empty prediction, a missed authority and a missed verdict, and it is listed
under "Errors".
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from conversation.engine import language_name
from evaluation.chrf import chrf_plus_plus
from evaluation.extraction_f1 import FieldScore, micro, score_fields
from evaluation.latency import TARGET_P95_SECONDS, LatencySummary, summarize
from evaluation.routing import accuracy, top_k_accuracy
from evaluation.runner import ClosureOutcome, PipelineOutcome, SpeechOutcome, TextOutcome
from evaluation.wer import character_error_rate, word_error_rate

#: Below this F1 a field is called out in the commentary.
WEAK_F1 = 0.8
#: How many failures the report lists one by one.
MAX_LISTED_ERRORS = 25


@dataclass(frozen=True)
class DatasetStatus:
    """How much data there is, and how much of it a person has checked."""

    fingerprint: str
    scenarios: int
    scenarios_reviewed: int
    translations: int
    translations_reviewed: int
    closure: int
    closure_reviewed: int
    clips_listed: int
    clips_recorded: int


@dataclass
class EvalRun:
    """Everything one ``make eval`` measured."""

    mode: str
    run_date: date
    models: dict[str, str]
    status: DatasetStatus
    languages: list[str]
    text: list[TextOutcome] = field(default_factory=list)
    closure: list[ClosureOutcome] = field(default_factory=list)
    speech: list[SpeechOutcome] = field(default_factory=list)
    pipeline: list[PipelineOutcome] = field(default_factory=list)

    @property
    def fake(self) -> bool:
        return self.mode == "fake"


# ---------------------------------------------------------------- metrics


@dataclass(frozen=True)
class SpeechScore:
    """WER and CER of one provider in one language."""

    wer: float
    cer: float
    clips: int


@dataclass(frozen=True)
class TranslationScore:
    """chrF++ in both directions for one language."""

    into_english: float | None
    from_english: float | None
    items: int


@dataclass(frozen=True)
class RoutingScore:
    """Authority ranking and channel choice."""

    top1: float | None
    top3: float | None
    route: float | None
    with_authority: int
    items: int


@dataclass(frozen=True)
class Headline:
    """The numbers the README quotes."""

    wer: dict[str, float]
    extraction_f1: float | None
    top1: float | None
    top3: float | None
    route_accuracy: float | None
    closure_accuracy: float | None
    typed_p95: float | None
    spoken_p95: float | None


def speech_scores(outcomes: Sequence[SpeechOutcome]) -> dict[tuple[str, str], SpeechScore]:
    """(language, provider) -> WER/CER over that provider's successful transcripts."""
    groups: defaultdict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.transcript is not None:
            key = (outcome.item.language, outcome.provider)
            groups[key].append((outcome.item.reference_transcript, outcome.transcript))
    scores: dict[tuple[str, str], SpeechScore] = {}
    for key, pairs in sorted(groups.items()):
        refs, hyps = [ref for ref, _ in pairs], [hyp for _, hyp in pairs]
        scores[key] = SpeechScore(
            wer=word_error_rate(refs, hyps), cer=character_error_rate(refs, hyps), clips=len(pairs)
        )
    return scores


def _chrf(pairs: Sequence[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    return chrf_plus_plus([hyp for hyp, _ in pairs], [ref for _, ref in pairs])


def translation_scores(outcomes: Sequence[TextOutcome]) -> dict[str, TranslationScore]:
    """language -> chrF++ into English (vs the English reference) and back."""
    groups: defaultdict[str, list[TextOutcome]] = defaultdict(list)
    for outcome in outcomes:
        if outcome.item.language != "en":
            groups[outcome.item.language].append(outcome)
    scores: dict[str, TranslationScore] = {}
    for language, group in groups.items():
        into = [(o.to_english, o.item.reference_english) for o in group if o.to_english is not None]
        back = [
            (o.from_english, o.item.reference_transcript)
            for o in group
            if o.from_english is not None
        ]
        scores[language] = TranslationScore(
            into_english=_chrf(into), from_english=_chrf(back), items=len(group)
        )
    return scores


def extraction_scores(outcomes: Iterable[TextOutcome]) -> dict[str, FieldScore]:
    """Field-level counts over ``outcomes`` (failed items count as empty predictions)."""
    return score_fields(
        (outcome.item.expected_extraction.scored(), outcome.predicted) for outcome in outcomes
    )


def routing_score(outcomes: Sequence[TextOutcome]) -> RoutingScore:
    """Top-1/top-3 over items with a central authority; route accuracy over all items."""
    central = [o for o in outcomes if o.item.expected_extraction.authority]
    expected = [o.item.expected_extraction.authority or "" for o in central]
    ranked = [o.ranked for o in central]
    return RoutingScore(
        top1=top_k_accuracy(expected, ranked, 1),
        top3=top_k_accuracy(expected, ranked, 3),
        route=accuracy([True] * len(outcomes), [o.route_ok for o in outcomes]),
        with_authority=len(central),
        items=len(outcomes),
    )


def closure_accuracy(outcomes: Sequence[ClosureOutcome]) -> float | None:
    """Share of replies given the expected verdict."""
    return accuracy([o.case.expected_verdict for o in outcomes], [o.verdict for o in outcomes])


def latency_by_stage(run: EvalRun) -> dict[str, LatencySummary]:
    """p50/p95/max seconds for every timed stage."""
    stages: defaultdict[str, list[float]] = defaultdict(list)
    for text in run.text:
        for stage, seconds in text.seconds.items():
            stages[stage].append(seconds)
    for closure in run.closure:
        if closure.seconds is not None:
            stages["closure_check"].append(closure.seconds)
    for speech in run.speech:
        if speech.seconds is not None:
            stages[f"transcribe ({speech.provider})"].append(speech.seconds)
    for journey in run.pipeline:
        if journey.seconds is not None:
            stages[f"first draft, {journey.path}"].append(journey.seconds)
    return {stage: summary for stage, values in stages.items() if (summary := summarize(values))}


def headline(run: EvalRun) -> Headline:
    """The few numbers worth quoting."""
    best_wer: dict[str, float] = {}
    for (language, _provider), score in speech_scores(run.speech).items():
        best_wer[language] = min(score.wer, best_wer.get(language, score.wer))
    routing = routing_score(run.text)
    latency = latency_by_stage(run)
    typed, spoken = latency.get("first draft, typed"), latency.get("first draft, spoken")
    return Headline(
        wer=best_wer,
        extraction_f1=micro(extraction_scores(run.text)).f1,
        top1=routing.top1,
        top3=routing.top3,
        route_accuracy=routing.route,
        closure_accuracy=closure_accuracy(run.closure),
        typed_p95=typed.p95 if typed else None,
        spoken_p95=spoken.p95 if spoken else None,
    )


# ---------------------------------------------------------------- formatting


def _num(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return [*lines, ""]


def _models_line(run: EvalRun) -> str:
    if run.fake:
        return "- **Mode:** `AI_MODE=fake`: scripted answers from `backend/ai/fakes.py`."
    models = ", ".join(f"{name}: `{value}`" for name, value in run.models.items())
    return f"- **Mode:** `AI_MODE=live`. {models}."


def _banner(run: EvalRun) -> list[str]:
    if run.fake:
        return [
            "> **Plumbing check, not a quality measurement.** This run used the scripted fake",
            "> providers, which pick canned answers by keyword. It proves that the datasets,",
            "> the harness and the metrics work end to end. The numbers say nothing about",
            "> Gemini or Groq. For real numbers, run `make eval EVAL_MODE=live` with keys.",
            "",
        ]
    return [
        "> Measured against the live providers from a developer machine. Latency includes",
        "> the network round trip from that machine, so it approximates a warm server.",
        "",
    ]


def _status_lines(status: DatasetStatus) -> list[str]:
    return [
        f"- **Datasets** (fingerprint `{status.fingerprint}`):",
        f"  - {status.scenarios} scenarios ({status.scenarios_reviewed} hand-reviewed) and "
        f"{status.translations} translations ({status.translations_reviewed} hand-reviewed);",
        f"  - {status.closure} closure replies ({status.closure_reviewed} hand-reviewed);",
        f"  - {status.clips_recorded} of {status.clips_listed} audio clips recorded.",
    ]


def _headline_section(run: EvalRun, top: Headline) -> list[str]:
    if top.wer:
        wer = ", ".join(f"{language_name(code)} {_percent(v)}" for code, v in top.wer.items())
    else:
        wer = "n/a (no clips recorded yet)"
    spoken = _num(top.spoken_p95) + " s" if top.spoken_p95 is not None else "n/a (no clips)"
    rows = [
        ["Speech WER, best provider per language", wer],
        ["Extraction micro-F1 (all fields, all languages)", _num(top.extraction_f1)],
        ["Authority top-1 / top-3", f"{_percent(top.top1)} / {_percent(top.top3)}"],
        ["Route accuracy (channel and portal)", _percent(top.route_accuracy)],
        ["Closure-verdict accuracy", _percent(top.closure_accuracy)],
        [
            f"Latency p95, end of speech to first draft (target < {TARGET_P95_SECONDS:.0f} s)",
            spoken,
        ],
        [
            "Latency p95, typed message to first draft",
            _num(top.typed_p95) + " s" if top.typed_p95 is not None else "n/a",
        ],
    ]
    label = "Headline (fake mode: plumbing only)" if run.fake else "Headline"
    return [f"## {label}", "", *_table(["Metric", "Value"], rows)]


def _speech_section(run: EvalRun) -> list[str]:
    lines = ["## Speech to text (WER / CER)", ""]
    scores = speech_scores(run.speech)
    if not scores:
        return [
            *lines,
            "No clips recorded yet. `eval/RECORDING_CHECKLIST.md` lists the 100 clips to record.",
            "",
        ]
    rows = [
        [language_name(language), provider, _percent(s.wer), _percent(s.cer), str(s.clips)]
        for (language, provider), s in scores.items()
    ]
    return [*lines, *_table(["Language", "Provider", "WER", "CER", "Clips"], rows)]


def _translation_section(run: EvalRun) -> list[str]:
    scores = translation_scores(run.text)
    lines = ["## Translation (chrF++, 0-100)", ""]
    if not scores:
        return [*lines, "No translations were run.", ""]
    rows = [
        [language_name(code), _num(s.into_english, 1), _num(s.from_english, 1), str(s.items)]
        for code, s in scores.items()
    ]
    headers = ["Language", "Into English", "From English", "Items"]
    return [*lines, *_table(headers, rows)]


def _extraction_section(run: EvalRun) -> list[str]:
    fields = extraction_scores(run.text)
    field_rows = [
        [f"`{name}`", _num(s.precision), _num(s.recall), _num(s.f1), str(s.support)]
        for name, s in fields.items()
    ]
    total = micro(fields)
    field_rows.append(
        ["**micro**", _num(total.precision), _num(total.recall), _num(total.f1), str(total.support)]
    )
    language_rows = []
    for code in run.languages:
        group = [o for o in run.text if o.item.language == code]
        score = micro(extraction_scores(group))
        failed = sum(1 for o in group if o.error)
        language_rows.append(
            [
                language_name(code),
                _num(score.precision),
                _num(score.recall),
                _num(score.f1),
                str(len(group)),
                str(failed),
            ]
        )
    return [
        "## Extraction (field-level precision / recall / F1)",
        "",
        *_table(["Field", "Precision", "Recall", "F1", "Support"], field_rows),
        *_table(["Language", "Precision", "Recall", "F1", "Items", "Failed"], language_rows),
    ]


def _routing_section(run: EvalRun) -> list[str]:
    rows = []
    for code in [*run.languages, "all"]:
        group = [o for o in run.text if code in ("all", o.item.language)]
        score = routing_score(group)
        name = "All languages" if code == "all" else language_name(code)
        rows.append(
            [
                name,
                _percent(score.top1),
                _percent(score.top3),
                _percent(score.route),
                f"{score.with_authority} / {score.items}",
            ]
        )
    headers = ["Language", "Authority top-1", "Top-3", "Route", "With authority / all"]
    return ["## Routing", "", *_table(headers, rows)]


def _closure_section(run: EvalRun) -> list[str]:
    misses = [o for o in run.closure if o.verdict != o.case.expected_verdict]
    lines = [
        "## Closure verdicts",
        "",
        f"Accuracy {_percent(closure_accuracy(run.closure))}: "
        f"{len(run.closure) - len(misses)} of {len(run.closure)} replies.",
        "",
    ]
    if misses:
        rows = [
            [f"`{o.case.id}`", o.case.expected_verdict, o.verdict or "(failed)"] for o in misses
        ]
        lines += _table(["Reply", "Expected", "Got"], rows)
    return lines


def _latency_section(run: EvalRun) -> list[str]:
    rows = [
        [stage, str(s.count), _num(s.p50), _num(s.p95), _num(s.max)]
        for stage, s in sorted(latency_by_stage(run).items())
    ]
    return ["## Latency (seconds)", "", *_table(["Stage", "Calls", "p50", "p95", "Max"], rows)]


def _failures(run: EvalRun) -> list[tuple[str, str]]:
    failures = [(o.item.id, o.error) for o in run.text if o.error]
    failures += [(o.case.id, o.error) for o in run.closure if o.error]
    failures += [(f"{o.item.id} ({o.provider})", o.error) for o in run.speech if o.error]
    failures += [(f"{o.item_id} ({o.path})", o.error) for o in run.pipeline if o.error]
    return [(name, error) for name, error in failures if error]


def _errors_section(run: EvalRun) -> list[str]:
    failures = _failures(run)
    lines = ["## Errors", ""]
    if not failures:
        return [*lines, "None.", ""]
    rows = [[f"`{name}`", error.replace("|", "/")] for name, error in failures[:MAX_LISTED_ERRORS]]
    lines += [f"{len(failures)} call(s) failed; they count as misses above.", ""]
    lines += _table(["Item", "Error"], rows)
    if len(failures) > MAX_LISTED_ERRORS:
        lines += [f"... and {len(failures) - MAX_LISTED_ERRORS} more in the JSON file.", ""]
    return lines


def commentary(run: EvalRun) -> list[str]:
    """A few data-driven observations."""
    notes: list[str] = []
    status = run.status
    if status.scenarios_reviewed < status.scenarios or (
        status.translations_reviewed < status.translations
    ):
        notes.append(
            "Not every item is hand-reviewed yet, so treat these numbers as provisional "
            "until the owner marks the datasets reviewed."
        )
    by_language = {
        code: micro(extraction_scores(o for o in run.text if o.item.language == code)).f1
        for code in run.languages
    }
    scored = {code: f1 for code, f1 in by_language.items() if f1 is not None}
    if len(scored) > 1:
        weakest, strongest = (
            min(scored, key=scored.__getitem__),
            max(scored, key=scored.__getitem__),
        )
        notes.append(
            f"Extraction is weakest in {language_name(weakest)} (micro-F1 {scored[weakest]:.2f}) "
            f"and strongest in {language_name(strongest)} ({scored[strongest]:.2f})."
        )
    weak = [
        name
        for name, s in extraction_scores(run.text).items()
        if s.f1 is not None and s.f1 < WEAK_F1
    ]
    if run.text:
        notes.append(
            f"Fields below {WEAK_F1:.2f} F1: {', '.join(f'`{n}`' for n in weak)}."
            if weak
            else f"Every field reaches at least {WEAK_F1:.2f} F1."
        )
    confusions = Counter(
        (o.case.expected_verdict, o.verdict or "(failed)")
        for o in run.closure
        if o.verdict != o.case.expected_verdict
    )
    if confusions:
        (want, got), count = confusions.most_common(1)[0]
        notes.append(f"The most common closure mistake reads `{want}` as `{got}` ({count}x).")
    notes.append(_latency_note(headline(run)))
    if not run.speech:
        notes.append("Speech is not measured until the owner records the clips.")
    return [f"- {note}" for note in notes]


def _latency_note(top: Headline) -> str:
    if top.spoken_p95 is not None:
        verdict = "within" if top.spoken_p95 < TARGET_P95_SECONDS else "over"
        return (
            f"End of speech to first draft: p95 {top.spoken_p95:.2f} s, {verdict} the "
            f"{TARGET_P95_SECONDS:.0f} s target."
        )
    if top.typed_p95 is not None:
        return (
            f"Typed message to first draft: p95 {top.typed_p95:.2f} s. The spoken target "
            f"({TARGET_P95_SECONDS:.0f} s) needs recorded clips."
        )
    return "No journeys to first draft were timed."


def render_markdown(run: EvalRun) -> str:
    """The full report."""
    mode = "fake mode" if run.fake else "live"
    lines = [
        f"# Evaluation report: {run.run_date.isoformat()} ({mode})",
        "",
        *_banner(run),
        _models_line(run),
        *_status_lines(run.status),
        "- **Reproduce:** `make eval` (fake) or `make eval EVAL_MODE=live` (keys in `.env`).",
        "",
        *_headline_section(run, headline(run)),
        *_speech_section(run),
        *_translation_section(run),
        *_extraction_section(run),
        *_routing_section(run),
        *_closure_section(run),
        *_latency_section(run),
        *_errors_section(run),
        "## Commentary",
        "",
        *commentary(run),
        "",
    ]
    return "\n".join(lines)


def render_json(run: EvalRun) -> str:
    """Every item's prediction, for digging into mistakes."""
    data: dict[str, Any] = {
        "date": run.run_date.isoformat(),
        "mode": run.mode,
        "models": run.models,
        "fingerprint": run.status.fingerprint,
        "text": [
            {
                "id": o.item.id,
                "expected": o.item.expected_extraction.scored(),
                "predicted": o.predicted,
                "ranked_authorities": o.ranked,
                "route_ok": o.route_ok,
                "to_english": o.to_english,
                "from_english": o.from_english,
                "seconds": o.seconds,
                "error": o.error,
            }
            for o in run.text
        ],
        "closure": [
            {
                "id": o.case.id,
                "expected": o.case.expected_verdict,
                "verdict": o.verdict,
                "seconds": o.seconds,
                "error": o.error,
            }
            for o in run.closure
        ],
        "speech": [
            {
                "id": o.item.id,
                "language": o.item.language,
                "provider": o.provider,
                "transcript": o.transcript,
                "seconds": o.seconds,
                "error": o.error,
            }
            for o in run.speech
        ],
        "pipeline": [
            {
                "id": o.item_id,
                "language": o.language,
                "path": o.path,
                "seconds": o.seconds,
                "error": o.error,
            }
            for o in run.pipeline
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def write_report(run: EvalRun, out_dir: Path) -> Path:
    """Write ``<date>.md`` (``<date>-fake.md`` in fake mode) and its JSON twin.

    Returns the path of the Markdown file.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = run.run_date.isoformat() + ("-fake" if run.fake else "")
    markdown = out_dir / f"{stem}.md"
    markdown.write_bytes(render_markdown(run).encode("utf-8"))
    (out_dir / f"{stem}.json").write_bytes(render_json(run).encode("utf-8"))
    return markdown
