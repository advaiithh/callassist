"""Tests for the provider registry and the Gemini and Groq adapters (no network)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from google.genai import errors
from pytest_django.fixtures import Settings

from ai.base import LiveConfig, LLMRequest, build_live_providers, get_providers, reset_providers
from ai.errors import AIConfigurationError, ProviderError
from ai.fakes import FakeEmbedder, FakeLLM
from ai.gemini import GeminiEmbedder, GeminiLLM, make_client
from ai.groq import GROQ_BASE_URL, GroqLLM

REQUEST = LLMRequest(prompt="p", system="s", temperature=0.1, timeout_s=5)
CHAT_URL = f"{GROQ_BASE_URL}/chat/completions"


class TestRegistry:
    def test_fake_mode(self, settings: Settings) -> None:
        settings.AI_MODE = "fake"

        chosen = get_providers()

        assert [type(provider) for provider in chosen.llm] == [FakeLLM]
        assert isinstance(chosen.embedder, FakeEmbedder)
        assert chosen.live is False
        assert get_providers() is chosen, "built once per configuration"

    def test_live_without_keys_explains_what_to_set(self, settings: Settings) -> None:
        settings.AI_MODE = "live"

        with pytest.raises(AIConfigurationError, match="GEMINI_API_KEY"):
            get_providers()

    def test_live_groq_then_gemini_by_default(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        settings.AI_MODE = "live"
        settings.GEMINI_API_KEY = "g-key"
        settings.GEMINI_MODEL = "gemini-flash-test"
        settings.GEMINI_EMBED_MODEL = "embed-test"
        settings.GROQ_API_KEY = "q-key"
        monkeypatch.setattr("ai.gemini.make_client", lambda key: SimpleNamespace(key=key))
        reset_providers()

        chosen = get_providers()

        # Groq first: its free tier allows far more requests a day (D-105).
        assert [provider.name for provider in chosen.llm] == ["groq", "gemini"]
        assert isinstance(chosen.embedder, GeminiEmbedder)
        assert chosen.live is True

        settings.LLM_PROVIDER = "gemini"
        reset_providers()
        assert [provider.name for provider in get_providers().llm] == ["gemini", "groq"]

    def test_groq_only(self) -> None:
        chosen = build_live_providers(LiveConfig(groq_key="k", groq_model="m"))

        assert [provider.name for provider in chosen.llm] == ["groq"]
        assert chosen.embedder is None

    def test_full_live_configuration(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("ai.gemini.make_client", lambda key: SimpleNamespace(key=key))

        chosen = build_live_providers(
            LiveConfig(
                gemini_key="g",
                gemini_model="flash",
                gemini_tts_model="tts",
                gemini_embed_model="embed",
                groq_key="q",
                groq_model="oss",
                groq_asr_model="whisper",
            )
        )

        assert [provider.name for provider in chosen.llm] == ["groq", "gemini"]
        assert [provider.name for provider in chosen.speech] == ["groq", "gemini"]
        assert chosen.tts is not None
        assert chosen.tts.name == "gemini"

    def test_whisper_alone_is_not_a_text_model(self) -> None:
        with pytest.raises(AIConfigurationError):
            build_live_providers(LiveConfig(groq_key="q", groq_asr_model="whisper"))

    def test_a_key_without_a_model_is_not_enough(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("ai.gemini.make_client", lambda key: SimpleNamespace(key=key))

        with pytest.raises(AIConfigurationError):
            build_live_providers(LiveConfig(gemini_key="k", groq_model="m"))


class StubModels:
    def __init__(self, result: Any = None, error: BaseException | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result

    def embed_content(self, **kwargs: Any) -> Any:
        return self.generate_content(**kwargs)


def api_error(code: int) -> errors.APIError:
    return errors.APIError(code, {"error": {"code": code, "message": "x", "status": "X"}})


class TestGemini:
    def test_returns_text_tokens_and_sends_json_config(self) -> None:
        response = SimpleNamespace(
            text='{"a": 1}', usage_metadata=SimpleNamespace(total_token_count=77)
        )
        models = StubModels(result=response)

        result = GeminiLLM(SimpleNamespace(models=models), "gemini-test").generate(REQUEST)

        assert result.text == '{"a": 1}'
        assert result.total_tokens == 77
        assert result.provider == "gemini"
        config = models.calls[0]["config"]
        assert config.response_mime_type == "application/json"
        assert config.temperature == 0.1
        assert config.http_options.timeout == 5000
        assert models.calls[0]["model"] == "gemini-test"

    def test_missing_text_and_usage(self) -> None:
        models = StubModels(result=SimpleNamespace(text=None, usage_metadata=None))

        result = GeminiLLM(SimpleNamespace(models=models), "m").generate(REQUEST)

        assert result.text == ""
        assert result.total_tokens is None

    @pytest.mark.parametrize(
        ("code", "retryable"), [(429, True), (500, True), (503, True), (400, False), (403, False)]
    )
    def test_api_errors_map_to_provider_errors(self, code: int, retryable: bool) -> None:
        models = StubModels(error=api_error(code))

        with pytest.raises(ProviderError) as caught:
            GeminiLLM(SimpleNamespace(models=models), "m").generate(REQUEST)

        assert caught.value.retryable is retryable
        assert caught.value.status == code

    def test_network_timeouts_are_retryable(self) -> None:
        models = StubModels(error=httpx.ReadTimeout("slow"))

        with pytest.raises(ProviderError) as caught:
            GeminiLLM(SimpleNamespace(models=models), "m").generate(REQUEST)

        assert caught.value.retryable is True

    def test_embedder(self) -> None:
        response = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.1, 0.2]), SimpleNamespace(values=None)]
        )
        embedder = GeminiEmbedder(SimpleNamespace(models=StubModels(result=response)), "e")

        assert embedder.embed(["a", "b"]) == [[0.1, 0.2], []]

    def test_embedder_errors(self) -> None:
        embedder = GeminiEmbedder(SimpleNamespace(models=StubModels(error=api_error(429))), "e")

        with pytest.raises(ProviderError):
            embedder.embed(["a"])

    def test_make_client_builds_an_sdk_client_offline(self) -> None:
        client = make_client("test-key")

        assert hasattr(client, "models")


class TestGroq:
    @respx.mock
    def test_success(self) -> None:
        route = respx.post(CHAT_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"x": 1}'}}],
                    "usage": {"total_tokens": 9},
                },
            )
        )

        result = GroqLLM("key", "openai/gpt-oss-120b").generate(REQUEST)

        assert result.text == '{"x": 1}'
        assert result.total_tokens == 9
        sent = route.calls[0].request
        assert sent.headers["Authorization"] == "Bearer key"
        assert b'"response_format":{"type":"json_object"}' in sent.content.replace(b" ", b"")

    @respx.mock
    def test_plain_text_mode_omits_json_format(self) -> None:
        route = respx.post(CHAT_URL).mock(
            return_value=httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})
        )

        GroqLLM("key", "m").generate(LLMRequest(prompt="p", system="s", json_mode=False))

        assert b"response_format" not in route.calls[0].request.content

    @respx.mock
    @pytest.mark.parametrize(
        ("status", "retryable"), [(429, True), (500, True), (503, True), (400, False), (401, False)]
    )
    def test_http_errors(self, status: int, retryable: bool) -> None:
        respx.post(CHAT_URL).mock(return_value=httpx.Response(status, json={}))

        with pytest.raises(ProviderError) as caught:
            GroqLLM("key", "m").generate(REQUEST)

        assert caught.value.retryable is retryable

    @respx.mock
    def test_timeouts_are_retryable(self) -> None:
        respx.post(CHAT_URL).mock(side_effect=httpx.ConnectTimeout("slow"))

        with pytest.raises(ProviderError) as caught:
            GroqLLM("key", "m").generate(REQUEST)

        assert caught.value.retryable is True

    @respx.mock
    @pytest.mark.parametrize("body", [{}, {"choices": []}, {"choices": [{"message": {}}]}])
    def test_malformed_bodies(self, body: dict[str, Any]) -> None:
        respx.post(CHAT_URL).mock(return_value=httpx.Response(200, json=body))

        with pytest.raises(ProviderError) as caught:
            GroqLLM("key", "m").generate(REQUEST)

        assert caught.value.retryable is False

    @respx.mock
    def test_non_json_body(self) -> None:
        respx.post(CHAT_URL).mock(return_value=httpx.Response(200, text="<html>"))

        with pytest.raises(ProviderError):
            GroqLLM("key", "m").generate(REQUEST)
