"""Typed errors for the AI layer. Callers map them to safe, plain-language responses."""

from __future__ import annotations

#: What the citizen sees when the AI could not produce a valid answer.
SAFE_MESSAGE = "We could not understand that well enough. Please type a few more details."


class AIError(Exception):
    """Base class for every AI-layer failure."""


class AIConfigurationError(AIError):
    """Live mode is selected but no usable provider is configured."""


class AIDisabledError(AIError):
    """``AI_KILL_SWITCH=1``: live AI calls are refused."""


class UsageLimitError(AIError):
    """The user has used up today's AI calls."""


class ProviderError(AIError):
    """One provider failed. ``retryable`` covers 429s, 5xx and timeouts."""

    def __init__(self, provider: str, message: str, *, retryable: bool, status: int | None = None):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.retryable = retryable
        self.status = status


class AllProvidersFailedError(AIError):
    """Every provider in the chain failed."""


class InvalidAIOutputError(AIError):
    """The model's answer failed validation even after one repair attempt."""
