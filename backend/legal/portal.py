"""Make English text acceptable to the RTI Online portal's application box.

The box takes at most 3,000 characters, and only ``A-Z a-z 0-9``, spaces and
``, . - _ ( ) / @ : & ? \\ %``. Line breaks are kept: they are how the
numbered information items stay readable. Steps, in order:

1. Transliterate typographic characters (curly quotes, dashes, ellipses,
   non-breaking spaces, accented letters, the rupee sign) to plain ASCII.
2. Strip every character that is still not allowed, remembering which ones.
3. Tidy whitespace.
4. If the result is longer than 3,000 characters, cut it at a line boundary
   (or a word boundary) and end with a note that the full text is attached
   as a PDF.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from legal import rules

#: Appended (within the limit) when the full text must go in as a PDF attachment.
OVERFLOW_NOTE = "The complete application is attached as a PDF document."

_TRANSLITERATIONS = {
    "‘": "'",  # left single quote
    "’": "'",  # right single quote / apostrophe
    "‚": "'",
    "‛": "'",
    "′": "'",
    "“": '"',  # left double quote
    "”": '"',  # right double quote
    "„": '"',
    "‟": '"',
    "″": '"',
    "‐": "-",  # hyphen
    "‑": "-",  # non-breaking hyphen
    "‒": "-",  # figure dash
    "–": "-",  # en dash
    "—": "-",  # em dash
    "―": "-",  # horizontal bar
    "−": "-",  # minus sign
    "…": "...",  # ellipsis
    "•": "-",  # bullet
    "·": "-",  # middle dot
    " ": " ",  # no-break space
    " ": " ",
    " ": " ",
    "\t": " ",
    "₹": "Rs ",  # rupee sign
    "×": "x",
    "№": "No.",
}
_TRANSLATE_TABLE = str.maketrans(_TRANSLITERATIONS)

_ALLOWED = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    + rules.PORTAL_ALLOWED_PUNCTUATION
    + "\n"
)
_SPACES = re.compile(r" {2,}")
_BLANK_LINES = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class PortalResult:
    """Portal-safe text and what had to change to get there."""

    text: str
    length: int
    #: Distinct characters that were dropped, in order of first appearance.
    removed_chars: tuple[str, ...]
    #: True when the text was cut to fit; attach the full text as a PDF (at most 1 MB).
    needs_pdf_attachment: bool


def _to_ascii(text: str) -> str:
    """Steps 1 and 2a: typographic characters and accented letters to plain ASCII."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").translate(_TRANSLATE_TABLE)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _strip_disallowed(text: str) -> tuple[str, tuple[str, ...]]:
    """Step 2b: drop characters the portal rejects; report each one once."""
    kept: list[str] = []
    removed: dict[str, None] = {}
    for char in text:
        if char in _ALLOWED:
            kept.append(char)
        else:
            removed.setdefault(char, None)
    return "".join(kept), tuple(removed)


def _tidy(text: str) -> str:
    """Step 3: collapse repeated spaces and blank lines; trim line ends."""
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def _cut(text: str, limit: int) -> str:
    """Step 4a: cut text longer than ``limit`` at a line boundary, else a word boundary,
    else hard."""
    window = text[: limit + 1]
    for boundary in ("\n", " "):
        position = window.rfind(boundary)
        if position > 0:
            return window[:position].rstrip()
    return text[:limit]


def portal_ready(text: str, limit: int = rules.PORTAL_TEXT_LIMIT) -> PortalResult:
    """Return portal-safe text of at most ``limit`` characters."""
    ascii_text = _to_ascii(text)
    allowed_text, removed = _strip_disallowed(ascii_text)
    tidy = _tidy(allowed_text)

    if len(tidy) <= limit:
        return PortalResult(tidy, len(tidy), removed, needs_pdf_attachment=False)

    note = OVERFLOW_NOTE if len(OVERFLOW_NOTE) + 2 <= limit else ""
    body_limit = limit - len(note) - 2 if note else limit
    body = _cut(tidy, body_limit)
    result = f"{body}\n\n{note}" if note else body
    return PortalResult(result, len(result), removed, needs_pdf_attachment=True)
