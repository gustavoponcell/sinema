"""Resolve playback providers for a media item."""

from dataclasses import dataclass

from django.conf import settings

from core.constants import PROVIDER_IDS
from player.models import PreferenciaReproducao
from player.provider_availability import STATUS_CONFIRMED, ProviderAvailability
from player.provider_registry import ProviderRegistry


@dataclass(frozen=True, slots=True)
class PlaybackResolution:
    media_type: str
    external_id: str
    temporada: int | None
    episodio: int | None
    providers: tuple[ProviderAvailability, ...]
    selectable_providers: tuple[ProviderAvailability, ...]
    confirmed_providers: tuple[ProviderAvailability, ...]
    default_provider: ProviderAvailability | None
    preferred_provider_id: str = ""

    @property
    def should_select_provider(self) -> bool:
        if len(self.selectable_providers) > 1:
            return True
        if len(self.selectable_providers) == 1:
            return not self.selectable_providers[0].is_confirmed
        return False

    @property
    def should_open_directly(self) -> bool:
        return bool(self.default_provider) and not self.should_select_provider

    @property
    def has_alternatives(self) -> bool:
        return len(self.selectable_providers) > 1


class PlaybackResolver:
    def __init__(self, registry: ProviderRegistry | None = None):
        self.registry = registry or ProviderRegistry()

    def resolve(
        self,
        *,
        media_type: str,
        external_id: str,
        temporada: int | None = None,
        episodio: int | None = None,
    ) -> PlaybackResolution:
        providers = []
        for provider in self.registry.enabled_providers():
            availability = provider.get_status_for_media(
                media_type,
                external_id,
                season=temporada,
                episode=episodio,
            )
            providers.append(availability)

        ordered = tuple(sorted(providers, key=lambda item: item.priority))
        preferred_id = self._preferred_provider_id(media_type, external_id)
        selectable = self._order_selectable(
            tuple(item for item in ordered if item.is_selectable),
            preferred_id,
        )
        confirmed = tuple(
            item
            for item in selectable
            if item.status == STATUS_CONFIRMED and item.is_confirmed
        )
        default_provider = self._default_provider(confirmed, preferred_id) or (
            selectable[0] if selectable else None
        )
        return PlaybackResolution(
            media_type=media_type,
            external_id=external_id,
            temporada=temporada,
            episodio=episodio,
            providers=ordered,
            selectable_providers=selectable,
            confirmed_providers=confirmed,
            default_provider=default_provider,
            preferred_provider_id=preferred_id,
        )

    @staticmethod
    def _order_selectable(
        providers: tuple[ProviderAvailability, ...],
        preferred_id: str,
    ) -> tuple[ProviderAvailability, ...]:
        if not preferred_id:
            return providers
        preferred = tuple(
            provider
            for provider in providers
            if provider.provider_id == preferred_id
            and provider.status == STATUS_CONFIRMED
            and provider.is_confirmed
        )
        if not preferred:
            return providers
        remaining = tuple(
            provider for provider in providers if provider.provider_id != preferred_id
        )
        return preferred + remaining

    @staticmethod
    def _default_provider(
        providers: tuple[ProviderAvailability, ...],
        preferred_id: str = "",
    ) -> ProviderAvailability | None:
        if not providers:
            return None
        for provider_id in (preferred_id, settings.DEFAULT_PLAYBACK_PROVIDER):
            if not provider_id:
                continue
            for provider in providers:
                if provider.provider_id == provider_id:
                    return provider
        return providers[0]

    @staticmethod
    def _preferred_provider_id(media_type: str, external_id: str) -> str:
        media_preference = (
            PreferenciaReproducao.objects.filter(
                tipo=media_type,
                external_id=str(external_id),
            )
            .values_list("provider", flat=True)
            .first()
        )
        if media_preference in PROVIDER_IDS:
            return media_preference

        global_preference = getattr(settings, "PREFERRED_PLAYBACK_PROVIDER", "")
        if global_preference in PROVIDER_IDS:
            return global_preference

        return ""
