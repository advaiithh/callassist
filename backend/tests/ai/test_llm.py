"""Tests for ``complete_json``: fallback, backoff, validation, repair and logging."""

from __future__ import annotations

import logging

import pytest
from pydantic import BaseModel, ValidationError

from ai.errors import AllProvidersFailedError, InvalidAIOutputError
from ai.llm import complete_json, describe_error, parse_json
from ai.schemas import Translation
from tests.ai.conftest import ScriptedProvider, fatal, providers, retryable

GOOD = '{"text": "नमस्ते"}'
VARIABLES = {"text": "Hello", "target_language": "Hindi"}


def run(*chain: ScriptedProvider, sleeps: list[float] | None = None) -> Translation:
    recorded = sleeps if sleeps is not None else []
    return complete_json(
        "translate", VARIABLES, Translation, providers=providers(*chain), sleep=recorded.append
    )


def test_first_provider_success() -> None:
    gemini = ScriptedProvider("gemini", [GOOD])

    assert run(gemini).text == "नमस्ते"
    assert len(gemini.calls) == 1
    assert gemini.calls[0].temperature <= 0.2
    assert gemini.calls[0].json_mode is True


def test_gemini_rate_limited_falls_back_to_groq() -> None:
    gemini = ScriptedProvider("gemini", [retryable(), retryable()])
    groq = ScriptedProvider("groq", [GOOD])
    sleeps: list[float] = []

    assert run(gemini, groq, sleeps=sleeps).text == "नमस्ते"
    assert len(gemini.calls) == 2, "two tries per provider"
    assert len(groq.calls) == 1
    assert sleeps == [0.5], "exponential backoff between the two tries"


def test_retry_succeeds_on_the_same_provider() -> None:
    gemini = ScriptedProvider("gemini", [retryable(status=503), GOOD])
    groq = ScriptedProvider("groq", [])

    assert run(gemini, groq).text == "नमस्ते"
    assert groq.calls == []


def test_non_retryable_error_moves_on_without_retrying() -> None:
    gemini = ScriptedProvider("gemini", [fatal()])
    groq = ScriptedProvider("groq", [GOOD])
    sleeps: list[float] = []

    assert run(gemini, groq, sleeps=sleeps).text == "नमस्ते"
    assert len(gemini.calls) == 1
    assert sleeps == []


def test_all_providers_failing_is_a_typed_error() -> None:
    gemini = ScriptedProvider("gemini", [retryable(), retryable()])
    groq = ScriptedProvider("groq", [retryable("groq", 500), fatal("groq", 401)])

    with pytest.raises(AllProvidersFailedError):
        run(gemini, groq)


def test_malformed_json_gets_one_repair_retry() -> None:
    gemini = ScriptedProvider("gemini", ["not json at all", GOOD])

    assert run(gemini).text == "नमस्ते"
    repair_prompt = gemini.calls[1].prompt
    assert "previous answer was rejected" in repair_prompt
    assert "not valid JSON" in repair_prompt


def test_schema_violation_gets_one_repair_retry() -> None:
    gemini = ScriptedProvider("gemini", ['{"text": ""}', GOOD])

    assert run(gemini).text == "नमस्ते"
    assert "text:" in gemini.calls[1].prompt


def test_still_invalid_after_repair_is_reported_safely() -> None:
    gemini = ScriptedProvider("gemini", ['{"wrong": 1}', '{"still": "wrong"}'])

    with pytest.raises(InvalidAIOutputError):
        run(gemini)


def test_fenced_json_is_accepted() -> None:
    gemini = ScriptedProvider("gemini", ['```json\n{"text": "ok"}\n```'])

    assert run(gemini).text == "ok"


def test_logs_metadata_but_never_content(caplog: pytest.LogCaptureFixture) -> None:
    secret = "Hello-SECRET-CITIZEN-TEXT"
    gemini = ScriptedProvider("gemini", [retryable(), '{"text": "ANSWER-SECRET"}'])

    with caplog.at_level(logging.INFO, logger="callassist.ai"):
        complete_json(
            "translate",
            {"text": secret, "target_language": "Hindi"},
            Translation,
            providers=providers(gemini),
            sleep=lambda _seconds: None,
        )

    logs = caplog.text
    assert "provider=gemini" in logs
    assert "outcome=ok" in logs
    assert "outcome=error_429" in logs
    assert "tokens=42" in logs
    assert "SECRET" not in logs


class Pair(BaseModel):
    name: str
    count: int


def test_describe_error_names_fields_without_values() -> None:
    with pytest.raises(ValidationError) as caught:
        Pair.model_validate({"name": "SENSITIVE-VALUE", "count": "many"})

    description = describe_error(caught.value)

    assert "count" in description
    assert "SENSITIVE-VALUE" not in description
    assert describe_error(ValueError("x")) == "the answer was not valid JSON"


def test_parse_json_rejects_non_json() -> None:
    with pytest.raises(ValueError, match="Expecting value"):
        parse_json("nope", Pair)
