"""Remove expired local cache rows."""

from django.core.management.base import BaseCommand
from django.utils import timezone

from catalogo.models import CacheCatalogo, CacheMetadata, CachePesquisa, CacheTemporada


class Command(BaseCommand):
    help = "Remove caches expirados sem tocar em preferencias, historico ou progresso."

    def add_arguments(self, parser):
        parser.add_argument(
            "--include-catalog",
            action="store_true",
            help="Tambem remove CacheCatalogo expirado.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        metadata_deleted = CacheMetadata.objects.filter(expiracao__lte=now).delete()[0]
        search_deleted = CachePesquisa.objects.filter(expiracao__lte=now).delete()[0]
        season_deleted = CacheTemporada.objects.filter(expiracao__lte=now).delete()[0]
        catalog_deleted = 0
        if options["include_catalog"]:
            catalog_deleted = CacheCatalogo.objects.filter(expiracao__lte=now).delete()[
                0
            ]

        self.stdout.write(
            self.style.SUCCESS(
                "clear_expired_cache concluido: "
                f"metadata={metadata_deleted} pesquisa={search_deleted} "
                f"temporadas={season_deleted} catalogo={catalog_deleted}"
            )
        )
