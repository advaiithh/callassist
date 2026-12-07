"""The API answers errors with JSON, never with Django's HTML error pages."""

from __future__ import annotations

from django.test import Client, RequestFactory

from core.views import server_error


def test_unknown_url_returns_json_404(client: Client) -> None:
    response = client.get("/api/does-not-exist/")

    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"detail": "Not found."}


def test_server_error_handler_returns_friendly_json() -> None:
    request = RequestFactory().get("/api/anything/")

    response = server_error(request)

    assert response.status_code == 500
    assert response["Content-Type"] == "application/json"
    assert b"Please try again" in response.content
