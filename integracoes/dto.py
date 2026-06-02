"""DTOs returned by integration services."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class SuperFlixMediaItem:
    external_id: str
    media_type: str
    title: str = ""
    poster_url: str = ""
    year: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SuperFlixGenre:
    name: str
    external_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SuperFlixChannelItem:
    external_id: str
    title: str
    slug: str = ""
    logo_url: str = ""
    categories: tuple[str, ...] = ()
    genre: str = ""
    description: str = ""
    watch_url: str = ""
    embed_url: str = ""
    source_url: str = ""
    provider: str = "superflix"
    media_type: str = "canal"
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def player_url(self) -> str:
        return self.embed_url or self.watch_url or self.source_url


@dataclass(frozen=True, slots=True)
class SuperFlixChannelCategory:
    name: str
    slug: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TmdbMetadata:
    tmdb_id: str
    media_type: str
    title: str = ""
    poster_url: str = ""
    backdrop_url: str = ""
    sinopse: str = ""
    year: int | None = None
    genres: tuple[str, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def display_sinopse(self) -> str:
        return self.sinopse or "Sinopse nao disponivel."

    @property
    def has_poster(self) -> bool:
        return bool(self.poster_url)

    @property
    def external_id(self) -> str:
        return self.tmdb_id

    @property
    def tipo(self) -> str:
        return self.media_type

    @property
    def titulo(self) -> str:
        return self.title

    @property
    def provider_metadata(self) -> str:
        return "tmdb"


@dataclass(frozen=True, slots=True)
class TmdbMetadataResult:
    available: bool
    metadata: TmdbMetadata | None = None
    reason: str = ""
    from_cache: bool = False


@dataclass(frozen=True, slots=True)
class TmdbEpisode:
    episode_number: int
    season_number: int
    name: str = ""
    overview: str = ""
    still_url: str = ""
    air_date: str = ""
    runtime: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TmdbSeasonResult:
    available: bool
    series_id: str = ""
    season_number: int | None = None
    episodes: tuple[TmdbEpisode, ...] = ()
    reason: str = ""
    from_cache: bool = False
