import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

from config.proxies import parse_trusted_proxies

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR.parent / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = False
ALLOWED_HOSTS = [
    host for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "axes",
    "api",
    "users",
    "challenges",
    "planning",
    "roadmaps",
    "execution",
    "records",
    "reflections",
    "health",
    "scheduling",
    "growth",
    "notifications",
    "community",
    "attachments",
    "habits",
    "calendarsync",
]
MIDDLEWARE = [
    # First: answers the platform health probe before host and HTTPS checks.
    "config.health_probe.HealthProbeMiddleware",
    # Off unless CHARITYOS_EDGE_PROXY_SECRET is set: then only requests from
    # CharityOS's Cloudflare Worker are answered (config/edge_proxy.py).
    "config.edge_proxy.EdgeProxyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Last, as django-axes requires: it turns a lockout into the 429 response.
    "axes.middleware.AxesMiddleware",
]

# Login throttling (owner decision 4.4, Phase 0C S11): five failures per email
# and IP address are answered normally; the sixth failure is refused with 429
# and locks that combination for 15 minutes. A success resets the count. Covers
# the API login and the Django admin login alike.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 6  # axes counts the failure that triggers the lock
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_USERNAME_CALLABLE = "config.security.axes_username"
AXES_LOCKOUT_CALLABLE = "config.security.lockout_response"
# Our own security log records these events with masked emails (S12); axes'
# verbose log and per-success access log would store raw emails instead.
AXES_VERBOSE = False
AXES_DISABLE_ACCESS_LOG = True
# Masked in the form data axes stores with each failed attempt (it always
# masks the password). The admin form's CSRF token is a secret of that browser.
AXES_SENSITIVE_PARAMETERS = ["username", "ip_address", "csrfmiddlewaretoken"]
# The client address for lockouts and the security log (config/proxies.py).
# Forwarded headers are believed only from these proxies; empty = none.
CHARITYOS_TRUSTED_PROXIES = parse_trusted_proxies(
    os.environ.get("CHARITYOS_TRUSTED_PROXIES", "")
)
AXES_CLIENT_IP_CALLABLE = "config.proxies.axes_client_ip"
# Shared with the Cloudflare Worker when the backend runs on its own host
# (config/edge_proxy.py, docs/operations/cloudflare-deployment.md).
CHARITYOS_EDGE_PROXY_SECRET = os.environ.get("CHARITYOS_EDGE_PROXY_SECRET", "")
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "charityos"),
        "USER": os.environ.get("POSTGRES_USER", "charityos"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "users.User"
# USERNAME_FIELD is protected by a functional unique constraint so mixed-case
# writes outside the model layer cannot bypass email uniqueness.
# Email is unique case-insensitively by the users_user_email_ci_unique
# constraint, not by unique=True. Django reports that as auth.E003 with the
# default backend and as auth.W004 with custom backends (django-axes).
SILENCED_SYSTEM_CHECKS = ["auth.E003", "auth.W004"]

# Security events (Phase 0C, S12): one line each on stderr, which the process
# manager or platform collects. Emails are masked and IPs truncated by
# config.security; nothing secret is ever passed to this logger.
#
# Server errors (unhandled exceptions, DisallowedHost and other
# django.security errors): one redacted line plus traceback each on stderr
# (config/error_logging.py). Without this, DEBUG = False wrote them nowhere.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "security": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
        "errors": {
            "()": "config.error_logging.RedactingFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "handlers": {
        "security": {"class": "logging.StreamHandler", "formatter": "security"},
        "errors": {
            "class": "logging.StreamHandler",
            "formatter": "errors",
            "level": "ERROR",
        },
    },
    "loggers": {
        "charityos.security": {"handlers": ["security"], "level": "INFO"},
        "django.request": {
            "handlers": ["errors"],
            "level": "ERROR",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["errors"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "EXCEPTION_HANDLER": "api.exceptions.exception_handler",
    # A JSON body must be an object (api/parsers.py); forms parse as before.
    "DEFAULT_PARSER_CLASSES": [
        "api.parsers.ObjectJSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# Persist the session cookie across browser restarts (Django's default is
# two weeks). The cookie is HttpOnly; the PWA never stores the session key.
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
CSRF_COOKIE_SAMESITE = "Lax"
# The bundled client reads csrftoken from document.cookie.
CSRF_COOKIE_HTTPONLY = False
CSRF_TRUSTED_ORIGINS = [
    origin
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin
]

# Web Push (notifications/services.py). Generate a pair with
# `manage.py generate_vapid_keys`. The private key is a secret. Without both,
# reminders are still scheduled but no push is sent and the app says so.
CHARITYOS_VAPID_PUBLIC_KEY = os.environ.get("CHARITYOS_VAPID_PUBLIC_KEY", "")
CHARITYOS_VAPID_PRIVATE_KEY = os.environ.get("CHARITYOS_VAPID_PRIVATE_KEY", "")
# Push services require a contact: a mailto: or https: address of the operator.
CHARITYOS_VAPID_SUBJECT = os.environ.get(
    "CHARITYOS_VAPID_SUBJECT", "https://charityos.charity-jk.workers.dev"
)
# Shared with the scheduler (Cloudflare cron trigger) that calls
# POST /api/v1/internal/reminders/dispatch. At least 32 characters.
CHARITYOS_CRON_SECRET = os.environ.get("CHARITYOS_CRON_SECRET", "")

# Private beta (community app): "invite" lets people with a beta invite code
# create an account; "closed" turns sign-up off entirely.
CHARITYOS_SIGNUP_MODE = os.environ.get("CHARITYOS_SIGNUP_MODE", "invite")
if CHARITYOS_SIGNUP_MODE not in ("invite", "closed"):
    CHARITYOS_SIGNUP_MODE = "closed"
# Reset links made by the beta admin are valid for one day.
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24

# Uploads (attachments app). Files are stored in PostgreSQL, so they are in
# every backup. 4 MB per file stays under Vercel's 4.5 MB request limit; the
# per-user quota keeps a free 0.5 GB Neon database from filling up.
CHARITYOS_ATTACHMENT_MAX_BYTES = int(
    os.environ.get("CHARITYOS_ATTACHMENT_MAX_BYTES", str(4 * 1024 * 1024))
)
CHARITYOS_ATTACHMENT_QUOTA_BYTES = int(
    os.environ.get("CHARITYOS_ATTACHMENT_QUOTA_BYTES", str(100 * 1024 * 1024))
)
DATA_UPLOAD_MAX_MEMORY_SIZE = CHARITYOS_ATTACHMENT_MAX_BYTES + 512 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = CHARITYOS_ATTACHMENT_MAX_BYTES + 512 * 1024

# Google Calendar two-way sync (calendarsync app). Create an OAuth client of
# type "Web application" in Google Cloud and set its redirect URI to
# <public url>/api/v1/calendar/google/callback. Without these the app says
# Google Calendar is not set up; the private .ics feed keeps working.
CHARITYOS_GOOGLE_CLIENT_ID = os.environ.get("CHARITYOS_GOOGLE_CLIENT_ID", "")
CHARITYOS_GOOGLE_CLIENT_SECRET = os.environ.get("CHARITYOS_GOOGLE_CLIENT_SECRET", "")
CHARITYOS_GOOGLE_REDIRECT_URI = os.environ.get("CHARITYOS_GOOGLE_REDIRECT_URI", "")
# Fernet key for OAuth tokens at rest (manage.py generate_token_key). Falls
# back to a key derived from DJANGO_SECRET_KEY.
CHARITYOS_TOKEN_KEY = os.environ.get("CHARITYOS_TOKEN_KEY", "")
# How often the scheduler pulls Google changes when nothing else is due. The
# app also pulls whenever it is opened. Lower means a free database sleeps less.
CHARITYOS_CALENDAR_PULL_MINUTES = int(
    os.environ.get("CHARITYOS_CALENDAR_PULL_MINUTES", "60")
)
# Used in event descriptions to link back to CharityOS.
CHARITYOS_PUBLIC_URL = os.environ.get(
    "CHARITYOS_PUBLIC_URL", "https://charityos.charity-jk.workers.dev"
)
