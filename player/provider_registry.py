"""Playback provider registry."""

from django.conf import settings

from player.providers.base import PlaybackProvider
from player.providers.betterflix import BetterFlixPlaybackProvider
from player.providers.pomfy import PomfyPlaybackProvider
from player.providers.superflix import SuperFlixPlaybackProvider
from player.providers.superflix_embed import SuperFlixEmbedProvider


class ProviderRegistry:
    def __init__(
        self,
        providers: list[PlaybackProvider] | None = None,
        superflix_security_mode: str | None = None,
    ):
        self._providers = providers
        self.superflix_security_mode = superflix_security_mode

    def enabled_providers(self) -> list[PlaybackProvider]:
        if self._providers is not None:
            return self._sort(self._providers)

        providers: list[PlaybackProvider] = [
            SuperFlixPlaybackProvider(
                priority=self._priority("superflix"),
                embed_provider=SuperFlixEmbedProvider(
                    security_mode=self.superflix_security_mode
                ),
            ),
        ]
        if settings.POMFY_ENABLED:
            providers.append(PomfyPlaybackProvider(priority=self._priority("pomfy")))
        if settings.BETTERFLIX_ENABLED:
            providers.append(
                BetterFlixPlaybackProvider(priority=self._priority("betterflix"))
            )
        return self._sort(providers)

    def get(self, provider_id: str) -> PlaybackProvider | None:
        provider_id = provider_id.strip().lower()
        for provider in self.enabled_providers():
            if provider.provider_id == provider_id:
                return provider
        return None

    def _priority(self, provider_id: str) -> int:
        try:
            return settings.PROVIDER_PRIORITY.index(provider_id)
        except ValueError:
            return 100

    @staticmethod
    def _sort(providers: list[PlaybackProvider]) -> list[PlaybackProvider]:
        return sorted(providers, key=lambda provider: provider.priority)
