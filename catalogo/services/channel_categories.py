"""Normalization helpers for live channel categories."""

import re
import unicodedata
from collections.abc import Iterable

from integracoes.dto import SuperFlixChannelCategory, SuperFlixChannelItem

CHANNEL_CATEGORY_NORMALIZER_VERSION = 2

PREFERRED_CATEGORY_LABELS = {
    "24 horas": "24 horas",
    "animes": "Animes",
    "canais aberto": "Canais aberto",
    "canais abertos": "Canais aberto",
    "casa do patrao": "Casa do patrão",
    "filmes": "Filmes",
    "globo": "Globo",
    "infantil": "Infantil",
    "ingles": "Inglês",
    "noticias": "Notícias",
    "reality": "Reality",
    "realitys": "Reality",
    "series": "Séries",
    "variedades": "Variedades",
}

PREFERRED_CATEGORY_ORDER = (
    "24 horas",
    "canais aberto",
    "globo",
    "filmes",
    "series",
    "animes",
    "infantil",
    "noticias",
    "reality",
    "variedades",
    "ingles",
    "casa do patrao",
)

_SINGULAR_COMPATIBILITY = {
    "canais abertos": "canais aberto",
    "canal aberto": "canais aberto",
    "realitys": "reality",
}


def normalize_channel_category_name(value: str) -> str:
    """Return a stable comparable form for channel categories."""
    normalized = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    normalized = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    normalized = normalized.replace("_", " ").replace("-", " ")
    normalized = re.sub(r"[^\w\s]", " ", normalized, flags=re.ASCII)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return _SINGULAR_COMPATIBILITY.get(normalized, normalized)


def slugify_channel_category(value: str) -> str:
    normalized = normalize_channel_category_name(value)
    slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    return slug or "categoria"


def display_channel_category_name(value: str) -> str:
    normalized = normalize_channel_category_name(value)
    if normalized in PREFERRED_CATEGORY_LABELS:
        return PREFERRED_CATEGORY_LABELS[normalized]
    return " ".join(part.capitalize() for part in normalized.split()) or str(value)


def category_matches(channel_category: str, selected_category: str) -> bool:
    if not channel_category or not selected_category:
        return False
    return normalize_channel_category_name(channel_category) == (
        normalize_channel_category_name(selected_category)
    )


def channel_matches_category(
    channel: SuperFlixChannelItem,
    selected_category: str,
) -> bool:
    if not selected_category:
        return True
    return any(
        category_matches(value, selected_category)
        for value in (*channel.categories, channel.genre)
        if value
    )


def category_values_from_channel(channel: SuperFlixChannelItem) -> tuple[str, ...]:
    values = []
    seen = set()
    for value in (*channel.categories, channel.genre):
        normalized = normalize_channel_category_name(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        values.append(value)
    return tuple(values)


def merge_channel_categories(
    endpoint_categories: Iterable[SuperFlixChannelCategory],
    channels: Iterable[SuperFlixChannelItem],
) -> list[SuperFlixChannelCategory]:
    merged: dict[str, SuperFlixChannelCategory] = {}

    for category in endpoint_categories:
        _add_category(merged, category.name, category.raw)

    for channel in channels:
        for value in category_values_from_channel(channel):
            _add_category(merged, value, {})

    return sorted(merged.values(), key=_category_sort_key)


def _add_category(
    merged: dict[str, SuperFlixChannelCategory],
    value: str,
    raw: dict | None,
) -> None:
    normalized = normalize_channel_category_name(value)
    if not normalized or normalized in merged:
        return
    merged[normalized] = SuperFlixChannelCategory(
        name=display_channel_category_name(value),
        slug=slugify_channel_category(value),
        raw=dict(raw or {}),
    )


def _category_sort_key(category: SuperFlixChannelCategory) -> tuple[int, str]:
    normalized = normalize_channel_category_name(category.name)
    try:
        return (PREFERRED_CATEGORY_ORDER.index(normalized), "")
    except ValueError:
        return (len(PREFERRED_CATEGORY_ORDER), category.name.lower())
