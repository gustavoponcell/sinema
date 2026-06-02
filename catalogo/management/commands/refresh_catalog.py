"""Refresh SuperFlix catalog caches manually."""

import logging

from django.core.management.base import BaseCommand, CommandError

from catalogo.models import TipoMidia
from integracoes.exceptions import SuperFlixError
from integracoes.services.superflix_catalog_service import SuperFlixCatalogService
from integracoes.services.superflix_client import SuperFlixClient

logger = logging.getLogger("catalogo")

CATEGORY_METHODS = {
    TipoMidia.FILME: "list_movies",
    TipoMidia.SERIE: "list_series",
    TipoMidia.ANIME: "list_animes",
    TipoMidia.DORAMA: "list_doramas",
}


class Command(BaseCommand):
    help = "Atualiza CacheCatalogo da SuperFlix sem tocar em dados pessoais."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument(
            "--category",
            choices=list(CATEGORY_METHODS),
            help="Categoria SuperFlix a atualizar.",
        )
        group.add_argument("--all", action="store_true", help="Atualiza todas.")

    def handle(self, *args, **options):
        categories = CATEGORY_METHODS if options["all"] else (options["category"],)
        service = SuperFlixCatalogService(client=SuperFlixClient())
        total = 0
        failures = 0

        for category in categories:
            method_name = CATEGORY_METHODS[category]
            try:
                items, _cached = getattr(service, method_name)(force_refresh=True)
            except SuperFlixError as exc:
                failures += 1
                logger.warning(
                    "refresh_catalog falhou para %s: %s",
                    category,
                    type(exc).__name__,
                )
                self.stderr.write(f"{category}: falha {type(exc).__name__}")
                continue
            total += len(items)
            self.stdout.write(f"{category}: {len(items)} itens atualizados.")

        if failures and total == 0:
            raise CommandError("Nenhuma categoria foi atualizada.")

        self.stdout.write(
            self.style.SUCCESS(
                f"refresh_catalog concluido: itens={total} falhas={failures}"
            )
        )
