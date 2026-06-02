"""Base settings for CineLocal."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    value = os.getenv(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "django-insecure-cinelocal-local-development-only",
)

DEBUG = env_bool("DJANGO_DEBUG", default=False)

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "catalogo",
    "biblioteca",
    "player",
    "integracoes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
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
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / os.getenv("DJANGO_SQLITE_NAME", "db.sqlite3"),
        "OPTIONS": {
            "timeout": int(os.getenv("DJANGO_SQLITE_TIMEOUT_SECONDS", "20")),
        },
    }
}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SUPERFLIX_BASE_URL = os.getenv("SUPERFLIX_BASE_URL", "https://superflixapi.best")
SUPERFLIX_TIMEOUT = float(os.getenv("SUPERFLIX_TIMEOUT", "10.0"))
SUPERFLIX_CATALOG_CACHE_MINUTES = int(
    os.getenv("SUPERFLIX_CATALOG_CACHE_MINUTES", "30")
)
SUPERFLIX_SEARCH_TIMEOUT_SECONDS = float(
    os.getenv("SUPERFLIX_SEARCH_TIMEOUT_SECONDS", "4.0")
)
SUPERFLIX_CHANNELS_CACHE_MINUTES = int(
    os.getenv("SUPERFLIX_CHANNELS_CACHE_MINUTES", "30")
)
SUPERFLIX_CHANNELS_TIMEOUT_SECONDS = float(
    os.getenv("SUPERFLIX_CHANNELS_TIMEOUT_SECONDS", "6.0")
)

TMDB_API_TOKEN = os.getenv("TMDB_API_TOKEN", "")
TMDB_LANGUAGE = os.getenv("TMDB_LANGUAGE", "pt-BR")
TMDB_REGION = os.getenv("TMDB_REGION", "BR")
TMDB_CACHE_TTL_HOURS = int(os.getenv("TMDB_CACHE_TTL_HOURS", "168"))
TMDB_TIMEOUT = float(os.getenv("TMDB_TIMEOUT", "10.0"))
TMDB_SEARCH_TIMEOUT_SECONDS = float(os.getenv("TMDB_SEARCH_TIMEOUT_SECONDS", "4.0"))
CARD_METADATA_REMOTE_LIMIT = int(os.getenv("CARD_METADATA_REMOTE_LIMIT", "4"))
CARD_METADATA_ASYNC_BATCH_SIZE = int(os.getenv("CARD_METADATA_ASYNC_BATCH_SIZE", "4"))
CARD_METADATA_ASYNC_MAX_BATCHES_PER_PAGE = int(
    os.getenv("CARD_METADATA_ASYNC_MAX_BATCHES_PER_PAGE", "6")
)

SEARCH_RESULT_LIMIT = int(os.getenv("SEARCH_RESULT_LIMIT", "24"))
SEARCH_PAGE_SIZE = int(os.getenv("SEARCH_PAGE_SIZE", str(SEARCH_RESULT_LIMIT)))
SEARCH_MAX_PROVIDER_PAGES = int(os.getenv("SEARCH_MAX_PROVIDER_PAGES", "5"))
SEARCH_MIN_QUERY_LENGTH = int(os.getenv("SEARCH_MIN_QUERY_LENGTH", "2"))
SEARCH_CACHE_MINUTES = int(os.getenv("SEARCH_CACHE_MINUTES", "15"))
CHANNELS_PAGE_SIZE = int(os.getenv("CHANNELS_PAGE_SIZE", "40"))
CHANNELS_MAX_PROVIDER_PAGES = int(os.getenv("CHANNELS_MAX_PROVIDER_PAGES", "5"))
CHANNELS_BLOCK_ADULT_CONTENT = env_bool("CHANNELS_BLOCK_ADULT_CONTENT", default=True)
CHANNELS_BLOCKED_CATEGORIES = env_list(
    "CHANNELS_BLOCKED_CATEGORIES",
    "adulto,adult,xxx,18+,porn,pornô,porno,erótico,erotico",
)
CHANNELS_BLOCKED_KEYWORDS = env_list(
    "CHANNELS_BLOCKED_KEYWORDS",
    "adulto,adult,xxx,18+,porn,pornô,porno,erótico,erotico,sex,sexy,playboy",
)

POMFY_ENABLED = env_bool("POMFY_ENABLED", default=True)
POMFY_BASE_URL = os.getenv("POMFY_BASE_URL", "https://api.pomfy.stream")
POMFY_CATALOG_CACHE_MINUTES = int(os.getenv("POMFY_CATALOG_CACHE_MINUTES", "60"))
POMFY_TIMEOUT_SECONDS = float(os.getenv("POMFY_TIMEOUT_SECONDS", "6.0"))
POMFY_PLAYER_COLOR = os.getenv("POMFY_PLAYER_COLOR", "")
POMFY_SHOW_EPISODE_LIST = env_bool("POMFY_SHOW_EPISODE_LIST", default=False)

BETTERFLIX_ENABLED = env_bool("BETTERFLIX_ENABLED", default=True)
BETTERFLIX_BASE_URL = os.getenv("BETTERFLIX_BASE_URL", "https://betterflix.click")
BETTERFLIX_TIMEOUT_SECONDS = float(os.getenv("BETTERFLIX_TIMEOUT_SECONDS", "6.0"))
BETTERFLIX_RECENTS_CACHE_MINUTES = int(
    os.getenv("BETTERFLIX_RECENTS_CACHE_MINUTES", "30")
)
BETTERFLIX_SHOW_UNKNOWN_PROVIDER = env_bool(
    "BETTERFLIX_SHOW_UNKNOWN_PROVIDER",
    default=False,
)
BETTERFLIX_DEFAULT_SOURCE = os.getenv("BETTERFLIX_DEFAULT_SOURCE", "")
BETTERFLIX_B2B_KEY = os.getenv("BETTERFLIX_B2B_KEY", "")
BETTERFLIX_APP_ID = os.getenv("BETTERFLIX_APP_ID", "")

DEFAULT_PLAYBACK_PROVIDER = os.getenv("DEFAULT_PLAYBACK_PROVIDER", "superflix")
PREFERRED_PLAYBACK_PROVIDER = (
    os.getenv("PREFERRED_PLAYBACK_PROVIDER", "").strip().lower()
)
PROVIDER_PRIORITY = env_list("PROVIDER_PRIORITY", "superflix,pomfy,betterflix")

SUPERFLIX_PLAYER_SECURITY_MODE = os.getenv(
    "SUPERFLIX_PLAYER_SECURITY_MODE",
    "nolink_only",
)
SUPERFLIX_PLAYER_COLOR = os.getenv("SUPERFLIX_PLAYER_COLOR", "ff5a4f")
SUPERFLIX_PLAYER_HIDE_EXTERNAL_LINK = env_bool(
    "SUPERFLIX_PLAYER_HIDE_EXTERNAL_LINK",
    default=True,
)
SUPERFLIX_PLAYER_HIDE_INTERNAL_EPISODE_LIST = env_bool(
    "SUPERFLIX_HIDE_INTERNAL_EPISODE_LIST",
    default=env_bool("SUPERFLIX_PLAYER_HIDE_INTERNAL_EPISODE_LIST", default=True),
)
SUPERFLIX_PLAYER_TRANSPARENT = env_bool(
    "SUPERFLIX_PLAYER_TRANSPARENT",
    default=False,
)
SUPERFLIX_IFRAME_REFERRER_POLICY = os.getenv(
    "SUPERFLIX_IFRAME_REFERRER_POLICY",
    "no-referrer",
)
SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS = env_bool(
    "SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS",
    default=False,
)

HISTORY_CONSOLIDATION_MINUTES = int(os.getenv("HISTORY_CONSOLIDATION_MINUTES", "10"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_secrets": {
            "()": "config.logging.RedactSecretsFilter",
        },
    },
    "formatters": {
        "local": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_secrets"],
            "formatter": "local",
        },
        "file": {
            "class": "logging.FileHandler",
            "filename": LOG_DIR / "cinelocal.log",
            "encoding": "utf-8",
            "filters": ["redact_secrets"],
            "formatter": "local",
        },
    },
    "loggers": {
        "cinelocal": {
            "handlers": ["console", "file"],
            "level": os.getenv("CINELOCAL_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "integracoes": {
            "handlers": ["console", "file"],
            "level": os.getenv("CINELOCAL_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "catalogo": {
            "handlers": ["console", "file"],
            "level": os.getenv("CINELOCAL_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "player": {
            "handlers": ["console", "file"],
            "level": os.getenv("CINELOCAL_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}
