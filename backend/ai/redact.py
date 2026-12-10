"""Mask identifying numbers and emails before any text reaches an AI provider.

What is masked, in priority order:

* ``EMAIL``: email addresses.
* ``PAN``: Permanent Account Numbers (``ABCDE1234F``, any case).
* ``AADHAAR``: 12-digit numbers that pass the Verhoeff checksum Aadhaar uses
  (first digit 2-9, optionally grouped 4-4-4).
* ``PHONE``: Indian mobile numbers, with or without ``+91``, ``91`` or ``0``.
* ``ACCOUNT``: any other run of 9-18 digits (bank accounts, unchecked IDs).
* ``PIN``: 6-digit PIN codes (``625001`` or ``625 001``), except amounts
  written after ``Rs``, ``INR``, ``₹`` or ``rupees``.

Digits in any script (Devanagari, Bengali, Tamil, ...) are normalised first.
That is a one-for-one character swap, so every match maps back to the exact
original text, and ``restore()`` returns the input unchanged. Ordinary dates
such as ``12/03/2025`` are never masked. Names are not detected here; the
optional IndicNER step (Phase 9) adds that.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping

Vault = dict[str, str]
"""Maps each placeholder (``[PHONE_0]``) to the original text it replaced."""

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_PAN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{5}[0-9]{4}[A-Za-z](?![A-Za-z0-9])")
_AADHAAR = re.compile(r"(?<![\d+])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)")
_PHONE = re.compile(r"(?<![\d+])(?:(?:\+|00)?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d)")
_ACCOUNT = re.compile(r"(?<!\d)\d{9,18}(?!\d)")
_PIN = re.compile(r"(?<!\d)[1-9]\d{2} ?\d{3}(?!\d)")
_CURRENCY_BEFORE = re.compile(r"(?:\brs\.?|\binr|₹|\brupees?)\s*$", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\[(?:EMAIL|PAN|AADHAAR|PHONE|ACCOUNT|PIN|NAME|ADDRESS)_\d+\]")

# Verhoeff tables (dihedral group D5), as used by UIDAI for the Aadhaar check digit.
_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)
_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def verhoeff_valid(digits: str) -> bool:
    """True if the last digit of ``digits`` is a correct Verhoeff check digit."""
    check = 0
    for position, char in enumerate(reversed(digits)):
        check = _D[check][_P[position % 8][int(char)]]
    return check == 0


def verhoeff_check_digit(digits: str) -> str:
    """The Verhoeff check digit to append to ``digits``."""
    check = 0
    for position, char in enumerate(reversed(digits)):
        check = _D[check][_P[(position + 1) % 8][int(char)]]
    return str(_INV[check])


def normalise_digits(text: str) -> str:
    """Replace every decimal digit, in any script, with its ASCII digit (same length)."""
    return "".join(
        str(unicodedata.decimal(char)) if unicodedata.category(char) == "Nd" else char
        for char in text
    )


def _only_digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _is_aadhaar(text: str, match: re.Match[str]) -> bool:
    del text
    return verhoeff_valid(_only_digits(match.group()))


def _not_an_amount(text: str, match: re.Match[str]) -> bool:
    return _CURRENCY_BEFORE.search(text[: match.start()]) is None


def _always(_text: str, _match: re.Match[str]) -> bool:
    return True


_Detector = tuple[str, re.Pattern[str], Callable[[str, re.Match[str]], bool]]
_DETECTORS: tuple[_Detector, ...] = (
    ("EMAIL", _EMAIL, _always),
    ("PAN", _PAN, _always),
    ("AADHAAR", _AADHAAR, _is_aadhaar),
    ("PHONE", _PHONE, _always),
    ("ACCOUNT", _ACCOUNT, _always),
    ("PIN", _PIN, _not_an_amount),
)


def _find_spans(normalised: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    for label, pattern, accept in _DETECTORS:
        for match in pattern.finditer(normalised):
            start, end = match.span()
            overlaps = any(
                start < taken_end and taken_start < end for taken_start, taken_end, _ in spans
            )
            if not overlaps and accept(normalised, match):
                spans.append((start, end, label))
    return sorted(spans)


def _placeholder(vault: Vault, label: str, original: str) -> str:
    for placeholder, value in vault.items():
        if value == original and placeholder.startswith(f"[{label}_"):
            return placeholder
    used = sum(1 for placeholder in vault if placeholder.startswith(f"[{label}_"))
    placeholder = f"[{label}_{used}]"
    vault[placeholder] = original
    return placeholder


def redact(text: str, vault: Mapping[str, str] | None = None) -> tuple[str, Vault]:
    """Return ``(masked_text, vault)``.

    Pass the vault from earlier conversation turns so the same value keeps the
    same placeholder and numbering continues. The input mapping is not modified.
    """
    result_vault: Vault = dict(vault or {})
    pieces: list[str] = []
    cursor = 0
    for start, end, label in _find_spans(normalise_digits(text)):
        pieces.append(text[cursor:start])
        pieces.append(_placeholder(result_vault, label, text[start:end]))
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces), result_vault


def restore(text: str, vault: Mapping[str, str]) -> str:
    """Put the original values back. Unknown placeholders are left as they are."""
    return _PLACEHOLDER.sub(lambda match: vault.get(match.group(), match.group()), text)


#: Known values shorter than this are left alone: they would match ordinary words.
MIN_KNOWN_LENGTH = 4


def _known_replacer(vault: Vault, label: str) -> Callable[[re.Match[str]], str]:
    def replace(match: re.Match[str]) -> str:
        return _placeholder(vault, label, match.group())

    return replace


def mask_known(
    text: str, known: Mapping[str, list[str]], vault: Mapping[str, str] | None = None
) -> tuple[str, Vault]:
    """Mask values the caller already knows, such as a citizen's typed name and address.

    ``known`` maps a label (``NAME`` or ``ADDRESS``) to the values to hide. Matching
    ignores case and spacing differences; the longest values are replaced first,
    so a full name is one placeholder and a lone surname still gets one.
    """
    result_vault: Vault = dict(vault or {})
    values = sorted(
        (
            (label, " ".join(value.split()))
            for label, items in known.items()
            for value in items
            if len(value.strip()) >= MIN_KNOWN_LENGTH
        ),
        key=lambda pair: len(pair[1]),
        reverse=True,
    )
    for label, value in values:
        pattern = re.compile(
            r"(?<!\w)" + r"\s+".join(re.escape(part) for part in value.split()) + r"(?!\w)",
            re.IGNORECASE,
        )
        text = pattern.sub(_known_replacer(result_vault, label), text)
    return text, result_vault
