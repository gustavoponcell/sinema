"""Refresh SuperFlix live channel caches manually."""

import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integracoes.exceptions import SuperFlixError
from integracoes.services.superflix_channels import SuperFlixChannelsService

logger = logging.getLogger("catalogo")


class Command(BaseCommand):
    help = "Atualiza caches de canais e categorias da SuperFlix."

    def handle(self, *args, **options):
        service = SuperFlixChannelsService()
        limit = settings.CHANNELS_PAGE_SIZE * settings.CHANNELS_MAX_PROVIDER_PAGES
        failures = 0
        channels_count = 0
        categories_count = 0

        try:
            categories = service.list_channel_categories(force_refresh=True)
            categories_count = len(categories.items)
            self.stdout.write(f"categorias: {categories_count} atualizadas.")
        except SuperFlixError as exc:
            failures += 1
            logger.warning(
                "refresh_channels falhou ao atualizar categorias: %s",
                type(exc).__name__,
            )
            self.stderr.write(f"categorias: falha {type(exc).__name__}")

        try:
            channels = service.list_channels(limit=limit, force_refresh=True)
            channels_count = len(channels.items)
            self.stdout.write(f"canais: {channels_count} atualizados.")
        except SuperFlixError as exc:
            failures += 1
            logger.warning(
                "refresh_channels falhou ao atualizar canais: %s",
                type(exc).__name__,
            )
            self.stderr.write(f"canais: falha {type(exc).__name__}")

        if failures and not channels_count and not categories_count:
            raise CommandError("Nenhum cache de canais foi atualizado.")

        self.stdout.write(
            self.style.SUCCESS(
                "refresh_channels concluido: "
                f"categorias={categories_count} canais={channels_count} "
                f"falhas={failures}"
            )
        )
