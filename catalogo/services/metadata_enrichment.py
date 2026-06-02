"""Controlled metadata enrichment for visible catalog cards."""

import logging
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import OperationalError
from django.utils import timezone

from catalogo.models import (
    CacheMetadata,
    Midia,
    ProviderCatalogo,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from integracoes.dto import SuperFlixMediaItem, TmdbMetadata
from integracoes.exceptions import TmdbError
from integracoes.services.tmdb_client import TmdbClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EnrichmentResult:
    items: list[SuperFlixMediaItem]
    tmdb_available: bool


class VisibleMetadataEnricher:
    """Enrich only the catalog items that will be rendered."""

    def __init__(
        self,
        tmdb_client: TmdbClient | None = None,
        *,
        remote_lookup_limit: int | None = None,
    ):
        self.tmdb_client = tmdb_client or TmdbClient()
        self.remote_lookup_limit = (
            settings.CARD_METADATA_REMOTE_LIMIT
            if remote_lookup_limit is None
            else remote_lookup_limit
        )
        self._remote_lookups_used = 0

    def enrich(
        self,
        items: list[SuperFlixMediaItem],
        *,
        fallback_type: str = "",
    ) -> EnrichmentResult:
        if not items:
            return EnrichmentResult(
                items=[],
                tmdb_available=self.tmdb_client.is_available,
            )

        visible_items = [
            self._with_fallback_type(item, fallback_type) for item in items
        ]
        reference_items = [
            item for item in visible_items if self._can_reference_midia(item)
        ]
        if not reference_items:
            return EnrichmentResult(
                items=visible_items,
                tmdb_available=self.tmdb_client.is_available,
            )

        midias = self._midias_for_items(reference_items)
        cached_metadata = self._valid_metadata_cache(midias.values())
        enriched_by_key: dict[tuple[str, str], SuperFlixMediaItem] = {}
        cached_count = 0
        remote_requested = 0
        remote_success = 0
        remote_failed = 0
        limit_hit = False
        for item in visible_items:
            key = (item.media_type, item.external_id)
            midia = midias.get(key)
            if midia is None:
                continue

            metadata = cached_metadata.get(midia.id)
            if metadata is not None:
                cached_count += 1
                self._update_midia(midia, metadata)
                enriched_by_key[key] = self._item_from_metadata(item, metadata)
                continue

            if not self.tmdb_client.is_available or not self._needs_metadata(midia):
                enriched_by_key[key] = self._item_from_midia(item, midia)
                continue

            if self._remote_lookups_used >= self.remote_lookup_limit:
                limit_hit = True
                enriched_by_key[key] = self._item_from_midia(item, midia)
                continue

            try:
                self._remote_lookups_used += 1
                remote_requested += 1
                result = self.tmdb_client.enrich_midia(midia)
            except (OperationalError, TmdbError):
                remote_failed += 1
                logger.warning(
                    "Falha ao enriquecer card com TMDB.",
                    extra={"tipo": item.media_type, "external_id": item.external_id},
                )
                enriched_by_key[key] = self._item_from_midia(item, midia)
                continue

            if result.metadata is not None:
                remote_success += 1
                midia.refresh_from_db()
                enriched_by_key[key] = self._item_from_metadata(item, result.metadata)
            else:
                enriched_by_key[key] = self._item_from_midia(item, midia)

        logger.info(
            "metadata.cards visible_items=%s cached_metadata=%s "
            "remote_metadata_requested=%s remote_metadata_success=%s "
            "remote_metadata_failed=%s limit_hit=%s",
            len(visible_items),
            cached_count,
            remote_requested,
            remote_success,
            remote_failed,
            str(limit_hit).lower(),
        )
        return EnrichmentResult(
            items=[
                enriched_by_key.get(
                    (item.media_type or fallback_type, item.external_id),
                    item,
                )
                for item in visible_items
            ],
            tmdb_available=self.tmdb_client.is_available,
        )

    def _midias_for_items(
        self,
        items: list[SuperFlixMediaItem],
    ) -> dict[tuple[str, str], Midia]:
        references = {(item.media_type, item.external_id) for item in items}
        midias = Midia.objects.filter(
            provider=ProviderCatalogo.SUPERFLIX,
            id_type=TipoIdentificador.TMDB,
            tipo__in={tipo for tipo, _external_id in references},
            external_id__in={external_id for _tipo, external_id in references},
        )
        midia_by_key = {(midia.tipo, midia.external_id): midia for midia in midias}

        missing = [
            Midia(
                provider=ProviderCatalogo.SUPERFLIX,
                id_type=TipoIdentificador.TMDB,
                tipo=tipo,
                external_id=external_id,
            )
            for tipo, external_id in references
            if (tipo, external_id) not in midia_by_key
        ]
        if missing:
            try:
                Midia.objects.bulk_create(missing, ignore_conflicts=True)
            except OperationalError as exc:
                if "database is locked" not in str(exc).lower():
                    raise
                logger.warning(
                    "SQLite ocupado ao criar referencias de midia; "
                    "catalogo seguira com placeholders."
                )
                return midia_by_key
            midias = Midia.objects.filter(
                provider=ProviderCatalogo.SUPERFLIX,
                id_type=TipoIdentificador.TMDB,
                tipo__in={tipo for tipo, _external_id in references},
                external_id__in={external_id for _tipo, external_id in references},
            )
            midia_by_key = {(midia.tipo, midia.external_id): midia for midia in midias}

        return midia_by_key

    def _valid_metadata_cache(
        self,
        midias,
    ) -> dict[int, TmdbMetadata]:
        midia_ids = [midia.id for midia in midias if midia.id]
        if not midia_ids:
            return {}

        caches = CacheMetadata.objects.filter(
            midia_id__in=midia_ids,
            provider_metadata=ProviderMetadata.TMDB,
            expiracao__gt=timezone.now(),
        ).select_related("midia")

        metadata_by_midia_id = {}
        for cache in caches:
            metadata_by_midia_id[cache.midia_id] = self.tmdb_client.metadata_from_cache(
                cache.payload_json
            )
        return metadata_by_midia_id

    def _update_midia(self, midia: Midia, metadata: TmdbMetadata) -> None:
        changed_fields = []
        field_map = {
            "titulo": metadata.title,
            "poster_url": metadata.poster_url,
            "backdrop_url": metadata.backdrop_url,
            "sinopse": metadata.sinopse,
            "ano": metadata.year,
        }
        for field_name, value in field_map.items():
            if value and getattr(midia, field_name) != value:
                setattr(midia, field_name, value)
                changed_fields.append(field_name)

        if changed_fields:
            midia.metadata_atualizada_em = timezone.now()
            changed_fields.extend(["metadata_atualizada_em", "atualizado_em"])
            try:
                midia.save(update_fields=changed_fields)
            except OperationalError as exc:
                if "database is locked" not in str(exc).lower():
                    raise
                logger.warning(
                    "SQLite ocupado ao atualizar metadados locais; "
                    "catalogo seguira com dados em memoria."
                )

    @staticmethod
    def _item_from_metadata(
        item: SuperFlixMediaItem,
        metadata: TmdbMetadata,
    ) -> SuperFlixMediaItem:
        return SuperFlixMediaItem(
            external_id=item.external_id,
            media_type=item.media_type,
            title=metadata.title or item.title,
            poster_url=metadata.poster_url or item.poster_url,
            year=metadata.year or item.year,
            raw={**item.raw, "metadata_provider": ProviderMetadata.TMDB},
        )

    @staticmethod
    def _item_from_midia(
        item: SuperFlixMediaItem,
        midia: Midia,
    ) -> SuperFlixMediaItem:
        return SuperFlixMediaItem(
            external_id=item.external_id,
            media_type=item.media_type,
            title=midia.titulo or item.title,
            poster_url=midia.poster_url or item.poster_url,
            year=midia.ano or item.year,
            raw=item.raw,
        )

    @staticmethod
    def _with_fallback_type(
        item: SuperFlixMediaItem,
        fallback_type: str,
    ) -> SuperFlixMediaItem:
        if item.media_type:
            return item
        return SuperFlixMediaItem(
            external_id=item.external_id,
            media_type=fallback_type,
            title=item.title,
            poster_url=item.poster_url,
            year=item.year,
            raw=item.raw,
        )

    @staticmethod
    def _needs_metadata(midia: Midia) -> bool:
        if not (midia.titulo and midia.poster_url):
            return True
        if midia.metadata_atualizada_em is None:
            return True
        metadata_age_limit = timezone.now() - timedelta(
            hours=settings.TMDB_CACHE_TTL_HOURS
        )
        return midia.metadata_atualizada_em < metadata_age_limit

    @staticmethod
    def _can_reference_midia(item: SuperFlixMediaItem) -> bool:
        if item.media_type not in TipoMidia.values:
            return False
        return bool(item.external_id.strip()) and item.external_id.isdigit()
