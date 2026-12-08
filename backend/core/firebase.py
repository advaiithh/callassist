"""Firebase Admin app and Firestore client factories.

Credentials come from ``FIREBASE_SERVICE_ACCOUNT_JSON``: either the full JSON
(production, as a Render secret) or a path to the file (local development).
ID-token verification needs only the project id, so the app still works for
auth without a service account. With ``USE_FIRESTORE_EMULATOR=1`` the
Firestore client talks to the local emulator using anonymous credentials.
"""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path
from typing import Any

import firebase_admin
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from firebase_admin import credentials
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore

APP_NAME = "callassist"
EMULATOR_PROJECT_ID = "demo-callassist"


def load_service_account(raw: str) -> dict[str, Any] | None:
    """Parse ``FIREBASE_SERVICE_ACCOUNT_JSON`` (JSON text or a file path); ``None`` if blank."""
    value = raw.strip()
    if not value:
        return None
    if not value.startswith("{"):
        path = Path(value)
        if not path.is_file():
            msg = f"FIREBASE_SERVICE_ACCOUNT_JSON points to a missing file: {path}"
            raise ImproperlyConfigured(msg)
        value = path.read_text(encoding="utf-8")
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        msg = "FIREBASE_SERVICE_ACCOUNT_JSON is not valid JSON."
        raise ImproperlyConfigured(msg) from exc
    if not isinstance(parsed, dict):
        msg = "FIREBASE_SERVICE_ACCOUNT_JSON must be a JSON object."
        raise ImproperlyConfigured(msg)
    return parsed


@functools.cache
def get_firebase_app() -> firebase_admin.App:
    """Initialise the Firebase Admin app once per process."""
    account = load_service_account(settings.FIREBASE_SERVICE_ACCOUNT_JSON)
    credential = credentials.Certificate(account) if account else None
    project_id = settings.FIREBASE_PROJECT_ID or (account or {}).get("project_id", "")
    options = {"projectId": project_id} if project_id else {}
    return firebase_admin.initialize_app(credential, options, name=APP_NAME)


@functools.cache
def get_firestore_client() -> firestore.Client:
    """Return the Firestore client for the configured environment."""
    if settings.USE_FIRESTORE_EMULATOR:
        os.environ["FIRESTORE_EMULATOR_HOST"] = settings.FIRESTORE_EMULATOR_HOST
        project = settings.FIREBASE_PROJECT_ID or EMULATOR_PROJECT_ID
        anonymous = AnonymousCredentials()  # type: ignore[no-untyped-call]
        return firestore.Client(project=project, credentials=anonymous)
    os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
    from firebase_admin import firestore as admin_firestore  # noqa: PLC0415 - heavy import

    client: firestore.Client = admin_firestore.client(app=get_firebase_app())
    return client
