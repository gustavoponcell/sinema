"""Pomfy playback provider."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from catalogo.models import CacheCatalogo, TipoIdentificador, TipoMidia
from core.constants import EPISODIC_MEDIA_TYPES
from integracoes.exceptions import PomfyError
from integracoes.services.pomfy_client import PomfyClient
from player.provider_availability import (
    SOURCE_CACHE,
    SOURCE_ERROR,
    SOURCE_POMFY_CATALOG,
)
from player.providers.base import (
    IFRAME_ALLOW,
    STATUS_AVAILABLE,
    STATUS_ERROR,
    STATUS_UNAVAILABLE,
    STATUS_UNSUPPORTED,
    PlaybackProvider,
    ProviderAvailability,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CatalogIds:
    ids: set[str]
    source: str
    expires_at: datetime | None = None


class PomfyPlaybackProvider(PlaybackProvider):
    provider_id = "pomfy"
    display_name = "Pomfy"
    supports_movies = True
    supports_episodes = True
    supports_channels = False

    def __init__(self, priority: int = 100, client: PomfyClient | None = None):
        super().__init__(priority=priority)
        self.client = client or PomfyClient()
        self._ids_cache: dict[str, CatalogIds] = {}

    def build_movie_url(self, tmdb_id: str, options=None) -> str:
        return self.client.build_movie_url(tmdb_id, options=self._player_options())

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
            options=self._player_options(),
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
        catalog_type = self._catalog_type_for_media(media_type)
        if not catalog_type:
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_UNSUPPORTED,
                reason="Indisponivel para este conteudo.",
                source=SOURCE_POMFY_CATALOG,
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
                source=SOURCE_POMFY_CATALOG,
                is_selectable=False,
                is_confirmed=False,
                priority=self.priority,
            )

        try:
            catalog = self._catalog_ids(catalog_type)
        except PomfyError as exc:
            self._log_status(
                media_type=media_type,
                tmdb_id=tmdb_id,
                status=STATUS_ERROR,
                appears_in_ui=False,
                reason=type(exc).__name__,
            )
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

        if str(tmdb_id) not in catalog.ids:
            self._log_status(
                media_type=media_type,
                tmdb_id=tmdb_id,
                status=STATUS_UNAVAILABLE,
                appears_in_ui=False,
                reason=f"id_not_in_pomfy_{catalog_type}",
            )
            return ProviderAvailability(
                provider_id=self.provider_id,
                display_name=self.display_name,
                media_type=media_type,
                external_id=str(tmdb_id),
                id_type=TipoIdentificador.TMDB,
                status=STATUS_UNAVAILABLE,
                reason="Indisponivel para este conteudo.",
                source=catalog.source,
                is_selectable=False,
                is_confirmed=False,
                priority=self.priority,
                expires_at=catalog.expires_at,
            )

        reason = "Alternativa disponivel"
        if media_type in {TipoMidia.ANIME, TipoMidia.DORAMA}:
            reason = "Disponivel como serie neste player"
        self._log_status(
            media_type=media_type,
            tmdb_id=tmdb_id,
            status=STATUS_AVAILABLE,
            appears_in_ui=True,
            reason=catalog_type,
        )
        return ProviderAvailability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            media_type=media_type,
            external_id=str(tmdb_id),
            id_type=TipoIdentificador.TMDB,
            status=STATUS_AVAILABLE,
            reason=reason,
            source=catalog.source,
            is_selectable=True,
            is_confirmed=True,
            priority=self.priority,
            expires_at=catalog.expires_at,
        )

    def _catalog_ids(self, catalog_type: str) -> CatalogIds:
        if catalog_type in self._ids_cache:
            return self._ids_cache[catalog_type]

        cache_key = f"pomfy:{catalog_type}"
        cached = CacheCatalogo.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()
        if cached is not None:
            ids = self._ids_from_payload(cached.payload_json)
            catalog = CatalogIds(
                ids=ids,
                source=SOURCE_CACHE,
                expires_at=cached.expiracao,
            )
            self._ids_cache[catalog_type] = catalog
            self._log_cache(catalog_type, cache_hit=True, cache_expired_used=False)
            return catalog

        stale = CacheCatalogo.objects.filter(cache_key=cache_key).first()
        try:
            ids = (
                self.client.list_movie_ids()
                if catalog_type == "filmes"
                else self.client.list_series_ids()
            )
        except PomfyError:
            if stale is not None:
                ids = self._ids_from_payload(stale.payload_json)
                catalog = CatalogIds(
                    ids=ids,
                    source=SOURCE_CACHE,
                    expires_at=stale.expiracao,
                )
                self._ids_cache[catalog_type] = catalog
                self._log_cache(
                    catalog_type,
                    cache_hit=False,
                    cache_expired_used=True,
                )
                return catalog
            raise

        expires_at = timezone.now() + timedelta(
            minutes=settings.POMFY_CATALOG_CACHE_MINUTES
        )
        CacheCatalogo.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                "payload_json": sorted(str(item) for item in ids),
                "expiracao": expires_at,
            },
        )
        normalized_ids = {str(item) for item in ids}
        catalog = CatalogIds(
            ids=normalized_ids,
            source=SOURCE_POMFY_CATALOG,
            expires_at=expires_at,
        )
        self._ids_cache[catalog_type] = catalog
        self._log_cache(catalog_type, cache_hit=False, cache_expired_used=False)
        return catalog

    @staticmethod
    def _ids_from_payload(payload) -> set[str]:
        if not isinstance(payload, list):
            return set()
        ids = set()
        for row in payload:
            value = PomfyClient._extract_id(row)
            if value:
                ids.add(str(value))
        return ids

    @staticmethod
    def _catalog_type_for_media(media_type: str) -> str:
        if media_type == TipoMidia.FILME:
            return "filmes"
        if media_type in EPISODIC_MEDIA_TYPES:
            return "series"
        return ""

    @staticmethod
    def _player_options() -> dict[str, object]:
        options: dict[str, object] = {}
        if settings.POMFY_SHOW_EPISODE_LIST:
            options["eplist"] = True
        if settings.POMFY_PLAYER_COLOR:
            options["color"] = settings.POMFY_PLAYER_COLOR
        return options

    def _log_cache(
        self,
        catalog_type: str,
        *,
        cache_hit: bool,
        cache_expired_used: bool,
    ) -> None:
        logger.info(
            "pomfy.availability enabled=%s catalog_type=%s cache_hit=%s "
            "cache_expired_used=%s",
            str(settings.POMFY_ENABLED).lower(),
            catalog_type,
            str(cache_hit).lower(),
            str(cache_expired_used).lower(),
        )

    def _log_status(
        self,
        *,
        media_type: str,
        tmdb_id: str,
        status: str,
        appears_in_ui: bool,
        reason: str,
    ) -> None:
        logger.info(
            "pomfy.status enabled=%s media_type=%s tmdb_id=%s status=%s "
            "appears_in_ui=%s reason=%s",
            str(settings.POMFY_ENABLED).lower(),
            media_type,
            str(tmdb_id),
            status,
            str(appears_in_ui).lower(),
            reason,
        )
