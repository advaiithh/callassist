"""The AI tasks used by the conversation engine, each a thin layer over ``complete_json``.

Every input here is already redacted. These functions build the prompt
variables (the JSON schema, the authority shortlist, the target language) so
callers never assemble prompts by hand.
"""

from __future__ import annotations

import json
import logging
import re

from ai.base import Providers, get_providers
from ai.embed import shortlist_authorities
from ai.errors import ProviderError
from ai.llm import complete_json
from ai.schemas import DraftItems, Extraction, FollowUpQuestion, Translation
from ai.usage import enforce_ai_policy
from legal.data import load_languages

logger = logging.getLogger("callassist.ai")

#: Placeholders such as [APPLICANT_NAME] or [PHONE_0] that a translation must keep intact.
_PLACEHOLDER = re.compile(r"\[[A-Z]+(?:_[A-Z0-9]+)*\]")


def extract(
    text: str, language: str, *, uid: str | None = None, providers: Providers | None = None
) -> Extraction:
    """Classify the citizen's (redacted) words and extract the facts."""
    chosen = providers or get_providers()
    shortlist = shortlist_authorities(text, chosen.embedder)
    return complete_json(
        "extract",
        {
            "citizen_text": text,
            "language": language,
            "schema": json.dumps(Extraction.model_json_schema(), separators=(",", ":")),
            "authorities": "\n".join(f"- {authority.name}" for authority in shortlist),
        },
        Extraction,
        uid=uid,
        providers=chosen,
    )


def follow_up(missing_field: str, summary: str, *, uid: str | None = None,
              providers: Providers | None = None) -> FollowUpQuestion:  # fmt: skip
    """One clarifying question (in English) for a missing field."""
    return complete_json(
        "followup",
        {"missing_field": missing_field, "summary": summary},
        FollowUpQuestion,
        uid=uid,
        providers=providers,
    )


def draft_items(document_kind: str, authority: str, facts: str, *, uid: str | None = None,
                providers: Providers | None = None) -> DraftItems:  # fmt: skip
    """The numbered items (and subject/relief) for a document."""
    return complete_json(
        "draft_items",
        {"document_kind": document_kind, "authority": authority, "facts": facts},
        DraftItems,
        uid=uid,
        providers=providers,
    )


def language_code(name: str) -> str | None:
    """``hi`` for "Hindi": the code a machine-translation service needs."""
    return next((item.code for item in load_languages() if item.name == name), None)


def _machine_translate(
    text: str, source: str, target: str, *, uid: str | None, providers: Providers
) -> str | None:
    """The first dedicated translator's answer that keeps every placeholder, else ``None``."""
    if not providers.translators:
        return None
    enforce_ai_policy(uid, live=providers.live)
    wanted = sorted(_PLACEHOLDER.findall(text))
    for translator in providers.translators:
        try:
            translated = translator.translate(text, source, target)
        except ProviderError as exc:
            logger.info(
                "ai_call prompt=machine_translate provider=%s outcome=error retryable=%s",
                translator.name,
                exc.retryable,
            )
            continue
        if not translated.strip() or sorted(_PLACEHOLDER.findall(translated)) != wanted:
            logger.info(
                "ai_call prompt=machine_translate provider=%s outcome=placeholders_lost",
                translator.name,
            )
            continue
        logger.info("ai_call prompt=machine_translate provider=%s outcome=ok", translator.name)
        return translated
    return None


def translate(text: str, target_language: str, *, uid: str | None = None,
              providers: Providers | None = None) -> str:  # fmt: skip
    """Translate English text into ``target_language`` (a language name, e.g. "Hindi").

    A dedicated translator (``TRANSLATION_PROVIDER``) goes first; its answer is used
    only if every placeholder survives, otherwise the LLM translates.
    """
    chosen = providers or get_providers()
    target = language_code(target_language)
    if target is not None:
        machine = _machine_translate(text, "en", target, uid=uid, providers=chosen)
        if machine is not None:
            return machine
    result = complete_json(
        "translate",
        {"text": text, "target_language": target_language},
        Translation,
        uid=uid,
        providers=chosen,
    )
    return result.text


def to_english(text: str, source_code: str, source_name: str, *, uid: str | None = None,
               providers: Providers | None = None) -> str:  # fmt: skip
    """Translate the citizen's words into English: a dedicated translator first, then the LLM."""
    chosen = providers or get_providers()
    machine = _machine_translate(text, source_code, "en", uid=uid, providers=chosen)
    if machine is not None:
        return machine
    return complete_json(
        "to_english",
        {"source_language": source_name, "text": text},
        Translation,
        uid=uid,
        providers=chosen,
    ).text
