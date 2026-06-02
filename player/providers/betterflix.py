"""BetterFlix playback provider."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from catalogo.models import CacheCatalogo, TipoIdentificador, TipoMidia
from core.constants import EPISODIC_MEDIA_TYPES
from integracoes.exceptions import BetterFlixError
from integracoes.services.betterflix_client import BetterFlixClient
from player.provider_availability import (
    SOURCE_BETTERFLIX_RECENTS,
    SOURCE_CACHE,
    SOURCE_ERROR,
    SOURCE_MANUAL_TRY,
)
from player.providers.base import (
    IFRAME_ALLOW,
    STATUS_AVAILABLE,
    STATUS_ERROR,
    STATUS_UNAVAILABLE,
    STATUS_UNKNOWN,
    STATUS_UNSUPPORTED,
    PlaybackProvider,
    ProviderAvailability,
)


@dataclass(frozen=True, slots=True)
class RecentIds:
    ids: set[str]
    source: str
    expires_at: datetime | None = None


class BetterFlixPlaybackProvider(PlaybackProvider):
    provider_id = "betterflix"
    display_name = "BetterFlix"
    supports_movies = True
    supports_episodes = True
    supports_channels = False

    def __init__(self, priority: int = 100, client: BetterFlixClient | None = None):
        super().__init__(priority=priority)
        self.client = client or BetterFlixClient()
        self._ids_cache: dict[str, RecentIds] = {}

    def build_movie_url(self, tmdb_id: str, options=None) -> str:
        return self.client.build_movie_url(tmdb_id)

    def build_episode_url(
        self,
        tmdb_id: str,
        season: int,
        episode: int,
        options=None,
    ) -> str:
        return self.client.build_episode_url(
            tmdb_id,
            season=season,
            episode=episode,
        )

    def get_iframe_allow(self) -> str:
        return IFRAME_ALLOW

    def get_referrer_policy(self) -> str:
        return "no-referrer"

    def get_status_for_media(
        self,
        media_type: str,
        tmdb_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> ProviderAvailability:
        recent_kind = self._recent_kind_for_media(media_type)
        if not recent_kind:
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_UNSUPPORTED,
                reason="Indisponivel para este conteudo.",
                source=SOURCE_BETTERFLIX_RECENTS,
                is_selectable=False,
                is_confirmed=False,
                priority=self.priority,
            )
        if media_type != TipoMidia.FILME and (season is None or episode is None):
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_UNSUPPORTED,
                reason="Informe temporada e episodio.",
                source=SOURCE_BETTERFLIX_RECENTS,
                is_selectable=False,
                is_confirmed=False,
                priority=self.priority,
            )

        try:
            recents = self._recent_ids(recent_kind)
        except BetterFlixError:
            if settings.BETTERFLIX_SHOW_UNKNOWN_PROVIDER:
                return self._unknown(media_type, tmdb_id, season, episode)
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_ERROR,
                reason="Nao foi possivel verificar esta opcao agora.",
                source=SOURCE_ERROR,
                is_selectable=False,
                is_confirmed=False,
                priority=self.priority,
            )

        if str(tmdb_id) in recents.ids:
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_AVAILABLE,
                reason="Alternativa disponivel",
                source=recents.source,
                is_selectable=True,
                is_confirmed=True,
                priority=self.priority,
                expires_at=recents.expires_at,
            )
        if settings.BETTERFLIX_SHOW_UNKNOWN_PROVIDER:
            return self._unknown(media_type, tmdb_id, season, episode)
        return ProviderAvailability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            media_type=media_type,
            external_id=str(tmdb_id),
            id_type=TipoIdentificador.TMDB,
            status=STATUS_UNAVAILABLE,
            reason="Indisponivel para este conteudo.",
            source=recents.source,
            is_selectable=False,
            is_confirmed=False,
            priority=self.priority,
            expires_at=recents.expires_at,
        )

    def _recent_ids(self, kind: str) -> RecentIds:
        if kind in self._ids_cache:
            return self._ids_cache[kind]

        cache_key = f"betterflix:recents:{kind}:page:1:limit:100"
        cached = CacheCatalogo.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()
        if cached is not None:
            ids = set(str(item) for item in cached.payload_json)
            recents = RecentIds(
                ids=ids,
                source=SOURCE_CACHE,
                expires_at=cached.expiracao,
            )
            self._ids_cache[kind] = recents
            return recents

        stale = CacheCatalogo.objects.filter(cache_key=cache_key).first()
        try:
            ids = self.client.list_recent_ids(kind, page=1, limit=100)
        except BetterFlixError:
            if stale is not None:
                ids = set(str(item) for item in stale.payload_json)
                recents = RecentIds(
                    ids=ids,
                    source=SOURCE_CACHE,
                    expires_at=stale.expiracao,
                )
                self._ids_cache[kind] = recents
                return recents
            raise

        expires_at = timezone.now() + timedelta(
            minutes=settings.BETTERFLIX_RECENTS_CACHE_MINUTES
        )
        CacheCatalogo.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                "payload_json": sorted(ids),
                "expiracao": expires_at,
            },
        )
        recents = RecentIds(
            ids=ids,
            source=SOURCE_BETTERFLIX_RECENTS,
            expires_at=expires_at,
        )
        self._ids_cache[kind] = recents
        return recents

    def _unknown(
        self,
        media_type: str,
        tmdb_id: str,
        season: int | None,
        episode: int | None,
    ) -> ProviderAvailability:
        return ProviderAvailability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            media_type=media_type,
            external_id=str(tmdb_id),
            id_type=TipoIdentificador.TMDB,
            status=STATUS_UNKNOWN,
            reason="Pode funcionar para este titulo",
            source=SOURCE_MANUAL_TRY,
            is_selectable=True,
            is_confirmed=False,
            priority=self.priority,
        )

    @staticmethod
    def _recent_kind_for_media(media_type: str) -> str:
        if media_type == TipoMidia.FILME:
            return "movies"
        if media_type in EPISODIC_MEDIA_TYPES:
            return "series"
        return ""
