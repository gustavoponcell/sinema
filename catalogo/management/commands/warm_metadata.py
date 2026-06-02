"""Warm TMDB metadata for visible catalog pages."""

import logging
from itertools import islice

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    Midia,
    ProviderCatalogo,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from integracoes.exceptions import TmdbError
from integracoes.services.tmdb_client import TmdbClient

logger = logging.getLogger("catalogo")

CATEGORIES = (TipoMidia.FILME, TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA)


class Command(BaseCommand):
    help = "Aquece metadados TMDB para IDs ja existentes no CacheCatalogo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--category",
            choices=[*CATEGORIES, "all"],
            default="all",
            help="Categoria a aquecer. Padrao: all.",
        )
        parser.add_argument(
            "--pages",
            type=int,
            default=None,
            help="Quantidade de paginas locais a processar por categoria.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Limite total de itens por categoria.",
        )
        parser.add_argument(
            "--missing-only",
            action="store_true",
            help="Pula itens com CacheMetadata TMDB valido.",
        )

    def handle(self, *args, **options):
        client = TmdbClient(timeout=settings.TMDB_TIMEOUT)
        if not client.is_available:
            self.stdout.write(
                self.style.WARNING(
                    "TMDB_API_TOKEN nao configurado; warm_metadata nao executou."
                )
            )
            return

        explicit_limit = options["limit"]
        if explicit_limit:
            limit = max(1, int(explicit_limit))
            pages = max(
                1,
                (limit + settings.SEARCH_PAGE_SIZE - 1) // settings.SEARCH_PAGE_SIZE,
            )
        else:
            pages = max(1, int(options["pages"] or 1))
            limit = pages * settings.SEARCH_PAGE_SIZE
        categories = (
            CATEGORIES if options["category"] == "all" else (options["category"],)
        )
        total_processed = 0
        total_updated = 0
        total_skipped = 0
        total_failed = 0

        for category in categories:
            ids = list(islice(self._catalog_ids(category), limit))
            self.stdout.write(
                f"Aquecendo {category}: {len(ids)} itens "
                f"(pages={pages}, limit={limit})."
            )
            for external_id in ids:
                total_processed += 1
                midia, _created = Midia.objects.get_or_create(
                    provider=ProviderCatalogo.SUPERFLIX,
                    id_type=TipoIdentificador.TMDB,
                    tipo=category,
                    external_id=external_id,
                )
                if options["missing_only"] and self._has_valid_metadata(midia):
                    total_skipped += 1
                    continue
                try:
                    result = client.enrich_midia(midia)
                except TmdbError as exc:
                    total_failed += 1
                    logger.warning(
                        "warm_metadata falhou para %s %s: %s",
                        category,
                        external_id,
                        type(exc).__name__,
                    )
                    continue
                if result.metadata:
                    total_updated += 1
                else:
                    total_skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                "warm_metadata concluido: "
                f"processados={total_processed} atualizados={total_updated} "
                f"pulados={total_skipped} falhas={total_failed}"
            )
        )

    def _catalog_ids(self, category: str):
        cache = CacheCatalogo.objects.filter(
            cache_key=f"superflix:catalog:{category}"
        ).first()
        if cache is None or not isinstance(cache.payload_json, list):
            return
        for row in cache.payload_json:
            external_id = self._external_id(row)
            if external_id:
                yield external_id

    @staticmethod
    def _external_id(row) -> str:
        if isinstance(row, str | int):
            return str(row).strip()
        if isinstance(row, dict):
            return str(row.get("external_id") or row.get("id") or "").strip()
        return ""

    @staticmethod
    def _has_valid_metadata(midia: Midia) -> bool:
        return CacheMetadata.objects.filter(
            midia=midia,
            provider_metadata=ProviderMetadata.TMDB,
            expiracao__gt=timezone.now(),
        ).exists()
