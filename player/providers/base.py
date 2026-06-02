"""Common playback provider contracts."""

from dataclasses import dataclass

from player import provider_availability

IFRAME_ALLOW = "autoplay *; encrypted-media *; picture-in-picture *; fullscreen *"

ProviderAvailability = provider_availability.ProviderAvailability
STATUS_AVAILABLE = provider_availability.STATUS_CONFIRMED
STATUS_UNAVAILABLE = provider_availability.STATUS_UNAVAILABLE
STATUS_UNKNOWN = provider_availability.STATUS_UNKNOWN
STATUS_UNSUPPORTED = provider_availability.STATUS_UNSUPPORTED
STATUS_ERROR = provider_availability.STATUS_ERROR


@dataclass(frozen=True, slots=True)
class PlaybackEmbed:
    provider_id: str
    display_name: str
    url: str
    allow: str = IFRAME_ALLOW
    referrer_policy: str = "no-referrer"
    sandbox: str = ""


class PlaybackProvider:
    provider_id = ""
    display_name = ""
    supports_movies = False
    supports_episodes = False
    supports_channels = False

    def __init__(self, priority: int = 100):
        self.priority = priority

    def build_movie_url(self, tmdb_id: str, options=None) -> str:
        raise NotImplementedError

    def build_episode_url(
        self,
        tmdb_id: str,
        season: int,
        episode: int,
        options=None,
    ) -> str:
        raise NotImplementedError

    def build_channel_url(self, channel_id: str, options=None) -> str:
        raise NotImplementedError

    def get_iframe_allow(self) -> str:
        return IFRAME_ALLOW

    def get_referrer_policy(self) -> str:
        return "no-referrer"

    def get_sandbox(self) -> str:
        return ""

    def get_status_for_media(
        self,
        media_type: str,
        tmdb_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> ProviderAvailability:
        raise NotImplementedError

    def movie_embed(self, tmdb_id: str) -> PlaybackEmbed:
        return PlaybackEmbed(
            provider_id=self.provider_id,
            display_name=self.display_name,
            url=self.build_movie_url(tmdb_id),
            allow=self.get_iframe_allow(),
            referrer_policy=self.get_referrer_policy(),
            sandbox=self.get_sandbox(),
        )

    def episode_embed(
        self,
        tmdb_id: str,
        *,
        season: int,
        episode: int,
    ) -> PlaybackEmbed:
        return PlaybackEmbed(
            provider_id=self.provider_id,
            display_name=self.display_name,
            url=self.build_episode_url(tmdb_id, season, episode),
            allow=self.get_iframe_allow(),
            referrer_policy=self.get_referrer_policy(),
            sandbox=self.get_sandbox(),
        )
