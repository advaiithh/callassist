"""Render one sample of every legal template to ``docs/samples/`` for human review.

Usage (from ``backend/``)::

    python -m scripts.render_samples [OUTPUT_DIR]

All personal details are fictional.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from legal.fees import fee_info
from legal.render import TemplateName, numbered, render

DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "samples"

APPLICANT = {
    "applicant_name": "Asha Devi (sample)",
    "applicant_address": "12 Gandhi Road, Madurai, Tamil Nadu 625001",
    "applicant_phone": "+91 90000 00000",
    "applicant_email": "asha.sample@example.org",
    "date": "08-12-2026",
}

PIO = "Public Information Officer, Department of Pension and Pensioners' Welfare, New Delhi"

SAMPLES: dict[TemplateName, dict[str, str]] = {
    "rti_6_1": {
        **APPLICANT,
        "authority": "Department of Pension and Pensioners' Welfare",
        "authority_address": "Lok Nayak Bhawan, Khan Market, New Delhi 110003",
        "information_items": numbered(
            [
                "Certified copies of all file notings and orders on stopping family pension "
                "under PPO number SAMPLE/PPO/0001 since March 2026.",
                "The date on which each such order was issued and the name and designation of "
                "the officer who issued it.",
                "Certified copies of all correspondence with the bank about this pension "
                "between 1 January 2026 and today.",
            ]
        ),
        "fee_statement": fee_info("central", is_bpl=False).statement,
        "preferred_format": "certified photocopies, sent by post",
        "place": "Madurai",
    },
    "rti_19_1": {
        **APPLICANT,
        "authority": "Department of Pension and Pensioners' Welfare",
        "authority_address": "Lok Nayak Bhawan, Khan Market, New Delhi 110003",
        "pio_details": PIO,
        "application_date": "01-09-2026",
        "registration_no": "DOPPW/R/2026/00123",
        "reply_summary": "No reply was received within 30 days (deemed refusal).",
        "grounds": numbered(
            [
                "The Public Information Officer did not reply within 30 days.",
                "None of the records requested is exempt from disclosure.",
            ]
        ),
        "relief": "Direct the Public Information Officer to provide the information free of "
        "charge, as the time limit was missed.",
        "place": "Madurai",
    },
    "rti_19_3": {
        **APPLICANT,
        "commission": "Central Information Commission, Baba Gang Nath Marg, Munirka, New Delhi",
        "authority": "Department of Pension and Pensioners' Welfare",
        "pio_details": PIO,
        "faa_details": "First Appellate Authority, Department of Pension and Pensioners' Welfare",
        "application_date": "01-09-2026",
        "registration_no": "DOPPW/R/2026/00123",
        "reply_summary": "No reply was received (deemed refusal).",
        "first_appeal_date": "05-10-2026",
        "faa_order_summary": "No order was passed within 45 days.",
        "grounds": numbered(
            [
                "Neither the PIO nor the First Appellate Authority responded within the time "
                "allowed by the Act.",
            ]
        ),
        "relief": "Direct the PIO to provide the information and consider penalty under the "
        "Act for the delay.",
        "place": "Madurai",
    },
    "cpgrams_grievance": {
        **APPLICANT,
        "subject": "Family pension stopped since March 2026 without notice",
        "authority": "Department of Pension and Pensioners' Welfare",
        "grievance_facts": numbered(
            [
                "My family pension under PPO number SAMPLE/PPO/0001 was paid regularly until "
                "February 2026.",
                "Since March 2026 no pension has been credited, and I received no notice.",
                "I depend on this pension for food and medicines.",
            ]
        ),
        "relief": "Restore the pension and pay the arrears since March 2026.",
        "reference_numbers": "None",
    },
    "cpgrams_appeal": {
        **APPLICANT,
        "authority": "Department of Pension and Pensioners' Welfare",
        "registration_no": "DOPPW/E/2026/0004567",
        "filed_on": "02-06-2026",
        "closed_on": "20-06-2026",
        "reasons": numbered(
            [
                "The reply only says the matter was forwarded to the bank; the pension is "
                "still not paid.",
                "No date or action was given for restoring the pension.",
            ]
        ),
        "relief": "Restore the pension and pay the arrears since March 2026.",
    },
    "local_complaint": {
        **{
            key: APPLICANT[key]
            for key in ("applicant_name", "applicant_address", "applicant_phone", "date")
        },
        "authority": "Brihanmumbai Municipal Corporation (water supply)",
        "subject": "No water supply since this morning",
        "grievance_facts": numbered(
            [
                "There has been no water supply at my home since this morning.",
                "No notice of any cut was given.",
            ]
        ),
        "relief": "Please restore the water supply as soon as possible and tell me the cause.",
    },
}


def render_all(output: Path) -> list[Path]:
    """Write every sample to ``output`` and return the paths."""
    output.mkdir(parents=True, exist_ok=True)
    written = []
    for name, values in SAMPLES.items():
        path = output / f"{name}.txt"
        path.write_text(render(name, values), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: Sequence[str] | None = None) -> int:
    """Render the samples; print where they went."""
    args = list(sys.argv[1:] if argv is None else argv)
    output = Path(args[0]) if args else DEFAULT_OUTPUT
    for path in render_all(output):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
