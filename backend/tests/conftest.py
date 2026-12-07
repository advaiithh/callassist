"""Shared pytest fixtures for the backend test suite."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
from django.core.wsgi import get_wsgi_application
from pytest_django.fixtures import Settings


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
