"""Custom local configuration checks for Sínema."""

import re
from urllib.parse import urlparse

from django.conf import settings
from django.core.checks import Error, register

from core.constants import BETTERFLIX_SOURCES, PROVIDER_IDS

HEX_RE = re.compile(r"^[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")


@register()
def validate_local_settings(app_configs=None, **_kwargs):
    errors = []
    errors.extend(_check_provider_settings())
    errors.extend(_check_url_settings())
    errors.extend(_check_positive_settings())
    errors.extend(_check_player_settings())
    errors.extend(_check_adult_block_settings())
    return errors


def _check_provider_settings():
    errors = []
    provider_priority = getattr(settings, "PROVIDER_PRIORITY", [])
    invalid_priority = [item for item in provider_priority if item not in PROVIDER_IDS]
    if invalid_priority:
        errors.append(
            Error(
                "PROVIDER_PRIORITY contem providers desconhecidos.",
                hint="Use apenas superflix, pomfy e betterflix.",
                id="sinema.E001",
            )
        )

    default_provider = getattr(settings, "DEFAULT_PLAYBACK_PROVIDER", "")
    if default_provider not in PROVIDER_IDS:
        errors.append(
            Error(
                "DEFAULT_PLAYBACK_PROVIDER invalido.",
                hint="Use superflix, pomfy ou betterflix.",
                id="sinema.E002",
            )
        )

    preferred_provider = getattr(settings, "PREFERRED_PLAYBACK_PROVIDER", "")
    if preferred_provider and preferred_provider not in PROVIDER_IDS:
        errors.append(
            Error(
                "PREFERRED_PLAYBACK_PROVIDER invalido.",
                hint="Use superflix, pomfy, betterflix ou deixe vazio.",
                id="sinema.E003",
            )
        )
    return errors


def _check_url_settings():
    errors = []
    for name in ("SUPERFLIX_BASE_URL", "POMFY_BASE_URL", "BETTERFLIX_BASE_URL"):
        value = str(getattr(settings, name, "") or "")
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            errors.append(
                Error(
                    f"{name} deve ser uma URL HTTP/HTTPS valida.",
                    id="sinema.E010",
                )
            )
    return errors


def _check_positive_settings():
    names = (
        "SUPERFLIX_TIMEOUT",
        "SUPERFLIX_SEARCH_TIMEOUT_SECONDS",
        "SUPERFLIX_CHANNELS_TIMEOUT_SECONDS",
        "TMDB_TIMEOUT",
        "TMDB_SEARCH_TIMEOUT_SECONDS",
        "POMFY_TIMEOUT_SECONDS",
        "BETTERFLIX_TIMEOUT_SECONDS",
        "SEARCH_PAGE_SIZE",
        "SEARCH_RESULT_LIMIT",
        "CHANNELS_PAGE_SIZE",
        "CARD_METADATA_REMOTE_LIMIT",
    )
    errors = []
    for name in names:
        value = getattr(settings, name, None)
        if not isinstance(value, int | float) or value <= 0:
            errors.append(
                Error(
                    f"{name} deve ser positivo.",
                    id="sinema.E020",
                )
            )
    return errors


def _check_player_settings():
    errors = []
    source = str(getattr(settings, "BETTERFLIX_DEFAULT_SOURCE", "") or "").strip()
    if source and source not in BETTERFLIX_SOURCES:
        errors.append(
            Error(
                "BETTERFLIX_DEFAULT_SOURCE invalido.",
                hint="Use source1, server2, source2, source3, source4 ou deixe vazio.",
                id="sinema.E030",
            )
        )

    color = str(getattr(settings, "POMFY_PLAYER_COLOR", "") or "").strip().lstrip("#")
    if color and not HEX_RE.fullmatch(color):
        errors.append(
            Error(
                "POMFY_PLAYER_COLOR deve ser hexadecimal ou vazio.",
                id="sinema.E031",
            )
        )
    return errors


def _check_adult_block_settings():
    if not getattr(settings, "CHANNELS_BLOCK_ADULT_CONTENT", True):
        return []
    if (
        getattr(settings, "CHANNELS_BLOCKED_CATEGORIES", None)
        and getattr(settings, "CHANNELS_BLOCKED_KEYWORDS", None)
    ):
        return []
    return [
        Error(
            "Listas de bloqueio adulto de canais devem existir.",
            hint=(
                "Configure CHANNELS_BLOCKED_CATEGORIES e "
                "CHANNELS_BLOCKED_KEYWORDS."
            ),
            id="sinema.E040",
        )
    ]
