"""Tests for the shared view helpers in ``core.api``."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import BaseModel
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.request import Request

from ai.errors import (
    AIConfigurationError,
    AIDisabledError,
    AllProvidersFailedError,
    InvalidAIOutputError,
    UsageLimitError,
)
from core.api import ai_error_to_api, current_uid, parse_body


class Body(BaseModel):
    name: str
    count: int


def fake_request(user: Any) -> Request:
    return cast("Request", SimpleNamespace(user=user))


def test_parse_body_returns_the_model() -> None:
    assert parse_body(Body, {"name": "a", "count": 1}) == Body(name="a", count=1)


def test_parse_body_reports_each_field() -> None:
    with pytest.raises(ValidationError) as caught:
        parse_body(Body, {"count": "many"})

    detail = cast("dict[str, Any]", caught.value.detail)
    assert sorted(error["field"] for error in detail["errors"]) == ["count", "name"]


def test_parse_body_names_the_body_when_it_is_not_an_object() -> None:
    with pytest.raises(ValidationError) as caught:
        parse_body(Body, ["not", "an", "object"])

    detail = cast("dict[str, Any]", caught.value.detail)
    assert detail["errors"][0]["field"] == "body"


def test_current_uid_reads_the_firebase_user() -> None:
    assert current_uid(fake_request(SimpleNamespace(uid="u1"))) == "u1"


@pytest.mark.parametrize("user", [None, SimpleNamespace(), SimpleNamespace(uid="")])
def test_current_uid_without_a_user_is_401(user: Any) -> None:
    with pytest.raises(NotAuthenticated):
        current_uid(fake_request(user))


@pytest.mark.parametrize(
    ("error", "status", "text"),
    [
        (UsageLimitError("used today's help"), 429, "used today's help"),
        (AIDisabledError("switched off"), 503, "switched off"),
        (AIConfigurationError("no keys"), 503, "not set up"),
        (AllProvidersFailedError("down"), 503, "type a few more details"),
        (InvalidAIOutputError("bad"), 503, "type a few more details"),
    ],
)
def test_ai_errors_become_plain_language_api_errors(
    error: Exception, status: int, text: str
) -> None:
    mapped = ai_error_to_api(error)  # type: ignore[arg-type]

    assert mapped.status_code == status
    assert text in str(mapped.detail)
