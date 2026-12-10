"""Routing metrics: top-k accuracy of the ranked authorities, and plain accuracy."""

from __future__ import annotations

from collections.abc import Sequence


def top_k_accuracy(
    expected: Sequence[str], ranked: Sequence[Sequence[str]], k: int
) -> float | None:
    """Share of items whose expected authority is among the first ``k`` ranked ones.

    ``None`` when there are no items.
    """
    if k < 1:
        msg = "k must be at least 1"
        raise ValueError(msg)
    if len(expected) != len(ranked):
        msg = "expected and ranked must have the same length"
        raise ValueError(msg)
    if not expected:
        return None
    hits = sum(1 for want, names in zip(expected, ranked, strict=True) if want in names[:k])
    return hits / len(expected)


def accuracy(expected: Sequence[object], predicted: Sequence[object]) -> float | None:
    """Share of exact matches; ``None`` when there are no items."""
    if len(expected) != len(predicted):
        msg = "expected and predicted must have the same length"
        raise ValueError(msg)
    if not expected:
        return None
    hits = sum(1 for want, got in zip(expected, predicted, strict=True) if want == got)
    return hits / len(expected)
