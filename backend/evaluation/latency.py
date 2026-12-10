"""Latency percentiles (p50/p95), with linear interpolation between ranks.

This is the same definition as NumPy's default (``method="linear"``), so the
numbers can be checked with any spreadsheet's ``PERCENTILE.INC``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

#: BUILD_PROMPT quality bar: end of speech to first draft, p95, warm server, live mode.
TARGET_P95_SECONDS = 10.0


def percentile(values: Sequence[float], q: float) -> float:
    """The ``q``-th percentile (0-100) of ``values``."""
    if not values:
        msg = "at least one value is needed"
        raise ValueError(msg)
    if not 0 <= q <= 100:  # noqa: PLR2004 - percent bounds
        msg = "q must be between 0 and 100"
        raise ValueError(msg)
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low, high = math.floor(position), math.ceil(position)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


@dataclass(frozen=True)
class LatencySummary:
    """Seconds for one stage."""

    count: int
    p50: float
    p95: float
    max: float


def summarize(values: Sequence[float]) -> LatencySummary | None:
    """p50, p95 and max of ``values``; ``None`` when there are none."""
    if not values:
        return None
    return LatencySummary(
        count=len(values),
        p50=percentile(values, 50),
        p95=percentile(values, 95),
        max=max(values),
    )
