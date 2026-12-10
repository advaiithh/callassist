"""``python -m evaluation``: run the harness and write the dated report.

Usage (from ``backend/``)::

    python -m evaluation                    # fake mode: a plumbing check, no keys needed
    python -m evaluation --mode live        # the configured models (GEMINI_* / GROQ_* in .env)
    python -m evaluation --mode live --languages hi,ta --limit 10 --pause 4

It runs with ``core.settings_eval``: in-memory data (never Firestore) and no
per-citizen AI quota. A live run makes about three model calls per
non-English item, so use ``--limit`` and ``--pause`` on a free tier.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from evaluation.datasets import DATASETS, LANGUAGES, REPORTS

if TYPE_CHECKING:
    from ai.base import Providers
    from evaluation.datasets import EvalItem
    from evaluation.runner import Services

EXIT_OK, EXIT_FAILED, EXIT_DATASET = 0, 1, 2


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """The command-line options."""
    parser = argparse.ArgumentParser(
        prog="python -m evaluation",
        description="Measure CallAssist's AI on the datasets in eval/datasets.",
    )
    parser.add_argument("--mode", choices=("fake", "live"), default="fake")
    parser.add_argument(
        "--languages", default=",".join(LANGUAGES), help="comma-separated codes (default: all)"
    )
    parser.add_argument(
        "--limit", type=int, default=0, help="at most N scenarios per language (0: all)"
    )
    parser.add_argument(
        "--pipeline-items", type=int, default=2, help="journeys to first draft per language"
    )
    parser.add_argument("--pause", type=float, default=0.0, help="seconds to wait between items")
    parser.add_argument(
        "--no-translations", action="store_true", help="skip the chrF++ translation calls"
    )
    parser.add_argument("--datasets", type=Path, default=DATASETS)
    parser.add_argument("--out", type=Path, default=REPORTS)
    args = parser.parse_args(argv)
    if args.limit < 0 or args.pipeline_items < 0 or args.pause < 0:
        parser.error("--limit, --pipeline-items and --pause cannot be negative")
    return args


def configure(mode: str) -> None:
    """Start Django with the evaluation settings and the chosen AI mode."""
    os.environ["DJANGO_SETTINGS_MODULE"] = "core.settings_eval"
    os.environ["AI_MODE"] = mode
    import django  # noqa: PLC0415 - configure Django before importing app code

    django.setup()
    # One line per AI call would bury the progress lines; failures still show.
    logging.getLogger("callassist.ai").setLevel(logging.WARNING)


def _stderr(message: str) -> None:
    sys.stderr.write(message + "\n")


def limit_per_language(items: Sequence[EvalItem], limit: int) -> list[EvalItem]:
    """The first ``limit`` items of each language (all of them when ``limit`` is 0)."""
    if not limit:
        return list(items)
    taken: dict[str, int] = {}
    chosen: list[EvalItem] = []
    for item in items:
        if taken.get(item.language, 0) < limit:
            taken[item.language] = taken.get(item.language, 0) + 1
            chosen.append(item)
    return chosen


def describe_models(providers: Providers, *, live: bool) -> dict[str, str]:
    """Which providers and model IDs a run used."""
    if not live:
        return {"providers": "scripted fakes"}
    from django.conf import settings  # noqa: PLC0415

    return {
        "text providers": ", ".join(provider.name for provider in providers.llm) or "-",
        "Gemini model": settings.GEMINI_MODEL or "-",
        "Groq text model": settings.GROQ_LLM_MODEL or "-",
        "speech providers": ", ".join(provider.name for provider in providers.speech) or "-",
        "Groq speech model": settings.GROQ_ASR_MODEL or "-",
    }


def run(
    args: argparse.Namespace, *, today: date | None = None, services: Services | None = None
) -> int:
    """Load the datasets, measure, and write the report. Django must be set up."""
    from django.conf import settings  # noqa: PLC0415
    from django.utils import timezone  # noqa: PLC0415

    from ai.base import get_providers  # noqa: PLC0415
    from ai.errors import AIError  # noqa: PLC0415
    from evaluation import datasets  # noqa: PLC0415
    from evaluation.report import DatasetStatus, EvalRun, write_report  # noqa: PLC0415
    from evaluation.runner import (  # noqa: PLC0415
        Services,
        evaluate_closure,
        evaluate_pipeline,
        evaluate_speech,
        evaluate_text,
    )

    languages = [code.strip() for code in args.languages.split(",") if code.strip()]
    try:
        text_items = limit_per_language(
            datasets.load_text_items(args.datasets, languages), args.limit
        )
        audio_items = datasets.load_audio_items(args.datasets, languages)
        all_clips = datasets.load_audio_items(args.datasets)
        closure_cases = datasets.load_closure_cases(args.datasets)
        scenarios = datasets.load_scenarios(args.datasets)
        translations = [
            translation
            for code in LANGUAGES
            if code != "en"
            for translation in datasets.load_translations(args.datasets, code)
        ]
    except datasets.DatasetError as exc:
        _stderr(f"Dataset problem: {exc}")
        return EXIT_DATASET

    try:
        chosen = services or Services(
            providers=get_providers(), pause_s=args.pause, progress=_stderr
        )
    except AIError as exc:
        _stderr(f"Cannot start the AI providers: {exc}")
        return EXIT_FAILED

    status = DatasetStatus(
        fingerprint=datasets.fingerprint(args.datasets),
        scenarios=len(scenarios),
        scenarios_reviewed=sum(1 for scenario in scenarios if scenario.reviewed),
        translations=len(translations),
        translations_reviewed=sum(1 for translation in translations if translation.reviewed),
        closure=len(closure_cases),
        closure_reviewed=sum(1 for case in closure_cases if case.reviewed),
        clips_listed=len(all_clips),
        clips_recorded=sum(
            1 for clip in all_clips if clip.audio_path and clip.audio_path.is_file()
        ),
    )
    result = EvalRun(
        mode=settings.AI_MODE,
        run_date=today or timezone.localdate(),
        models=describe_models(chosen.providers, live=chosen.providers.live),
        status=status,
        languages=languages,
    )
    result.text = evaluate_text(text_items, chosen, translations=not args.no_translations)
    result.closure = evaluate_closure(closure_cases, chosen)
    result.speech = evaluate_speech(audio_items, chosen)
    result.pipeline = evaluate_pipeline(
        text_items, audio_items, chosen, per_language=args.pipeline_items
    )
    path = write_report(result, args.out)
    _stderr(f"Report written to {path}")

    if result.text and all(outcome.error for outcome in result.text):
        _stderr("Every call failed: check the keys, the model IDs and the network.")
        return EXIT_FAILED
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Parse, configure Django, run."""
    args = parse_args(argv)
    configure(args.mode)
    return run(args)
