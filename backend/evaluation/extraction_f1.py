"""Field-level precision, recall and F1 for extractions, scored like slot filling.

For each field of each item:

- **true positive:** the prediction is filled and equals the expected value;
- **false positive:** the prediction is filled but the expected value is empty or different;
- **false negative:** the expected value is filled but the prediction is empty or different.

A wrong value therefore counts once as a false positive and once as a false
negative. "Empty" means ``None``, ``False`` or ``""``. Strings compare without
case or surrounding spaces. A field missing from an item's expectation is not
scored for that item (for example the authority of an excluded matter).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

Value = str | bool | None

FIELDS: tuple[str, ...] = (
    "request_type",
    "exclusion_reason",
    "government_level",
    "state",
    "authority",
    "life_or_liberty",
)


@dataclass
class FieldScore:
    """Counts for one field; the rates are ``None`` when undefined (nothing to divide by)."""

    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float | None:
        predicted = self.tp + self.fp
        return self.tp / predicted if predicted else None

    @property
    def recall(self) -> float | None:
        expected = self.tp + self.fn
        return self.tp / expected if expected else None

    @property
    def f1(self) -> float | None:
        precision, recall = self.precision, self.recall
        if precision is None or recall is None:
            return None
        if precision + recall == 0:
            return 0.0
        return 2 * precision * recall / (precision + recall)

    @property
    def support(self) -> int:
        """How many items expected a value for this field."""
        return self.tp + self.fn


def _filled(value: Value) -> bool:
    return value not in (None, False, "")


def _same(expected: Value, predicted: Value) -> bool:
    if isinstance(expected, str) and isinstance(predicted, str):
        return expected.strip().casefold() == predicted.strip().casefold()
    return expected == predicted


def score_fields(
    pairs: Iterable[tuple[Mapping[str, Value], Mapping[str, Value]]],
    fields: Sequence[str] = FIELDS,
) -> dict[str, FieldScore]:
    """Score ``(expected, predicted)`` pairs field by field."""
    scores = {name: FieldScore() for name in fields}
    for expected, predicted in pairs:
        for name in fields:
            if name not in expected:
                continue
            want, got = expected[name], predicted.get(name)
            score = scores[name]
            if _filled(want) and _filled(got) and _same(want, got):
                score.tp += 1
                continue
            if _filled(got):
                score.fp += 1
            if _filled(want):
                score.fn += 1
    return scores


def micro(scores: Mapping[str, FieldScore]) -> FieldScore:
    """All fields pooled into one score (micro-average)."""
    total = FieldScore()
    for score in scores.values():
        total.tp += score.tp
        total.fp += score.fp
        total.fn += score.fn
    return total
