"""Small provider availability summaries for visible media cards."""

from django.conf import settings
from django.utils import timezone

from catalogo.models import CacheCatalogo, TipoIdentificador, TipoMidia
from player.provider_availability import (
    SOURCE_CACHE,
    SOURCE_MANUAL_TRY,
    SOURCE_SUPERFLIX_CATALOG,
    STATUS_CONFIRMED,
    STATUS_UNKNOWN,
    ProviderAvailability,
)
from player.provider_registry import ProviderRegistry
from player.providers.base import PlaybackProvider


class ProviderBadgeService:
    """Build display-only badges without opening players or writing history."""

    def __init__(
        self,
        registry: ProviderRegistry | None = None,
        *,
        remote_lookup: bool = True,
    ):
        self.registry = registry or ProviderRegistry()
        self.remote_lookup = remote_lookup
        self.providers: tuple[PlaybackProvider, ...] = tuple(
            self.registry.enabled_providers() if remote_lookup else ()
        )
        self._memo: dict[
            tuple[str, str, int | None, int | None],
            tuple[ProviderAvailability, ...],
        ] = {}

    def badges_for_media(
        self,
        *,
        media_type: str,
        external_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> tuple[ProviderAvailability, ...]:
        key = (media_type, str(external_id), season, episode)
        if key in self._memo:
            return self._memo[key]

        if not self.remote_lookup:
            result = self._cached_badges_for_media(
                media_type=media_type,
                external_id=str(external_id),
                season=season,
                episode=episode,
            )
            self._memo[key] = result
            return result

        badges = []
        for provider in self.providers:
            availability = provider.get_status_for_media(
                media_type,
                str(external_id),
                season=season,
                episode=episode,
            )
            if availability.status not in {STATUS_CONFIRMED, STATUS_UNKNOWN}:
                continue
            badges.append(availability)

        result = tuple(sorted(badges, key=lambda badge: badge.priority))
        self._memo[key] = result
        return result

    def _cached_badges_for_media(
        self,
        *,
        media_type: str,
        external_id: str,
        season: int | None,
        episode: int | None,
    ) -> tuple[ProviderAvailability, ...]:
        badges = [
            ProviderAvailability(
                provider_id="superflix",
                display_name="SuperFlix",
                media_type=media_type,
                external_id=external_id,
                id_type=TipoIdentificador.TMDB,
                status=STATUS_CONFIRMED,
                reason="Opcao principal",
                source=SOURCE_SUPERFLIX_CATALOG,
                is_selectable=True,
                is_confirmed=True,
                priority=self._priority("superflix"),
            )
        ]
        if settings.POMFY_ENABLED and self._pomfy_cached(media_type, external_id):
            badges.append(
                ProviderAvailability(
                    provider_id="pomfy",
                    display_name="Pomfy",
                    media_type=media_type,
                    external_id=external_id,
                    id_type=TipoIdentificador.TMDB,
                    status=STATUS_CONFIRMED,
                    reason="Alternativa disponivel",
                    source=SOURCE_CACHE,
                    is_selectable=True,
                    is_confirmed=True,
                    priority=self._priority("pomfy"),
                )
            )
        if settings.BETTERFLIX_ENABLED:
            if self._betterflix_cached(media_type, external_id):
                badges.append(
                    ProviderAvailability(
                        provider_id="betterflix",
                        display_name="BetterFlix",
                        media_type=media_type,
                        external_id=external_id,
                        id_type=TipoIdentificador.TMDB,
                        status=STATUS_CONFIRMED,
                        reason="Alternativa disponivel",
                        source=SOURCE_CACHE,
                        is_selectable=True,
                        is_confirmed=True,
                        priority=self._priority("betterflix"),
                    )
                )
            elif settings.BETTERFLIX_SHOW_UNKNOWN_PROVIDER:
                badges.append(
                    ProviderAvailability(
                        provider_id="betterflix",
                        display_name="BetterFlix",
                        media_type=media_type,
                        external_id=external_id,
                        id_type=TipoIdentificador.TMDB,
                        status=STATUS_UNKNOWN,
                        reason="Pode funcionar para este titulo",
                        source=SOURCE_MANUAL_TRY,
                        is_selectable=True,
                        is_confirmed=False,
                        priority=self._priority("betterflix"),
                    )
                )
        return tuple(sorted(badges, key=lambda badge: badge.priority))

    def _pomfy_cached(self, media_type: str, external_id: str) -> bool:
        if media_type == TipoMidia.FILME:
            return external_id in self._cached_ids("pomfy:filmes")
        if media_type in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}:
            return external_id in self._cached_ids("pomfy:series")
        return False

    def _betterflix_cached(self, media_type: str, external_id: str) -> bool:
        if media_type == TipoMidia.FILME:
            return external_id in self._cached_ids(
                "betterflix:recents:movies:page:1:limit:100"
            )
        if media_type in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}:
            return external_id in self._cached_ids(
                "betterflix:recents:series:page:1:limit:100"
            )
        return False

    @staticmethod
    def _cached_ids(cache_key: str) -> set[str]:
        cache = CacheCatalogo.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()
        if cache is None or not isinstance(cache.payload_json, list):
            return set()
        ids = set()
        for row in cache.payload_json:
            if isinstance(row, str | int):
                ids.add(str(row))
            elif isinstance(row, dict):
                value = row.get("external_id") or row.get("id") or row.get("tmdb_id")
                if value:
                    ids.add(str(value))
        return ids

    @staticmethod
    def _priority(provider_id: str) -> int:
        try:
            return settings.PROVIDER_PRIORITY.index(provider_id)
        except ValueError:
            return 100
