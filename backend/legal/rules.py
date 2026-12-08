"""Statutory rules for RTI and CPGRAMS, as named, cited constants.

Source of truth: BUILD_PROMPT.md, section 6. Every number here is used by
``legal.deadlines``, ``legal.router`` or ``legal.portal``; none of it ever
lives in an AI prompt. Anything not confirmed is kept in ``legal/data/*.json``
with ``"verified": false`` instead of here.

Day counts follow the usual legal convention: the day of the triggering event
is excluded, so "within 30 days of 1 March" means the last day is 31 March.
"""

from __future__ import annotations

from typing import Final

# --------------------------------------------------------------------------- RTI Act 2005

RTI_ACT: Final = "Right to Information Act, 2005"

RTI_APPLICATION_SECTION: Final = "Section 6(1)"
"""An application goes to the PIO of the public authority that holds the record."""

RTI_NO_REASON_SECTION: Final = "Section 6(2)"
"""The applicant need not give any reason for asking."""

RTI_TRANSFER_SECTION: Final = "Section 6(3)"
"""A PIO who does not hold the information must transfer the application."""

RTI_TRANSFER_DAYS: Final = 5
"""Section 6(3): the transfer must happen within 5 days of receipt.

The 30-day reply clock then restarts when the receiving PIO gets it.
"""

RTI_REPLY_SECTION: Final = "Section 7(1)"
"""Time limit for the PIO's reply (and its life-or-liberty proviso)."""

RTI_REPLY_DAYS: Final = 30
"""Section 7(1): the PIO replies within 30 days of receiving the application."""

RTI_LIFE_OR_LIBERTY_HOURS: Final = 48
"""Section 7(1), proviso: 48 hours when the information concerns life or liberty."""

RTI_APIO_SECTION: Final = "Section 5(2)"
"""Applications given to an Assistant PIO."""

RTI_APIO_EXTRA_DAYS: Final = 5
"""Section 5(2), proviso: 5 days are added when an application goes through an APIO (35 total)."""

RTI_CENTRAL_FEE_RUPEES: Final = 10
"""Application fee for Central public authorities (RTI Rules, 2012)."""

RTI_FEE_RULES: Final = "RTI Rules, 2012"

RTI_BPL_FEE_SECTION: Final = "Section 7(5)"
"""Below-poverty-line applicants pay no fee (with proof of BPL status)."""

RTI_BPL_FEE_RUPEES: Final = 0
"""Section 7(5): BPL applicants pay nothing."""

RTI_FIRST_APPEAL_SECTION: Final = "Section 19(1)"
"""First appeal to the First Appellate Authority (FAA)."""

RTI_FIRST_APPEAL_DAYS: Final = 30
"""Section 19(1): within 30 days of the reply, or of the date the reply was due.

No reply by the due date is a "deemed refusal". There is no first-appeal fee at the Centre.
"""

RTI_FAA_DECISION_SECTION: Final = "Section 19(6)"
"""Time limit for the First Appellate Authority's order."""

RTI_FAA_DECISION_DAYS: Final = 30
"""Section 19(6): the FAA decides within 30 days of receiving the appeal."""

RTI_FAA_DECISION_MAX_DAYS: Final = 45
"""Section 19(6): extendable to 45 days, with reasons recorded in writing."""

RTI_SECOND_APPEAL_SECTION: Final = "Section 19(3)"
"""Second appeal to the CIC (Central authorities) or the SIC (state authorities)."""

RTI_SECOND_APPEAL_DAYS: Final = 90
"""Section 19(3): within 90 days of the FAA's order, or of the date it was due."""

RTI_CIC_EARLY_SECOND_APPEAL_DAYS: Final = 45
"""CIC practice: a second appeal is accepted 45 days after the first appeal if the FAA
has not decided by then."""

# --------------------------------------------------------------------------- RTI Online portal

RTI_ONLINE_URL: Final = "https://rtionline.gov.in"
CIC_SECOND_APPEAL_URL: Final = "https://dsscic.nic.in"

PORTAL_TEXT_LIMIT: Final = 3000
"""rtionline.gov.in: the application text box takes at most 3,000 characters."""

PORTAL_PDF_LIMIT_BYTES: Final = 1_000_000
"""Longer text goes in as a "Supporting document" PDF of at most 1 MB."""

PORTAL_ALLOWED_PUNCTUATION: Final = ",.-_()/@:&?\\% "
"""Besides A-Z, a-z and 0-9, the portal accepts only these characters (and spaces)."""

# --------------------------------------------------------------------------- CPGRAMS

CPGRAMS_URL: Final = "https://pgportal.gov.in"

CPGRAMS_RESOLUTION_DAYS: Final = 21
"""Ministries resolve a grievance within 21 days (DARPG guidelines, August 2024)."""

CPGRAMS_GUIDELINES: Final = "CPGRAMS guidelines (DARPG, August 2024)"

CPGRAMS_APPEAL_DECISION_DAYS: Final = 30
"""The Nodal Appellate Authority decides an appeal within 30 days.

The window for *filing* that appeal is not confirmed: it lives in
``legal/data/cpgrams.json`` with ``"verified": false``.
"""

CPGRAMS_EXCLUDED_MATTERS: Final = ("rti", "court", "religious", "service_matter")
"""Matters CPGRAMS does not take up: RTI matters, court or sub judice matters,
religious matters, and service (including disciplinary) matters of government employees."""

# --------------------------------------------------------------------------- legal aid

LEGAL_AID_URL: Final = "https://nalsa.gov.in"
"""National Legal Services Authority: free legal aid for court and sub judice matters."""
