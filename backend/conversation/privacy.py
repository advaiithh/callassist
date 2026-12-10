"""People's names, masked by IndicNER before any text reaches an LLM (privacy mode).

``redact`` already hides numbers, emails and PIN codes, and ``mask_known`` the
citizen's own typed name and address. With ``NER_PROVIDER=local``, the
self-hosted IndicNER model also finds every other person's name (an officer,
a relative) so it can be masked the same way.

This fails closed: if the name service is down, the request fails rather than
sending unmasked names to a cloud model.
"""

from __future__ import annotations

import functools

from django.conf import settings

from ai.errors import AllProvidersFailedError, ProviderError
from ai.local import LocalNames
from ai.redact import Vault, mask_known

#: Shorter words of a name (initials, "Om") would match ordinary words.
MIN_NAME_WORD = 4


@functools.cache
def _names(url: str, key: str, timeout_s: float) -> LocalNames:
    return LocalNames(url, key, timeout_s=timeout_s)


def mask_people(text: str, vault: Vault) -> tuple[str, Vault]:
    """Mask every person's name IndicNER finds; a no-op unless ``NER_PROVIDER=local``."""
    if settings.NER_PROVIDER != "local" or not text.strip():
        return text, vault
    service = _names(
        settings.LOCAL_MODELS_URL,
        settings.LOCAL_MODELS_KEY,
        float(settings.LOCAL_MODELS_TIMEOUT_SECONDS),
    )
    try:
        people = service.people(text)
    except ProviderError as exc:
        msg = "The name-masking service is unavailable."
        raise AllProvidersFailedError(msg) from exc
    # Each word of a full name too, so a later lone surname is masked as well.
    words = [word for name in people for word in name.split() if len(word) >= MIN_NAME_WORD]
    return mask_known(text, {"NAME": [*people, *words]}, vault)


def reset_name_service() -> None:
    """Forget the cached client (tests, or after changing settings)."""
    _names.cache_clear()
