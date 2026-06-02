"""Playback provider adapter for the existing SuperFlix embed implementation."""

from catalogo.models import TipoIdentificador, TipoMidia
from player.provider_availability import SOURCE_SUPERFLIX_CATALOG
from player.providers.base import (
    STATUS_AVAILABLE,
    STATUS_UNSUPPORTED,
    PlaybackEmbed,
    PlaybackProvider,
    ProviderAvailability,
)
from player.providers.superflix_embed import SuperFlixEmbedProvider


class SuperFlixPlaybackProvider(PlaybackProvider):
    provider_id = "superflix"
    display_name = "SuperFlix"
    supports_movies = True
    supports_episodes = True
    supports_channels = False

    def __init__(
        self,
        priority: int = 100,
        embed_provider: SuperFlixEmbedProvider | None = None,
    ):
        super().__init__(priority=priority)
        self.embed_provider = embed_provider or SuperFlixEmbedProvider()

    def build_movie_url(self, tmdb_id: str, options=None) -> str:
        return self.embed_provider.movie(tmdb_id).url

    def build_episode_url(
        self,
        tmdb_id: str,
        season: int,
        episode: int,
        options=None,
    ) -> str:
        return self.embed_provider.episode(
            tmdb_id,
            season=season,
            episode=episode,
        ).url

    def get_iframe_allow(self) -> str:
        return self.embed_provider._embed("").allow

    def get_referrer_policy(self) -> str:
        return self.embed_provider._embed("").referrer_policy

    def get_sandbox(self) -> str:
        return self.embed_provider.sandbox()

    def movie_embed(self, tmdb_id: str) -> PlaybackEmbed:
        embed = self.embed_provider.movie(tmdb_id)
        return PlaybackEmbed(
            provider_id=self.provider_id,
            display_name=self.display_name,
            url=embed.url,
            allow=embed.allow,
            referrer_policy=embed.referrer_policy,
            sandbox=embed.sandbox,
        )

    def episode_embed(
        self,
        tmdb_id: str,
        *,
        season: int,
        episode: int,
    ) -> PlaybackEmbed:
        embed = self.embed_provider.episode(tmdb_id, season=season, episode=episode)
        return PlaybackEmbed(
            provider_id=self.provider_id,
            display_name=self.display_name,
            url=embed.url,
            allow=embed.allow,
            referrer_policy=embed.referrer_policy,
            sandbox=embed.sandbox,
        )

    def get_status_for_media(
        self,
        media_type: str,
        tmdb_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> ProviderAvailability:
        if media_type == TipoMidia.FILME:
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_AVAILABLE,
                reason="Opcao principal",
                source=SOURCE_SUPERFLIX_CATALOG,
                is_selectable=True,
                is_confirmed=True,
                priority=self.priority,
            )
        if media_type in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}:
            if season is None or episode is None:
                return ProviderAvailability(
                    provider_id=self.provider_id,
                    display_name=self.display_name,
                    media_type=media_type,
                    external_id=str(tmdb_id),
                    id_type=TipoIdentificador.TMDB,
                    status=STATUS_UNSUPPORTED,
                    reason="Informe temporada e episodio.",
                    source=SOURCE_SUPERFLIX_CATALOG,
                    is_selectable=False,
                    is_confirmed=False,
                    priority=self.priority,
                )
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_AVAILABLE,
                reason="Opcao principal",
                source=SOURCE_SUPERFLIX_CATALOG,
                is_selectable=True,
                is_confirmed=True,
                priority=self.priority,
            )
        return ProviderAvailability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            media_type=media_type,
            external_id=str(tmdb_id),
            id_type=TipoIdentificador.TMDB,
            status=STATUS_UNSUPPORTED,
            reason="Indisponivel para este conteudo.",
            source=SOURCE_SUPERFLIX_CATALOG,
            is_selectable=False,
            is_confirmed=False,
            priority=self.priority,
        )
