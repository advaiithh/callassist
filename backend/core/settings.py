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
    check_allowed_hosts,
    check_cors_origins,
    ensure_safe_for_production,
    env_bool,
    env_choice,
    env_int,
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
# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. callassist-api.onrender.com) on every web service.
_RENDER_HOST = env_str("RENDER_EXTERNAL_HOSTNAME")
if _RENDER_HOST and _RENDER_HOST not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_RENDER_HOST)
check_allowed_hosts(ALLOWED_HOSTS, debug=DEBUG)

# Domain packages (accounts, cases, legal, ai, ...) are plain Python packages:
# they have no Django models or migrations, so they are not registered here.
INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.RequestSizeLimitMiddleware",
    "core.middleware.ApiSecurityHeadersMiddleware",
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

# Model IDs are configuration, never code: they change often (BUILD_PROMPT rule 7).
GEMINI_API_KEY = env_str("GEMINI_API_KEY")
GEMINI_MODEL = env_str("GEMINI_MODEL")
GEMINI_TTS_MODEL = env_str("GEMINI_TTS_MODEL")
GEMINI_EMBED_MODEL = env_str("GEMINI_EMBED_MODEL")
GROQ_API_KEY = env_str("GROQ_API_KEY")
GROQ_LLM_MODEL = env_str("GROQ_LLM_MODEL", "openai/gpt-oss-120b")
GROQ_ASR_MODEL = env_str("GROQ_ASR_MODEL", "whisper-large-v3")
#: Privacy mode (Phase 9): ``local`` sends recordings only to the self-hosted models.
# The first choice for each AI task (the others that have keys follow as fallbacks).
# Defaults favour the largest free quotas: Groq for text and speech (docs/DECISIONS.md, D-105).
LLM_PROVIDERS = ("groq", "gemini")
LLM_PROVIDER = env_choice("LLM_PROVIDER", LLM_PROVIDERS, default="groq")
SPEECH_PROVIDERS = ("groq", "gemini", "bhashini", "local")
SPEECH_PROVIDER = env_choice("SPEECH_PROVIDER", SPEECH_PROVIDERS, default="groq")
TRANSLATION_PROVIDERS = ("llm", "local", "bhashini")
TRANSLATION_PROVIDER = env_choice("TRANSLATION_PROVIDER", TRANSLATION_PROVIDERS, default="llm")
TTS_PROVIDERS = ("gemini", "bhashini")
TTS_PROVIDER = env_choice("TTS_PROVIDER", TTS_PROVIDERS, default="gemini")
# Bhashini (optional; its free APIs are for proofs of concept, D-106).
BHASHINI_USER_ID = env_str("BHASHINI_USER_ID")
BHASHINI_API_KEY = env_str("BHASHINI_API_KEY")
BHASHINI_PIPELINE_ID = env_str("BHASHINI_PIPELINE_ID")
#: ``local`` masks people's names with IndicNER before any text reaches an LLM.
NER_PROVIDERS = ("none", "local")
NER_PROVIDER = env_choice("NER_PROVIDER", NER_PROVIDERS, default="none")
LOCAL_MODELS_URL = env_str("LOCAL_MODELS_URL", "http://localhost:9000")
LOCAL_MODELS_KEY = env_str("LOCAL_MODELS_KEY")
LOCAL_MODELS_TIMEOUT_SECONDS = env_int("LOCAL_MODELS_TIMEOUT_SECONDS", default=120, minimum=1)

AI_TIMEOUT_SECONDS = env_int("AI_TIMEOUT_SECONDS", default=30, minimum=1)
DAILY_AI_CALLS_PER_USER = env_int("DAILY_AI_CALLS_PER_USER", default=40, minimum=1)
#: ``1`` refuses every live AI call at once (fake mode keeps working).
AI_KILL_SWITCH = env_bool("AI_KILL_SWITCH", default=False)

MAX_AUDIO_SECONDS = env_int("MAX_AUDIO_SECONDS", default=60, minimum=1)
MAX_UPLOAD_BYTES = env_int("MAX_UPLOAD_BYTES", default=2_000_000, minimum=1)

# Uploads (recordings, photos) stay in memory and are never written to disk.
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_BYTES + 64 * 1024
#: Non-file request data (JSON bodies, form fields): the largest is a draft with edits.
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
#: Any body larger than this is refused before it is read (a recording or photo plus
#: the multipart envelope fits comfortably).
MAX_REQUEST_BYTES = env_int("MAX_REQUEST_BYTES", default=2_400_000, minimum=1024)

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

# --------------------------------------------------------------------------- reminders
#: Shared secret the daily GitHub Actions job sends in ``X-Cron-Secret``. Empty disables the job.
CRON_SECRET = env_str("CRON_SECRET")
#: Where the app lives, for links in reminder emails.
APP_URL = env_str("APP_URL", "http://localhost:5173")
EMAIL_BACKEND = env_str("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env_str("EMAIL_HOST")
EMAIL_PORT = env_int("EMAIL_PORT", default=587, minimum=1)
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "CallAssist AI <reminders@localhost>")
#: Conversations (masked turns) and their vaults (the real values behind the placeholders)
#: are deleted this many days after their last use, by the daily job (storage limitation).
SESSION_RETENTION_DAYS = env_int("SESSION_RETENTION_DAYS", default=30, minimum=1)

# --------------------------------------------------------------------------- API
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.auth.FirebaseAuthentication"],
    # Deny by default: public views (such as /api/health/) must opt out explicitly.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # No django.contrib.auth: anonymous requests carry no user object at all.
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_CLASSES": ["core.throttling.IpThrottle", "core.throttling.UserThrottle"],
    # How many proxies sit in front (Render: 1), so the client IP is read from the right
    # X-Forwarded-For hop and cannot be spoofed by the client.
    "NUM_PROXIES": env_int("NUM_PROXIES", default=0, minimum=0),
}

#: Read on every request (core/throttling.py). AI calls also count against the daily quota.
THROTTLE_RATES = {
    "ip": env_str("THROTTLE_IP_RATE", "120/min"),
    "user": env_str("THROTTLE_USER_RATE", "120/min"),
    "ai": env_str("THROTTLE_AI_RATE", "20/min"),
}

CACHES = {
    # Throttle counters. One process on the free plan; use Redis if you scale out.
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])
check_cors_origins(CORS_ALLOWED_ORIGINS, debug=DEBUG)
CORS_ALLOW_CREDENTIALS = False  # bearer tokens, never cookies
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
CORS_ALLOW_HEADERS = ("accept", "authorization", "content-type")
CORS_PREFLIGHT_MAX_AGE = 3600

# --------------------------------------------------------------------------- security
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    # Render terminates TLS and says so in X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", default=True)
    # Render's own health checks come over plain HTTP inside its network.
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    SECURE_HSTS_SECONDS = 31_536_000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    # The API authenticates with bearer tokens, but any cookie Django sets stays HTTPS-only.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# --------------------------------------------------------------------------- logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    # Safety net: masks phone numbers, emails, Aadhaar, PAN, accounts and PIN codes in
    # every line, whatever logged it (core/logfilter.py).
    "filters": {"redact": {"()": "core.logfilter.RedactPersonalData"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["redact"]},
    },
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO").upper()},
}
