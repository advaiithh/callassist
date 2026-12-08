"""Authority shortlist for the extraction prompt (top 25 by embedding similarity).

When an embedder is available, the citizen's text and every authority
("name: keywords") are embedded and ranked by cosine similarity. Without one,
or if the embedder fails, the keyword search from ``legal.data`` is used, so
the shortlist is always produced.
"""

from __future__ import annotations

import logging
import math

from ai.base import Embedder
from ai.errors import ProviderError
from legal.data import Authority, load_authorities, search_authorities

logger = logging.getLogger("callassist.ai")

_cache: dict[str, list[list[float]]] = {}


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    norms = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norms if norms else 0.0


def _authority_text(authority: Authority) -> str:
    return f"{authority.name}: {', '.join(authority.keywords)}"


def shortlist_authorities(text: str, embedder: Embedder | None, limit: int = 25) -> list[Authority]:
    """The ``limit`` authorities most relevant to ``text``."""
    if embedder is None:
        return search_authorities(text, limit)
    authorities = load_authorities()
    try:
        if embedder.name not in _cache:
            _cache[embedder.name] = embedder.embed([_authority_text(item) for item in authorities])
        (query,) = embedder.embed([text])
    except (ProviderError, ValueError) as exc:
        logger.warning("authority_embedding_failed fallback=keywords error=%s", type(exc).__name__)
        return search_authorities(text, limit)
    vectors = _cache[embedder.name]
    ranked = sorted(
        zip(authorities, vectors, strict=True),
        key=lambda pair: _cosine(query, pair[1]),
        reverse=True,
    )
    return [authority for authority, _ in ranked[:limit]]


def clear_embedding_cache() -> None:
    """Forget cached authority vectors (tests)."""
    _cache.clear()
