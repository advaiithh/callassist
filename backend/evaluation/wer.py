"""Word and character error rates (``jiwer``) after a light, script-safe normalisation.

The normalisation works by Unicode category, never with ``\\w``: Indic vowel
signs and viramas are combining marks, which ``\\w`` does not match, so a
regex-based clean-up would cut Hindi or Tamil words apart.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

import jiwer


def normalize(text: str) -> str:
    """NFC, case-folded; punctuation and symbols become spaces, digits ASCII; single spaces.

    Danda (।) and hyphens count as punctuation, so "पीएम-किसान।" and
    "पीएम किसान" compare equal; Bengali "৪৫" and "45" do too. Invisible
    format characters (such as the zero-width joiner) are dropped.
    """
    out: list[str] = []
    for char in unicodedata.normalize("NFC", text).casefold():
        category = unicodedata.category(char)
        if category == "Nd":
            out.append(str(unicodedata.digit(char)))
        elif category[0] in "PS":
            out.append(" ")
        elif category != "Cf":
            out.append(char)
    return " ".join("".join(out).split())


def _prepare(references: Sequence[str], hypotheses: Sequence[str]) -> tuple[list[str], list[str]]:
    if len(references) != len(hypotheses):
        msg = "references and hypotheses must have the same length"
        raise ValueError(msg)
    if not references:
        msg = "at least one reference is needed"
        raise ValueError(msg)
    refs = [normalize(text) for text in references]
    if not all(refs):
        msg = "every reference must contain words"
        raise ValueError(msg)
    return refs, [normalize(text) for text in hypotheses]


def word_error_rate(references: Sequence[str], hypotheses: Sequence[str]) -> float:
    """Corpus WER: (substitutions + deletions + insertions) / reference words."""
    refs, hyps = _prepare(references, hypotheses)
    return float(jiwer.wer(refs, hyps))


def character_error_rate(references: Sequence[str], hypotheses: Sequence[str]) -> float:
    """Corpus CER: the same edit count over characters (spaces included)."""
    refs, hyps = _prepare(references, hypotheses)
    return float(jiwer.cer(refs, hyps))
