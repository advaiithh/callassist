"""The AI tasks used by the conversation engine, each a thin layer over ``complete_json``.

Every input here is already redacted. These functions build the prompt
variables (the JSON schema, the authority shortlist, the target language) so
callers never assemble prompts by hand.
"""

from __future__ import annotations

import json

from ai.base import Providers, get_providers
from ai.embed import shortlist_authorities
from ai.llm import complete_json
from ai.schemas import DraftItems, Extraction, FollowUpQuestion, Translation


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


def translate(text: str, target_language: str, *, uid: str | None = None,
              providers: Providers | None = None) -> str:  # fmt: skip
    """Translate English text into ``target_language`` (a language name, e.g. "Hindi")."""
    result = complete_json(
        "translate",
        {"text": text, "target_language": target_language},
        Translation,
        uid=uid,
        providers=providers,
    )
    return result.text
