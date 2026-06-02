"""Refresh provider availability caches without opening players."""

import logging
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from catalogo.models import CacheCatalogo
from integracoes.exceptions import BetterFlixError, PomfyError
from integracoes.services.betterflix_client import BetterFlixClient
from integracoes.services.pomfy_client import PomfyClient

logger = logging.getLogger("catalogo")


class Command(BaseCommand):
    help = "Atualiza caches de disponibilidade Pomfy/BetterFlix sem montar iframe."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument(
            "--provider",
            choices=["pomfy", "betterflix"],
            help="Provider a atualizar.",
        )
        group.add_argument("--all", action="store_true", help="Atualiza todos.")

    def handle(self, *args, **options):
        providers = (
            ("pomfy", "betterflix") if options["all"] else (options["provider"],)
        )
        updated = 0
        failures = 0
        for provider in providers:
            try:
                if provider == "pomfy":
                    updated += self._refresh_pomfy()
                else:
                    updated += self._refresh_betterflix()
            except (PomfyError, BetterFlixError) as exc:
                failures += 1
                logger.warning(
                    "refresh_provider_availability falhou para %s: %s",
                    provider,
                    type(exc).__name__,
                )
                self.stderr.write(f"{provider}: falha {type(exc).__name__}")

        if failures and updated == 0:
            raise CommandError("Nenhum provider foi atualizado.")

        self.stdout.write(
            self.style.SUCCESS(
                "refresh_provider_availability concluido: "
                f"caches={updated} falhas={failures}"
            )
        )

    def _refresh_pomfy(self) -> int:
        if not settings.POMFY_ENABLED:
            self.stdout.write("Pomfy desabilitado; pulando.")
            return 0

        client = PomfyClient()
        expires_at = timezone.now() + timedelta(
            minutes=settings.POMFY_CATALOG_CACHE_MINUTES
        )
        movies = sorted(client.list_movie_ids())
        series = sorted(client.list_series_ids())
        self._save("pomfy:filmes", movies, expires_at)
        self._save("pomfy:series", series, expires_at)
        self.stdout.write(
            f"pomfy: filmes={len(movies)} series={len(series)} atualizados."
        )
        return 2

    def _refresh_betterflix(self) -> int:
        if not settings.BETTERFLIX_ENABLED:
            self.stdout.write("BetterFlix desabilitado; pulando.")
            return 0

        client = BetterFlixClient()
        expires_at = timezone.now() + timedelta(
            minutes=settings.BETTERFLIX_RECENTS_CACHE_MINUTES
        )
        movies = sorted(client.list_recent_ids("movies", page=1, limit=100))
        series = sorted(client.list_recent_ids("series", page=1, limit=100))
        self._save("betterflix:recents:movies:page:1:limit:100", movies, expires_at)
        self._save("betterflix:recents:series:page:1:limit:100", series, expires_at)
        self.stdout.write(
            f"betterflix: movies={len(movies)} series={len(series)} atualizados."
        )
        return 2

    @staticmethod
    def _save(cache_key: str, payload: list[str], expires_at):
        CacheCatalogo.objects.update_or_create(
            cache_key=cache_key,
            defaults={"payload_json": payload, "expiracao": expires_at},
        )
