"""Tests for local quality checks and low-level guardrails."""

from pathlib import Path

import pytest
from django.core.checks import run_checks
from django.test import override_settings

import core.checks  # noqa: F401
from catalogo.models import TipoMidia
from core.constants import EPISODIC_MEDIA_TYPES, MEDIA_TYPES, PROVIDER_IDS
from player.models import ProviderReproducao


def sinema_check_ids():
    return {error.id for error in run_checks() if error.id.startswith("sinema.")}


@override_settings(
    PROVIDER_PRIORITY=["superflix", "pomfy", "betterflix"],
    DEFAULT_PLAYBACK_PROVIDER="superflix",
    PREFERRED_PLAYBACK_PROVIDER="",
    SUPERFLIX_BASE_URL="https://superflixapi.best",
    POMFY_BASE_URL="https://api.pomfy.stream",
    BETTERFLIX_BASE_URL="https://betterflix.click",
    SUPERFLIX_TIMEOUT=10.0,
    SUPERFLIX_SEARCH_TIMEOUT_SECONDS=4.0,
    SUPERFLIX_CHANNELS_TIMEOUT_SECONDS=6.0,
    TMDB_TIMEOUT=10.0,
    TMDB_SEARCH_TIMEOUT_SECONDS=4.0,
    POMFY_TIMEOUT_SECONDS=6.0,
    BETTERFLIX_TIMEOUT_SECONDS=6.0,
    SEARCH_PAGE_SIZE=24,
    SEARCH_RESULT_LIMIT=24,
    CHANNELS_PAGE_SIZE=40,
    CARD_METADATA_REMOTE_LIMIT=4,
    BETTERFLIX_DEFAULT_SOURCE="",
    POMFY_PLAYER_COLOR="",
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto"],
)
def test_custom_checks_pass_with_safe_defaults():
    assert sinema_check_ids() == set()


@pytest.mark.parametrize(
    ("setting_name", "setting_value", "expected_id"),
    [
        ("PROVIDER_PRIORITY", ["superflix", "desconhecido"], "sinema.E001"),
        ("DEFAULT_PLAYBACK_PROVIDER", "desconhecido", "sinema.E002"),
        ("PREFERRED_PLAYBACK_PROVIDER", "desconhecido", "sinema.E003"),
        ("SUPERFLIX_BASE_URL", "not-a-url", "sinema.E010"),
        ("SUPERFLIX_TIMEOUT", 0, "sinema.E020"),
        ("BETTERFLIX_DEFAULT_SOURCE", "source-invalido", "sinema.E030"),
        ("POMFY_PLAYER_COLOR", "zzzzzz", "sinema.E031"),
        ("CHANNELS_BLOCKED_KEYWORDS", [], "sinema.E040"),
    ],
)
def test_custom_checks_detect_invalid_settings(
    settings,
    setting_name,
    setting_value,
    expected_id,
):
    setattr(settings, setting_name, setting_value)

    assert expected_id in sinema_check_ids()


def test_central_constants_match_known_models():
    assert MEDIA_TYPES == set(TipoMidia.values)
    assert EPISODIC_MEDIA_TYPES == {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}
    assert PROVIDER_IDS == set(ProviderReproducao.values)


def test_player_templates_do_not_hardcode_external_player_urls():
    templates = [
        Path("templates/player/player.html"),
        Path("templates/player/escolher_provider.html"),
        Path("templates/player/canal.html"),
    ]
    forbidden = (
        "https://superflixapi.best",
        "https://api.pomfy.stream",
        "https://betterflix.click",
    )

    for template in templates:
        content = template.read_text(encoding="utf-8")
        assert not any(value in content for value in forbidden)
