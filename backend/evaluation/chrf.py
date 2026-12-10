"""chrF++ (``sacrebleu``) for translations: character n-grams plus word uni- and bigrams.

chrF++ suits Indian languages better than BLEU: it rewards a correct word
stem even when the inflection differs, which is common in Hindi, Marathi and
Tamil.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from sacrebleu.metrics.chrf import CHRF


def chrf_plus_plus(hypotheses: Sequence[str], references: Sequence[str]) -> float:
    """Corpus chrF++ on a 0-100 scale (one reference per hypothesis)."""
    if len(hypotheses) != len(references):
        msg = "hypotheses and references must have the same length"
        raise ValueError(msg)
    if not references:
        msg = "at least one reference is needed"
        raise ValueError(msg)
    hyps = [unicodedata.normalize("NFC", text) for text in hypotheses]
    refs = [unicodedata.normalize("NFC", text) for text in references]
    return float(CHRF(word_order=2).corpus_score(hyps, [refs]).score)
