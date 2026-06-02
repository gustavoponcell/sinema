"""Season selection helpers for episodic playback pages."""

from dataclasses import dataclass

from django.urls import reverse

from catalogo.models import Midia, TipoMidia
from integracoes.exceptions import (
    TmdbConnectionError,
    TmdbHTTPError,
    TmdbResponseError,
    TmdbTimeoutError,
    TmdbValidationError,
)
from integracoes.messages import tmdb_message
from integracoes.services.tmdb_client import TmdbClient

EPISODIC_TYPES = {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}


@dataclass(frozen=True, slots=True)
class SeasonOption:
    number: int
    name: str
    episode_count: int | None
    is_current: bool
    player_url_local: str

    @property
    def display_name(self) -> str:
        return self.name or f"Temporada {self.number}"


@dataclass(frozen=True, slots=True)
class SeasonSelection:
    options: tuple[SeasonOption, ...]
    current_season: int
    can_select: bool
    message: str = ""


def get_available_seasons(
    *,
    midia: Midia,
    current_season: int,
) -> SeasonSelection:
    if midia.tipo not in EPISODIC_TYPES:
        return SeasonSelection(
            options=(),
            current_season=current_season,
            can_select=False,
        )

    client = TmdbClient()
    if not client.is_available:
        return _fallback_selection(
            midia=midia,
            current_season=current_season,
            message="Nao foi possivel carregar as temporadas agora.",
        )

    try:
        metadata_result = client.enrich_midia(midia)
    except (
        TmdbConnectionError,
        TmdbHTTPError,
        TmdbResponseError,
        TmdbTimeoutError,
        TmdbValidationError,
    ) as exc:
        return _fallback_selection(
            midia=midia,
            current_season=current_season,
            message=tmdb_message(exc),
        )

    metadata = metadata_result.metadata
    seasons = []
    if metadata is not None:
        seasons = _seasons_from_raw(metadata.raw)

    if not seasons:
        return _fallback_selection(
            midia=midia,
            current_season=current_season,
            message="Nao foi possivel carregar as temporadas agora.",
        )

    options = tuple(
        SeasonOption(
            number=season["number"],
            name=season["name"],
            episode_count=season["episode_count"],
            is_current=season["number"] == current_season,
            player_url_local=_episode_url(midia, season["number"], 1),
        )
        for season in seasons
    )
    return SeasonSelection(
        options=options,
        current_season=current_season,
        can_select=len(options) > 1,
    )


def _seasons_from_raw(raw: dict) -> list[dict[str, object]]:
    seasons_payload = raw.get("seasons")
    seasons = []
    if isinstance(seasons_payload, list):
        for row in seasons_payload:
            if not isinstance(row, dict):
                continue
            number = _positive_int(row.get("season_number"))
            if number is None:
                continue
            if number == 0:
                continue
            seasons.append(
                {
                    "number": number,
                    "name": str(row.get("name") or ""),
                    "episode_count": _positive_int(row.get("episode_count")),
                }
            )

    if seasons:
        return sorted(seasons, key=lambda season: int(season["number"]))

    total = _positive_int(raw.get("number_of_seasons"))
    if not total:
        return []
    return [
        {"number": number, "name": "", "episode_count": None}
        for number in range(1, total + 1)
    ]


def _fallback_selection(
    *,
    midia: Midia,
    current_season: int,
    message: str,
) -> SeasonSelection:
    return SeasonSelection(
        options=(
            SeasonOption(
                number=current_season,
                name="",
                episode_count=None,
                is_current=True,
                player_url_local=_episode_url(midia, current_season, 1),
            ),
        ),
        current_season=current_season,
        can_select=False,
        message=message,
    )


def _episode_url(midia: Midia, season_number: int, episode_number: int) -> str:
    return reverse(
        "player:assistir_episodio",
        kwargs={
            "tipo": midia.tipo,
            "external_id": midia.external_id,
            "temporada": season_number,
            "episodio": episode_number,
        },
    )


def _positive_int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
