"""Deterministic fake providers for ``AI_MODE=fake`` (tests, CI and the offline demo).

``FakeLLM`` reads which prompt it was given from the prompt's header line and
answers from ``ai/fake_data/scenarios.json``, choosing a scenario by keywords
in the citizen's (already redacted) text. It records every request in
``calls``, so tests can prove nothing sensitive was sent. Pass ``responder`` to
script worst-case answers, such as a prompt-injection echo.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
import re
from collections.abc import Callable
from importlib import resources
from typing import Any

from ai.audio import silence_wav
from ai.base import LLMRequest, LLMResponse, SpeechResult
from ai.prompts import fenced_block, prompt_id
from ai.schemas import DocumentText

Responder = Callable[[LLMRequest], str]


@functools.cache
def load_fake_data() -> dict[str, Any]:
    """The scripted answers."""
    text = resources.files("ai").joinpath("fake_data", "scenarios.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def match_scenario(text: str) -> dict[str, Any]:
    """The first scenario whose keyword appears in ``text`` (case-insensitive), else the default."""
    data = load_fake_data()
    lowered = text.lower()
    for scenario in data["scenarios"]:
        if any(keyword.lower() in lowered for keyword in scenario["keywords"]):
            return dict(scenario)
    return dict(data["default"])


def _line_value(prompt: str, prefix: str) -> str:
    match = re.search(rf"^{re.escape(prefix)}\s*(.+)$", prompt, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _with_places(extraction: dict[str, Any], message: str) -> dict[str, Any]:
    """Pick a listed city out of the message, as a real model would (``pick_places``)."""
    from legal.local import load_local_offices  # noqa: PLC0415 - only this scenario needs it

    words = f" {re.sub(r'[^a-z0-9]+', ' ', message.lower())} "
    for office in load_local_offices():
        for name in office.area.names:
            if f" {name.lower()} " in words:
                return {
                    **extraction,
                    "state": office.area.state,
                    "entities": {**extraction["entities"], "locations": [name]},
                    "missing_fields": [f for f in extraction["missing_fields"] if f != "locality"],
                }
    return extraction


def _extract_answer(prompt: str) -> str:
    message = fenced_block(prompt, "CITIZEN_MESSAGE")
    scenario = match_scenario(message)
    extraction = scenario["extraction"]
    if scenario.get("pick_places"):
        extraction = _with_places(extraction, message)
    return json.dumps(extraction)


def _followup_answer(prompt: str) -> str:
    field = _line_value(
        prompt, "Write ONE short, polite question asking a citizen for this missing detail:"
    )
    question = load_fake_data()["followup_questions"].get(
        field, f"Could you tell me more about the {field.replace('_', ' ')}?"
    )
    return json.dumps({"field": field, "question_en": question})


def _draft_items_answer(prompt: str) -> str:
    facts = fenced_block(prompt, "FACTS")
    drafted = dict(match_scenario(facts)["draft"])
    # Draft from the confirmed facts when there are any, as a real model would.
    confirmed = [line[2:].strip() for line in facts.splitlines() if line.startswith("- ")]
    if confirmed:
        drafted["items"] = confirmed
    return json.dumps(drafted)


def _translate_answer(prompt: str) -> str:
    language = _line_value(
        prompt, "Translate the text between the markers from English into"
    ).rstrip(".")
    return json.dumps({"text": f"({language}) {fenced_block(prompt, 'TEXT')}"})


def _to_english_answer(prompt: str) -> str:
    return json.dumps({"text": f"(English) {fenced_block(prompt, 'TEXT')}"})


def default_responder(request: LLMRequest) -> str:
    """Answer each known prompt from the scripted data."""
    handler = _HANDLERS.get(prompt_id(request.prompt) or "")
    return handler(request.prompt) if handler else "{}"


@functools.cache
def load_fake_replies() -> dict[str, Any]:
    """Scripted readings of closure replies, PIO replies and photographed letters."""
    text = resources.files("ai").joinpath("fake_data", "replies.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def match_reply(kind: str, reply: str) -> dict[str, Any]:
    """The first ``closure`` or ``rti`` fixture whose keyword is in ``reply``, else the default."""
    data = load_fake_replies()
    lowered = reply.lower()
    for fixture in data[kind]:
        if any(keyword.lower() in lowered for keyword in fixture["keywords"]):
            return dict(fixture)
    return dict(data[f"{kind}_default"])


def _points(prompt: str, label: str) -> list[str]:
    block = fenced_block(prompt, label)
    return [line[2:].strip() for line in block.splitlines() if line.startswith("- ")]


def _point_checks(points: list[str], policy: str) -> list[dict[str, Any]]:
    answered = {"all": len(points), "none": 0, "first": 1, "first_two": 2}[policy]
    return [
        {"point": point, "addressed": index < answered, "quote": ""}
        for index, point in enumerate(points)
    ]


def _closure_answer(prompt: str) -> str:
    fixture = match_reply("closure", fenced_block(prompt, "REPLY"))
    verdict = fixture["verdict"]
    return json.dumps(
        {
            "verdict": verdict,
            "addresses_points": _point_checks(_points(prompt, "POINTS"), fixture["addressed"]),
            "reasons": fixture["reasons"],
            "recommended_next_step": "none"
            if verdict in {"resolved", "unclear"}
            else "cpgrams_appeal",
            "confidence": 0.8,
        }
    )


def _rti_answer(prompt: str) -> str:
    fixture = match_reply("rti", fenced_block(prompt, "REPLY"))
    return json.dumps(
        {
            "refusal": fixture["refusal"],
            "gives_reasons": fixture["gives_reasons"],
            "faa_details_present": fixture["faa_details_present"],
            "sections_cited": fixture["sections_cited"],
            "addresses_items": _point_checks(_points(prompt, "ITEMS"), fixture["addressed"]),
            "summary": fixture["summary"],
        }
    )


_HANDLERS: dict[str, Callable[[str], str]] = {
    "extract.v1": _extract_answer,
    "followup.v1": _followup_answer,
    "draft_items.v1": _draft_items_answer,
    "translate.v1": _translate_answer,
    "to_english.v1": _to_english_answer,
    "closure_check.v1": _closure_answer,
    "rti_reply_check.v1": _rti_answer,
}

#: A photo whose bytes contain ``FIXTURE:<closure fixture id>`` "shows" that fixture's text.
_FIXTURE_MARKER = re.compile(rb"FIXTURE:([a-z0-9_]+)")


@functools.cache
def load_fake_speech() -> dict[str, Any]:
    """What FakeSpeech 'hears', by language."""
    text = resources.files("ai").joinpath("fake_data", "speech.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


class FakeSpeech:
    """Returns a scripted transcript for the language, whatever the audio contains."""

    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[int, str]] = []

    def transcribe(self, wav: bytes, language_code: str, language_name: str) -> SpeechResult:
        """Record the call (audio size and language only) and answer."""
        del language_name
        self.calls.append((len(wav), language_code))
        data = load_fake_speech()
        heard = data["by_language"].get(language_code, data["default"])
        return SpeechResult(
            transcript=heard["transcript"],
            english=heard["english"],
            language=language_code,
            provider=self.name,
        )


class FakeVision:
    """Reads a photographed letter. A ``FIXTURE:<id>`` marker in the bytes picks the text."""

    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[int, str]] = []

    def read(self, image: bytes, mime_type: str) -> DocumentText:
        """Record the call (size and type only) and return the scripted text."""
        self.calls.append((len(image), mime_type))
        data = load_fake_replies()
        found = _FIXTURE_MARKER.search(image)
        if found:
            fixture_id = found.group(1).decode()
            for fixture in [*data["closure"], *data["rti"]]:
                if fixture["id"] == fixture_id:
                    text = fixture["text"]
                    return DocumentText(
                        text=text, readable=fixture_id != "unreadable" and bool(text)
                    )
        return DocumentText(text=data["documents"]["default"])


class FakeTTS:
    """Returns a short silent WAV, so the playback path can be exercised offline."""

    name = "fake"

    def synthesize(self, text: str, language_code: str) -> bytes:
        """A quarter-second of silence."""
        del text, language_code
        return silence_wav(0.25)


class FakeLLM:
    """A scripted text model that never leaves the process."""

    name = "fake"
    model = "fake-llm"

    def __init__(self, responder: Responder | None = None) -> None:
        self._responder = responder or default_responder
        self.calls: list[LLMRequest] = []

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Record the request and answer it."""
        self.calls.append(request)
        return LLMResponse(
            text=self._responder(request), provider=self.name, model=self.model, latency_ms=0
        )


class FakeEmbedder:
    """Bag-of-words hashing vectors: texts sharing words get similar vectors."""

    name = "fake"
    dimensions = 64

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One normalised vector per text."""
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            bucket = int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.dimensions
            vector[bucket] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
