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


def default_responder(request: LLMRequest) -> str:
    """Answer each known prompt from the scenario data."""
    name = prompt_id(request.prompt)
    data = load_fake_data()
    if name == "extract.v1":
        scenario = match_scenario(fenced_block(request.prompt, "CITIZEN_MESSAGE"))
        return json.dumps(scenario["extraction"])
    if name == "followup.v1":
        field = _line_value(
            request.prompt,
            "Write ONE short, polite question asking a citizen for this missing detail:",
        )
        question = data["followup_questions"].get(
            field, f"Could you tell me more about the {field.replace('_', ' ')}?"
        )
        return json.dumps({"field": field, "question_en": question})
    if name == "draft_items.v1":
        facts = fenced_block(request.prompt, "FACTS")
        drafted = dict(match_scenario(facts)["draft"])
        # Draft from the confirmed facts when there are any, as a real model would.
        confirmed = [line[2:].strip() for line in facts.splitlines() if line.startswith("- ")]
        if confirmed:
            drafted["items"] = confirmed
        return json.dumps(drafted)
    if name == "translate.v1":
        language = _line_value(
            request.prompt, "Translate the text between the markers from English into"
        ).rstrip(".")
        return json.dumps({"text": f"({language}) {fenced_block(request.prompt, 'TEXT')}"})
    if name == "to_english.v1":
        return json.dumps({"text": f"(English) {fenced_block(request.prompt, 'TEXT')}"})
    return "{}"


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
