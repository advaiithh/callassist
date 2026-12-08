"""Shared helpers for AI-layer tests."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from ai.base import LLMRequest, LLMResponse, Providers, reset_providers
from ai.embed import clear_embedding_cache
from ai.errors import ProviderError
from ai.fakes import FakeEmbedder, FakeLLM
from ai.usage import reset_memory_usage


@pytest.fixture(autouse=True)
def _fresh_ai_state() -> Iterator[None]:
    reset_providers()
    reset_memory_usage()
    clear_embedding_cache()
    yield
    reset_providers()
    reset_memory_usage()
    clear_embedding_cache()


class ScriptedProvider:
    """A provider that replays a script of answers or errors, recording each request."""

    def __init__(self, name: str, script: list[str | ProviderError]) -> None:
        self.name = name
        self.script = list(script)
        self.calls: list[LLMRequest] = []

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        step = self.script.pop(0)
        if isinstance(step, ProviderError):
            raise step
        return LLMResponse(
            text=step, provider=self.name, model=f"{self.name}-model", latency_ms=5, total_tokens=42
        )


def providers(*chain: Any, live: bool = False, embedder: Any = None) -> Providers:
    return Providers(llm=tuple(chain), embedder=embedder, live=live)


def fake_providers(
    responder: Callable[[LLMRequest], str] | None = None, *, live: bool = False
) -> tuple[Providers, FakeLLM]:
    llm = FakeLLM(responder)
    return Providers(llm=(llm,), embedder=FakeEmbedder(), live=live), llm


def retryable(provider: str = "gemini", status: int = 429) -> ProviderError:
    return ProviderError(provider, f"HTTP {status}", retryable=True, status=status)


def fatal(provider: str = "gemini", status: int = 400) -> ProviderError:
    return ProviderError(provider, f"HTTP {status}", retryable=False, status=status)


def as_json(value: dict[str, Any]) -> str:
    return json.dumps(value)
