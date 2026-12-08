"""Django settings for the CallAssist AI API.

Every value comes from an environment variable (see ``.env.example`` at the
repository root). A local ``.env`` file there is loaded if present; real
environment variables always take precedence over it.

The API is stateless JSON over HTTPS. Data lives in Firestore (Phase 1), so no
SQL database, sessions or Django admin are configured.
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

from core.env import (
    ensure_safe_for_production,
    env_bool,
    env_choice,
    env_list,
    env_str,
    resolve_secret_key,
)

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

load_dotenv(REPO_ROOT / ".env", override=False)

# --------------------------------------------------------------------------- core
DEBUG = env_bool("DJANGO_DEBUG", default=False)
SECRET_KEY = resolve_secret_key(env_str("DJANGO_SECRET_KEY"), debug=DEBUG)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Domain packages (accounts, cases, legal, ai, ...) are plain Python packages:
# they have no Django models or migrations, so they are not registered here.
INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"
WSGI_APPLICATION = "core.wsgi.application"

# Firestore (via firebase-admin) is the only datastore.
DATABASES: dict[str, dict[str, str]] = {}

# --------------------------------------------------------------------------- i18n
LANGUAGE_CODE = "en"
USE_I18N = True
# Statutory deadlines are Indian calendar dates, so "today" must be today in IST.
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True

# --------------------------------------------------------------------------- AI
AI_MODES = ("fake", "live")
#: ``fake`` serves deterministic fixtures and needs no keys; ``live`` calls Gemini/Groq.
AI_MODE = env_choice("AI_MODE", AI_MODES, default="fake")

# --------------------------------------------------------------------------- auth and data
AUTH_MODES = ("firebase", "fake")
#: ``firebase`` verifies real ID tokens; ``fake`` accepts ``test:<uid>`` (DEBUG only).
AUTH_MODE = env_choice("AUTH_MODE", AUTH_MODES, default="firebase")

DATA_BACKENDS = ("firestore", "memory")
#: ``firestore`` is durable; ``memory`` is for tests and the offline demo (DEBUG only).
DATA_BACKEND = env_choice("DATA_BACKEND", DATA_BACKENDS, default="firestore")

ensure_safe_for_production(debug=DEBUG, auth_mode=AUTH_MODE, data_backend=DATA_BACKEND)

FIREBASE_PROJECT_ID = env_str("FIREBASE_PROJECT_ID")
#: Full service-account JSON (production) or a path to the file (local).
FIREBASE_SERVICE_ACCOUNT_JSON = env_str("FIREBASE_SERVICE_ACCOUNT_JSON")
USE_FIRESTORE_EMULATOR = env_bool("USE_FIRESTORE_EMULATOR", default=False)
FIRESTORE_EMULATOR_HOST = env_str("FIRESTORE_EMULATOR_HOST", "localhost:8080")

# --------------------------------------------------------------------------- API
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.auth.FirebaseAuthentication"],
    # Deny by default: public views (such as /api/health/) must opt out explicitly.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # No django.contrib.auth: anonymous requests carry no user object at all.
    "UNAUTHENTICATED_USER": None,
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])
CORS_ALLOW_CREDENTIALS = False

# --------------------------------------------------------------------------- security
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# --------------------------------------------------------------------------- logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO").upper()},
}
