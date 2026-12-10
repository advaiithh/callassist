"""A logging filter that masks personal data in every log line.

Code here logs metadata only (counts, timings, outcomes). This filter is the
safety net for everything else (a library's error, a stray debug line): any
phone number, email, Aadhaar, PAN, account number or PIN code in a message
is replaced with a placeholder before the line is written.
"""

from __future__ import annotations

import logging

from ai.redact import redact


class RedactPersonalData(logging.Filter):
    """Rewrites each record's message with personal data masked. Never drops a record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except (TypeError, ValueError):  # a malformed %-format: leave it to the handler
            return True
        masked, _vault = redact(message)
        if masked != message:
            record.msg = masked
            record.args = None
        return True
