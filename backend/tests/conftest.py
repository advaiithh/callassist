"""Shared pytest fixtures for the backend test suite."""

from __future__ import annotations

import os
import threading
import urllib.request
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
from django.core.wsgi import get_wsgi_application
from pytest_django.fixtures import Settings
from rest_framework.test import APIClient

from cases.repository import reset_memory_repository
from core.timeutil import reset_clock

if TYPE_CHECKING:
    from google.cloud import firestore

EMULATOR_PROJECT_ID = "demo-callassist"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Deselect ``@pytest.mark.emulator`` tests when no Firestore emulator is running.

    ``make test-backend`` always starts the emulator, so the full suite (and
    the coverage gate) includes them. A bare ``pytest`` without the emulator
    deselects them instead of failing or skipping.
    """
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        return
    keep = [item for item in items if item.get_closest_marker("emulator") is None]
    dropped = [item for item in items if item.get_closest_marker("emulator") is not None]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = keep


@pytest.fixture(autouse=True)
def _fresh_memory_repository() -> Iterator[None]:
    """Give every test an empty in-memory store, and a clock that follows its own time."""
    reset_memory_repository()
    reset_clock()
    yield
    reset_memory_repository()
    reset_clock()


def make_client(uid: str | None) -> APIClient:
    """An API client signed in as ``uid`` through the fake verifier (or anonymous)."""
    client = APIClient()
    if uid is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer test:{uid}")
    return client


@pytest.fixture
def alice() -> APIClient:
    """API client signed in as user ``alice``."""
    return make_client("alice")


@pytest.fixture
def bob() -> APIClient:
    """API client signed in as user ``bob``."""
    return make_client("bob")


@pytest.fixture
def anonymous() -> APIClient:
    """API client with no credentials."""
    return make_client(None)


@pytest.fixture
def firestore_client() -> Iterator[firestore.Client]:
    """A Firestore client bound to the emulator; the database is wiped after each test."""
    from google.auth.credentials import AnonymousCredentials  # noqa: PLC0415
    from google.cloud import firestore  # noqa: PLC0415

    host = os.environ["FIRESTORE_EMULATOR_HOST"]
    client = firestore.Client(project=EMULATOR_PROJECT_ID, credentials=AnonymousCredentials())  # type: ignore[no-untyped-call]
    yield client
    wipe = urllib.request.Request(
        f"http://{host}/emulator/v1/projects/{EMULATOR_PROJECT_ID}/databases/(default)/documents",
        method="DELETE",
    )
    with urllib.request.urlopen(wipe, timeout=10):  # noqa: S310 - local emulator URL
        pass


class _QuietHandler(WSGIRequestHandler):
    """Request handler that keeps test output free of access-log lines."""

    def log_message(self, format: str, *args: Any) -> None:
        """Discard the access log."""


@pytest.fixture
def api_server(settings: Settings) -> Iterator[str]:
    """Serve the real Django app over HTTP on a free local port; yield its base URL.

    pytest-django's ``live_server`` assumes a SQL database, which this API does
    not have, so the stdlib WSGI server is used instead.
    """
    settings.ALLOWED_HOSTS = ["127.0.0.1"]
    server = make_server("127.0.0.1", 0, get_wsgi_application(), handler_class=_QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
