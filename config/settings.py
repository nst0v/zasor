from pathlib import Path
from urllib.parse import urlsplit

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
env.read_env(BASE_DIR / ".env")

DEBUG = env("DEBUG", default=False)
SECRET_KEY = env("SECRET_KEY", default="dev-only-secret-key" if DEBUG else "")
if not DEBUG and SECRET_KEY in {"", "dev-only-secret-key", "replace-with-a-local-development-key"}:
    raise ImproperlyConfigured("Set a private SECRET_KEY before running with DEBUG=False.")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])

# A public URL must not depend on a request's Host header, proxy scheme or tags.
PUBLIC_SITE_URL = env(
    "PUBLIC_SITE_URL", default="https://xn--80aafbeghwdm3cxacme.xn--p1ai"
).rstrip("/")
try:
    _public_url = urlsplit(PUBLIC_SITE_URL)
    _public_port = _public_url.port
except ValueError as error:
    raise ImproperlyConfigured("PUBLIC_SITE_URL has an invalid hostname or port.") from error
if (
    _public_url.scheme != "https"
    or not _public_url.hostname
    or _public_url.username
    or _public_url.password
    or _public_url.path
    or _public_url.query
    or _public_url.fragment
):
    raise ImproperlyConfigured("PUBLIC_SITE_URL must be an HTTPS origin without a path or query.")
try:
    _public_host = _public_url.hostname.encode("idna").decode("ascii").lower()
except UnicodeError as error:
    raise ImproperlyConfigured("PUBLIC_SITE_URL has an invalid hostname.") from error
if ":" in _public_host:
    _public_host = f"[{_public_host}]"
_public_authority = _public_host + (f":{_public_port}" if _public_port not in {None, 443} else "")
PUBLIC_SITE_URL = f"https://{_public_authority}"

SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not DEBUG)

# Only the immediate, trusted nginx peer may supply the client address. Gunicorn
# leaves REMOTE_ADDR empty for Unix sockets; the limiter represents it as "unix".
RATE_LIMIT_TRUSTED_PROXIES = env.list(
    "RATE_LIMIT_TRUSTED_PROXIES",
    default=[] if DEBUG else ["unix", "127.0.0.1", "::1"],
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "core",
    "services",
    "leads",
    "reviews",
    "pages",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.PublicSeoMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "leads.middleware.LeadAttributionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site_settings",
                "services.context_processors.published_services",
                "leads.context_processors.global_lead_form",
            ],
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db(default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
if DATABASES["default"]["ENGINE"] == "django.db.backends.mysql":
    # Preserve the REG.RU production database's Unicode and strict SQL settings.
    DATABASES["default"].setdefault("OPTIONS", {}).update(
        {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"}
    )

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Asia/Omsk"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

if not DEBUG:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"},
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="site@localhost")

NOTIFICATION_CHANNEL = env("NOTIFICATION_CHANNEL", default="telegram")

TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", default="")

MAX_BOT_TOKEN = env("MAX_BOT_TOKEN", default="")
MAX_CHAT_ID = env("MAX_CHAT_ID", default="")
MAX_USER_ID = env("MAX_USER_ID", default="")

# The site's public counter ID; local development stays out of its statistics.
# An explicit env value wins, including 0 to disable tracking in any environment.
YANDEX_METRICA_ID = env.int("YANDEX_METRICA_ID", default=0 if DEBUG else 112393621)
if not 0 <= YANDEX_METRICA_ID <= 9007199254740991:
    raise ImproperlyConfigured("YANDEX_METRICA_ID must be a positive integer, or 0 to disable.")
YANDEX_METRICA_WEBVISOR = env.bool("YANDEX_METRICA_WEBVISOR", default=False)
