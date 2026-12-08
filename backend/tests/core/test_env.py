"""Tests for the typed environment-variable helpers in ``core.env``."""

from __future__ import annotations

import pytest
from django.core.exceptions import ImproperlyConfigured

from core.env import (
    DEV_SECRET_KEY,
    ensure_safe_for_production,
    env_bool,
    env_choice,
    env_int,
    env_list,
    env_str,
    resolve_secret_key,
)

VAR = "CALLASSIST_TEST_VAR"


@pytest.fixture(autouse=True)
def _clean_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)


class TestEnvStr:
    def test_returns_default_when_unset(self) -> None:
        assert env_str(VAR, "fallback") == "fallback"

    def test_strips_whitespace(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "  value  ")

        assert env_str(VAR) == "value"


class TestEnvBool:
    @pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " True "])
    def test_truthy_values(self, monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
        monkeypatch.setenv(VAR, raw)

        assert env_bool(VAR, default=False) is True

    @pytest.mark.parametrize("raw", ["0", "false", "FALSE", "no", "off"])
    def test_falsy_values(self, monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
        monkeypatch.setenv(VAR, raw)

        assert env_bool(VAR, default=True) is False

    @pytest.mark.parametrize("default", [True, False])
    def test_unset_or_blank_uses_default(
        self, monkeypatch: pytest.MonkeyPatch, default: bool
    ) -> None:
        assert env_bool(VAR, default=default) is default

        monkeypatch.setenv(VAR, "   ")

        assert env_bool(VAR, default=default) is default

    def test_rejects_unknown_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "maybe")

        with pytest.raises(ImproperlyConfigured, match=VAR):
            env_bool(VAR, default=False)


class TestEnvInt:
    def test_blank_uses_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert env_int(VAR, default=40) == 40

        monkeypatch.setenv(VAR, "  ")

        assert env_int(VAR, default=40) == 40

    def test_parses_whole_numbers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, " 60 ")

        assert env_int(VAR, default=1, minimum=1) == 60

    def test_rejects_non_numbers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "sixty")

        with pytest.raises(ImproperlyConfigured, match="whole number"):
            env_int(VAR, default=1)

    def test_rejects_values_below_the_minimum(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "0")

        with pytest.raises(ImproperlyConfigured, match="at least 1"):
            env_int(VAR, default=1, minimum=1)


class TestEnvList:
    def test_unset_returns_copy_of_default(self) -> None:
        default = ["a", "b"]

        result = env_list(VAR, default=default)

        assert result == ["a", "b"]
        assert result is not default

    def test_splits_trims_and_drops_empty_items(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, " localhost , 127.0.0.1,, ")

        assert env_list(VAR) == ["localhost", "127.0.0.1"]

    def test_set_but_empty_means_empty_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "")

        assert env_list(VAR, default=["ignored"]) == []


class TestEnvChoice:
    def test_accepts_a_listed_value_case_insensitively(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(VAR, "LIVE")

        assert env_choice(VAR, ("fake", "live"), default="fake") == "live"

    def test_unset_or_blank_uses_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert env_choice(VAR, ("fake", "live"), default="fake") == "fake"

        monkeypatch.setenv(VAR, "")

        assert env_choice(VAR, ("fake", "live"), default="fake") == "fake"

    def test_rejects_unlisted_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(VAR, "production")

        with pytest.raises(ImproperlyConfigured, match="fake, live"):
            env_choice(VAR, ("fake", "live"), default="fake")


class TestEnsureSafeForProduction:
    def test_demo_modes_are_fine_in_debug(self) -> None:
        ensure_safe_for_production(debug=True, auth_mode="fake", data_backend="memory")

    def test_real_modes_are_fine_in_production(self) -> None:
        ensure_safe_for_production(debug=False, auth_mode="firebase", data_backend="firestore")

    def test_fake_auth_is_refused_in_production(self) -> None:
        with pytest.raises(ImproperlyConfigured, match="AUTH_MODE=fake"):
            ensure_safe_for_production(debug=False, auth_mode="fake", data_backend="firestore")

    def test_memory_backend_is_refused_in_production(self) -> None:
        with pytest.raises(ImproperlyConfigured, match="DATA_BACKEND=memory"):
            ensure_safe_for_production(debug=False, auth_mode="firebase", data_backend="memory")


class TestResolveSecretKey:
    def test_real_key_is_used_as_is(self) -> None:
        assert resolve_secret_key("s3cr3t-value", debug=False) == "s3cr3t-value"

    @pytest.mark.parametrize("raw", ["", "change-me"])
    def test_placeholder_falls_back_to_dev_key_in_debug(self, raw: str) -> None:
        assert resolve_secret_key(raw, debug=True) == DEV_SECRET_KEY

    @pytest.mark.parametrize("raw", ["", "change-me"])
    def test_placeholder_is_refused_outside_debug(self, raw: str) -> None:
        with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
            resolve_secret_key(raw, debug=False)
