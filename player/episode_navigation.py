"""Episode navigation helpers for the local player page."""

from dataclasses import dataclass

from django.urls import reverse

from catalogo.models import Midia
from integracoes.dto import TmdbEpisode


@dataclass(frozen=True, slots=True)
class EpisodeCard:
    season_number: int
    episode_number: int
    name: str
    overview: str
    still_url: str
    air_date: str
    runtime: int | None
    is_current: bool
    is_started: bool
    player_url_local: str

    @property
    def display_title(self) -> str:
        return self.name or f"Episodio {self.episode_number}"

    @property
    def display_runtime(self) -> str:
        if not self.runtime:
            return ""
        return f"{self.runtime} min"


@dataclass(frozen=True, slots=True)
class EpisodeNavigation:
    episodes: tuple[EpisodeCard, ...]
    previous_episode: EpisodeCard | None
    next_episode: EpisodeCard | None
    current_episode: EpisodeCard
    has_metadata: bool
    fallback_message: str = ""


def build_episode_navigation(
    *,
    midia: Midia,
    current_season: int,
    current_episode: int,
    season_episodes: tuple[TmdbEpisode, ...] = (),
    next_season_episodes: tuple[TmdbEpisode, ...] = (),
    started_episodes: set[tuple[int, int]] | None = None,
) -> EpisodeNavigation:
    started_episodes = started_episodes or set()
    has_metadata = bool(season_episodes)

    if has_metadata:
        cards = _cards_from_tmdb(
            midia=midia,
            current_season=current_season,
            current_episode=current_episode,
            episodes=season_episodes,
            started_episodes=started_episodes,
        )
    else:
        cards = _fallback_cards(
            midia=midia,
            current_season=current_season,
            current_episode=current_episode,
            started_episodes=started_episodes,
        )

    current_card = _find_card(cards, current_season, current_episode)
    if current_card is None:
        current_card = _card_from_numbers(
            midia=midia,
            season_number=current_season,
            episode_number=current_episode,
            is_current=True,
            is_started=True,
        )
        cards = tuple(sorted((*cards, current_card), key=_card_sort_key))

    previous_card = _previous_card(cards, current_card)
    next_card = _next_card(cards, current_card)

    if next_card is None and next_season_episodes:
        next_card = _card_from_tmdb(
            midia=midia,
            episode=sorted(next_season_episodes, key=_tmdb_sort_key)[0],
            current_season=current_season,
            current_episode=current_episode,
            started_episodes=started_episodes,
        )

    if next_card is None and not has_metadata:
        next_card = _card_from_numbers(
            midia=midia,
            season_number=current_season,
            episode_number=current_episode + 1,
            is_current=False,
            is_started=False,
        )

    return EpisodeNavigation(
        episodes=cards,
        previous_episode=previous_card,
        next_episode=next_card,
        current_episode=current_card,
        has_metadata=has_metadata,
        fallback_message=(
            "" if has_metadata else "Detalhes dos episodios indisponiveis no momento."
        ),
    )


def _cards_from_tmdb(
    *,
    midia: Midia,
    current_season: int,
    current_episode: int,
    episodes: tuple[TmdbEpisode, ...],
    started_episodes: set[tuple[int, int]],
) -> tuple[EpisodeCard, ...]:
    return tuple(
        _card_from_tmdb(
            midia=midia,
            episode=episode,
            current_season=current_season,
            current_episode=current_episode,
            started_episodes=started_episodes,
        )
        for episode in sorted(episodes, key=_tmdb_sort_key)
    )


def _card_from_tmdb(
    *,
    midia: Midia,
    episode: TmdbEpisode,
    current_season: int,
    current_episode: int,
    started_episodes: set[tuple[int, int]],
) -> EpisodeCard:
    key = (episode.season_number, episode.episode_number)
    return EpisodeCard(
        season_number=episode.season_number,
        episode_number=episode.episode_number,
        name=episode.name,
        overview=episode.overview,
        still_url=episode.still_url,
        air_date=episode.air_date,
        runtime=episode.runtime,
        is_current=key == (current_season, current_episode),
        is_started=key in started_episodes or key == (current_season, current_episode),
        player_url_local=_episode_url(
            midia,
            episode.season_number,
            episode.episode_number,
        ),
    )


def _fallback_cards(
    *,
    midia: Midia,
    current_season: int,
    current_episode: int,
    started_episodes: set[tuple[int, int]],
) -> tuple[EpisodeCard, ...]:
    start = max(1, current_episode - 2)
    stop = current_episode + 3
    return tuple(
        _card_from_numbers(
            midia=midia,
            season_number=current_season,
            episode_number=episode_number,
            is_current=episode_number == current_episode,
            is_started=(current_season, episode_number) in started_episodes
            or episode_number == current_episode,
        )
        for episode_number in range(start, stop)
    )


def _card_from_numbers(
    *,
    midia: Midia,
    season_number: int,
    episode_number: int,
    is_current: bool,
    is_started: bool,
) -> EpisodeCard:
    return EpisodeCard(
        season_number=season_number,
        episode_number=episode_number,
        name="",
        overview="",
        still_url="",
        air_date="",
        runtime=None,
        is_current=is_current,
        is_started=is_started,
        player_url_local=_episode_url(midia, season_number, episode_number),
    )


def _previous_card(
    cards: tuple[EpisodeCard, ...],
    current_card: EpisodeCard,
) -> EpisodeCard | None:
    previous = [
        card
        for card in cards
        if _card_sort_key(card) < _card_sort_key(current_card)
    ]
    return previous[-1] if previous else None


def _next_card(
    cards: tuple[EpisodeCard, ...],
    current_card: EpisodeCard,
) -> EpisodeCard | None:
    next_cards = [
        card
        for card in cards
        if _card_sort_key(card) > _card_sort_key(current_card)
    ]
    return next_cards[0] if next_cards else None


def _find_card(
    cards: tuple[EpisodeCard, ...],
    season_number: int,
    episode_number: int,
) -> EpisodeCard | None:
    for card in cards:
        if (
            card.season_number == season_number
            and card.episode_number == episode_number
        ):
            return card
    return None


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


def _tmdb_sort_key(episode: TmdbEpisode) -> tuple[int, int]:
    return (episode.season_number, episode.episode_number)


def _card_sort_key(card: EpisodeCard) -> tuple[int, int]:
    return (card.season_number, card.episode_number)
