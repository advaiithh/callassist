"""Reading replies from the government: closure replies and PIO replies.

``read_letter`` turns a photo into text (the only step that sees the image).
``check_closure`` and ``assess_rti_reply`` read text that the caller has
already masked, and only label it: what to do next is decided in ``legal/``.
"""

from __future__ import annotations

import logging

from ai.base import Providers, get_providers
from ai.errors import AIConfigurationError, AllProvidersFailedError, ProviderError
from ai.llm import complete_json
from ai.schemas import ClosureVerdict, DocumentText, RtiReplyAssessment
from ai.usage import enforce_ai_policy

logger = logging.getLogger("callassist.ai")

#: What the prompts see when a case has no recorded points.
NO_POINTS = "- (the original points were not recorded)"


def _bullets(points: list[str]) -> str:
    return "\n".join(f"- {point}" for point in points if point.strip()) or NO_POINTS


def read_letter(
    image: bytes, mime_type: str, *, uid: str | None = None, providers: Providers | None = None
) -> DocumentText:
    """The verbatim text of a photographed letter. The image is never stored."""
    chosen = providers or get_providers()
    if not chosen.vision:
        msg = "Reading photos needs a Gemini key and model."
        raise AIConfigurationError(msg)
    enforce_ai_policy(uid, live=chosen.live)
    for provider in chosen.vision:
        try:
            document = provider.read(image, mime_type)
        except ProviderError as exc:
            logger.info(
                "ai_call prompt=read_document provider=%s outcome=error retryable=%s",
                provider.name,
                exc.retryable,
            )
            continue
        logger.info("ai_call prompt=read_document provider=%s outcome=ok", provider.name)
        return document
    msg = "Every vision provider failed."
    raise AllProvidersFailedError(msg)


def check_closure(
    reply: str, points: list[str], *, uid: str | None = None, providers: Providers | None = None
) -> ClosureVerdict:
    """Label a (masked) closure reply against the grievance's (masked) points."""
    if not reply.strip():
        return ClosureVerdict(
            verdict="unclear",
            reasons=["The reply is empty."],
            recommended_next_step="none",
            confidence=1.0,
        )
    return complete_json(
        "closure_check",
        {"points": _bullets(points), "reply": reply},
        ClosureVerdict,
        uid=uid,
        providers=providers,
    )


def assess_rti_reply(
    reply: str, items: list[str], *, uid: str | None = None, providers: Providers | None = None
) -> RtiReplyAssessment:
    """Report what a (masked) PIO reply says about each (masked) item asked for."""
    if not reply.strip():
        return RtiReplyAssessment(
            refusal=False,
            gives_reasons=True,
            faa_details_present=False,
            summary="No reply was received.",
        )
    return complete_json(
        "rti_reply_check",
        {"items": _bullets(items), "reply": reply},
        RtiReplyAssessment,
        uid=uid,
        providers=providers,
    )
