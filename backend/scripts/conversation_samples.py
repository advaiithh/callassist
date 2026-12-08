"""Run sample conversations end to end and save the drafts for human review.

Usage (from ``backend/``)::

    python -m scripts.conversation_samples [OUTPUT_DIR]

With ``AI_MODE=live`` this exercises the real providers (the Phase 5 manual
check) and writes to ``docs/samples/live/``. With ``AI_MODE=fake`` it writes to
``docs/samples/fake/``. Applicant details are fictional, and every answer to a
follow-up question is a neutral placeholder.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path

SAMPLES = (
    ("pension_hindi", "hi", "मेरी पारिवारिक पेंशन मार्च 2026 से बंद है और कोई सूचना नहीं मिली।"),
    ("road_rti_tamil", "ta", "எங்கள் தெருவில் சாலை பழுது பார்க்க ஒதுக்கப்பட்ட பணத்தின் விவரம் வேண்டும்."),
    ("passport_english", "en", "My passport has not been issued two months after verification."),
    (
        "mgnrega_rti_english",
        "en",
        "I want MGNREGA wage records and the PMAY-G house list for my village.",
    ),
    (
        "first_appeal_english",
        "en",
        "I got no reply to my RTI from the railway office and want to appeal.",
    ),
)
ANSWER = "I do not have more details right now."
DOCS = Path(__file__).resolve().parents[2] / "docs" / "samples"


def main(argv: Sequence[str] | None = None) -> int:
    """Run every sample; write one text file per draft."""
    args = list(sys.argv[1:] if argv is None else argv)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
    import django  # noqa: PLC0415

    django.setup()
    from django.conf import settings  # noqa: PLC0415

    from accounts.personal import PersonalDetails  # noqa: PLC0415
    from ai.errors import AIError  # noqa: PLC0415
    from cases.repository import InMemoryCaseRepository  # noqa: PLC0415
    from conversation.engine import analyze, draft  # noqa: PLC0415

    output = Path(args[0]) if args else DOCS / ("live" if settings.AI_MODE == "live" else "fake")
    output.mkdir(parents=True, exist_ok=True)
    repository = InMemoryCaseRepository()
    personal = repository.save_personal(
        "sample",
        PersonalDetails(full_name="Sample Applicant", address="1 Sample Street, Sample Town"),
    )
    for name, language, text in SAMPLES:
        try:
            result = analyze("sample", text, language, repository=repository)
            while result.next_question is not None:
                result = analyze(
                    "sample", ANSWER, language, session_id=result.session.id, repository=repository
                )
            if result.excluded:
                (output / f"{name}.txt").write_text(result.route.reason + "\n", encoding="utf-8")
                continue
            outcome = draft(
                "sample", result.session.id, personal_ref=personal.id, repository=repository
            )
        except AIError as exc:
            print(f"FAIL  {name}: {type(exc).__name__}", file=sys.stderr)
            return 1
        for index, document in enumerate(outcome.drafts, start=1):
            path = output / f"{name}_{index}.txt"
            path.write_text(
                f"# {document.title} ({document.kind}) via {outcome.route.channel.value}\n\n"
                f"## Portal text ({document.portal_length} characters)\n\n"
                f"{document.english_portal}\n\n"
                f"## English letter\n\n{document.english_full}\n\n"
                f"## Letter in the citizen's language\n\n{document.native_full}\n\n"
                f"## Warnings\n\n"
                + ("\n".join(f"- {warning}" for warning in document.warnings) or "- None")
                + "\n",
                encoding="utf-8",
                newline="\n",
            )
            print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
