"""Cached SuperFlix catalog access."""

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from catalogo.models import CacheCatalogo
from integracoes.dto import SuperFlixMediaItem
from integracoes.exceptions import SuperFlixResponseError
from integracoes.services.superflix_client import SuperFlixClient

logger = logging.getLogger(__name__)


class SuperFlixCatalogService:
    def __init__(self, client: SuperFlixClient | None = None):
        self.client = client or SuperFlixClient()

    def list_catalog(
        self,
        category: str,
        *,
        force_refresh: bool = False,
    ) -> tuple[list[SuperFlixMediaItem], bool]:
        cache_key = f"superflix:catalog:{category}"
        if not force_refresh:
            cached = self._get_valid_cache(cache_key)
            if cached is not None:
                return self._items_from_payload(cached.payload_json), True
            stale_items = self.get_stale_catalog(category)
            if stale_items:
                return stale_items, True

        items = self.client.list_catalog(category)
        self._save_cache(cache_key, items)
        return items, False

    def _list_with_client_method(
        self,
        category: str,
        method_name: str,
        force_refresh: bool,
    ):
        cache_key = f"superflix:catalog:{category}"
        if not force_refresh:
            cached = self._get_valid_cache(cache_key)
            if cached is not None:
                return self._items_from_payload(cached.payload_json), True
            stale_items = self.get_stale_catalog(category)
            if stale_items:
                return stale_items, True
        items = getattr(self.client, method_name)()
        self._save_cache(cache_key, items)
        return items, False

    def search(self, query: str) -> list[SuperFlixMediaItem]:
        return self.client.search(query)

    def list_movies(self, *, force_refresh: bool = False):
        return self._list_with_client_method("filme", "list_movies", force_refresh)

    def list_series(self, *, force_refresh: bool = False):
        return self._list_with_client_method("serie", "list_series", force_refresh)

    def list_animes(self, *, force_refresh: bool = False):
        return self._list_with_client_method("anime", "list_animes", force_refresh)

    def list_doramas(self, *, force_refresh: bool = False):
        return self._list_with_client_method("dorama", "list_doramas", force_refresh)

    def get_stale_catalog(self, category: str) -> list[SuperFlixMediaItem]:
        cache = (
            CacheCatalogo.objects.filter(cache_key=f"superflix:catalog:{category}")
            .order_by("-atualizado_em")
            .first()
        )
        if cache is None:
            return []
        try:
            return self._items_from_payload(cache.payload_json)
        except SuperFlixResponseError:
            logger.warning(
                "Cache de catalogo invalido ignorado.",
                extra={"category": category},
            )
            return []

    def _get_valid_cache(self, cache_key: str) -> CacheCatalogo | None:
        return CacheCatalogo.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()

    def _save_cache(self, cache_key: str, items: list[SuperFlixMediaItem]) -> None:
        CacheCatalogo.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                "payload_json": [self._item_to_payload(item) for item in items],
                "expiracao": timezone.now()
                + timedelta(minutes=settings.SUPERFLIX_CATALOG_CACHE_MINUTES),
            },
        )

    @staticmethod
    def _item_to_payload(item: SuperFlixMediaItem) -> dict[str, object]:
        return {
            "external_id": item.external_id,
            "media_type": item.media_type,
            "title": item.title,
            "poster_url": item.poster_url,
            "year": item.year,
            "raw": item.raw,
        }

    @staticmethod
    def _items_from_payload(payload) -> list[SuperFlixMediaItem]:
        if not isinstance(payload, list):
            raise SuperFlixResponseError("Cache de catalogo invalido.")
        items = []
        for row in payload:
            if not isinstance(row, dict) or not row.get("external_id"):
                raise SuperFlixResponseError("Item em cache sem identificador.")
            items.append(
                SuperFlixMediaItem(
                    external_id=str(row.get("external_id")),
                    media_type=str(row.get("media_type") or ""),
                    title=str(row.get("title") or ""),
                    poster_url=str(row.get("poster_url") or ""),
                    year=row.get("year"),
                    raw=dict(row.get("raw") or {}),
                )
            )
        return items
