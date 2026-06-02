"""Resilient search for catalog items available through SuperFlix."""

import hashlib
import logging
import time
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import OperationalError
from django.utils import timezone

from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    CachePesquisa,
    Midia,
    ProviderCatalogo,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from catalogo.services.search_index import (
    SearchIndexService,
    extract_year,
    normalize_query_text,
    normalize_search_text,
)
from core.constants import ORDERED_MEDIA_TYPES
from integracoes.dto import SuperFlixMediaItem, TmdbMetadata
from integracoes.exceptions import SuperFlixError, TmdbError
from integracoes.services.superflix_client import SuperFlixClient
from integracoes.services.tmdb_client import TmdbClient

logger = logging.getLogger(__name__)

TYPE_PRIORITY = ORDERED_MEDIA_TYPES


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    items: list[SuperFlixMediaItem]
    source: str
    tmdb_available: bool
    warning: str = ""
    error: str = ""


class CatalogSearchService:
    """Search with local/cache fallback and optional TMDB catalog intersection."""

    def __init__(
        self,
        *,
        superflix_client: SuperFlixClient | None = None,
        tmdb_client: TmdbClient | None = None,
        limit: int | None = None,
    ):
        self._superflix_client = superflix_client
        self._tmdb_client = tmdb_client
        self.limit = limit or settings.SEARCH_RESULT_LIMIT

    @property
    def superflix_client(self) -> SuperFlixClient:
        if self._superflix_client is None:
            self._superflix_client = SuperFlixClient(
                timeout=settings.SUPERFLIX_SEARCH_TIMEOUT_SECONDS
            )
        return self._superflix_client

    @property
    def tmdb_client(self) -> TmdbClient:
        if self._tmdb_client is None:
            self._tmdb_client = TmdbClient(
                timeout=settings.TMDB_SEARCH_TIMEOUT_SECONDS
            )
        return self._tmdb_client

    @property
    def tmdb_available(self) -> bool:
        if self._tmdb_client is None:
            return bool(settings.TMDB_API_TOKEN)
        return self._tmdb_client.is_available

    def search(self, query: str, *, force_refresh: bool = False) -> SearchOutcome:
        started = time.perf_counter()
        normalized_query = self._normalize_query(query)
        normalized_cache_query = normalize_search_text(query)
        query_year = extract_year(query)
        if len(normalized_query) < settings.SEARCH_MIN_QUERY_LENGTH:
            return SearchOutcome(
                items=[],
                source="empty",
                tmdb_available=self.tmdb_available,
            )

        local_items = self._local_search(query)
        cache_key = self._cache_key(normalized_cache_query)
        if not force_refresh:
            valid_cache = self._get_valid_cache(cache_key)
            if valid_cache is not None:
                items = self._items_from_payload(valid_cache.payload_json)
                self._log_search(
                    normalized_query,
                    source="search_cache",
                    started=started,
                    results=len(items),
                    tmdb_calls=0,
                )
                return SearchOutcome(
                    items=items[: self.limit],
                    source="search_cache",
                    tmdb_available=self.tmdb_available,
                )

        catalog_index = self._catalog_index()
        tmdb_items, tmdb_calls = self._tmdb_intersection(
            normalized_query,
            catalog_index,
        )
        combined = self._rank_items(
            normalized_query,
            query_year,
            self._dedupe([*local_items, *tmdb_items]),
        )
        if combined:
            items = combined[: self.limit]
            source = "tmdb_intersection" if tmdb_items else "local_cache"
            self._save_search_cache(
                cache_key,
                normalized_cache_query,
                items,
                source,
            )
            self._persist_tmdb_items(items)
            self._log_search(
                normalized_query,
                source=source,
                started=started,
                results=len(items),
                tmdb_calls=tmdb_calls,
            )
            return SearchOutcome(
                items=items,
                source=source,
                tmdb_available=self.tmdb_available,
            )

        superflix_started = time.perf_counter()
        try:
            remote_items = self._superflix_limited_search(
                normalized_query,
                catalog_index,
            )
        except SuperFlixError:
            stale = self._get_stale_cache(cache_key)
            if stale is not None:
                items = self._items_from_payload(stale.payload_json)[: self.limit]
                self._log_search(
                    normalized_query,
                    source="stale_fallback",
                    started=started,
                    superflix_started=superflix_started,
                    results=len(items),
                    tmdb_calls=tmdb_calls,
                    superflix_timeout=True,
                )
                return SearchOutcome(
                    items=items,
                    source="stale_fallback",
                    tmdb_available=self.tmdb_available,
                    warning=(
                        "A busca online demorou mais que o esperado. "
                        "Exibindo resultados ja conhecidos."
                    ),
                )
            self._log_search(
                normalized_query,
                source="local_fallback",
                started=started,
                superflix_started=superflix_started,
                results=len(local_items),
                tmdb_calls=tmdb_calls,
                superflix_timeout=True,
            )
            return SearchOutcome(
                items=local_items[: self.limit],
                source="local_fallback",
                tmdb_available=self.tmdb_available,
                warning=(
                    "A busca online demorou mais que o esperado. "
                    "Exibindo resultados ja conhecidos."
                    if local_items
                    else ""
                ),
                error=(
                    "Nao foi possivel consultar novos titulos agora. Tente novamente."
                    if not local_items
                    else ""
                ),
            )

        items = self._rank_items(
            normalized_query,
            query_year,
            self._dedupe([*local_items, *remote_items]),
        )[: self.limit]
        if items:
            self._save_search_cache(
                cache_key,
                normalized_cache_query,
                items,
                "remote_superflix",
            )
        self._log_search(
            normalized_query,
            source="remote_superflix",
            started=started,
            superflix_started=superflix_started,
            results=len(items),
            tmdb_calls=tmdb_calls,
        )
        return SearchOutcome(
            items=items,
            source="remote_superflix",
            tmdb_available=self.tmdb_available,
        )

    def _local_search(self, normalized_query: str) -> list[SuperFlixMediaItem]:
        return SearchIndexService(limit=self.limit).search(normalized_query)

    def _tmdb_intersection(
        self,
        normalized_query: str,
        catalog_index: dict[str, set[str]],
    ) -> tuple[list[SuperFlixMediaItem], int]:
        if not self.tmdb_available or not catalog_index:
            return [], 0

        tmdb_calls = 0
        metadata: list[TmdbMetadata] = []
        try:
            metadata.extend(
                self.tmdb_client.search_movies(normalized_query, limit=self.limit)
            )
            tmdb_calls += 1
            metadata.extend(
                self.tmdb_client.search_tv(normalized_query, limit=self.limit)
            )
            tmdb_calls += 1
        except TmdbError:
            logger.warning(
                "Falha na busca TMDB; pesquisa seguira com fallback local/SuperFlix.",
                extra={"query": normalized_query},
            )
            return [], tmdb_calls

        items = []
        for item in metadata:
            media_type = self._available_type_for_metadata(item, catalog_index)
            if not media_type:
                continue
            items.append(
                SuperFlixMediaItem(
                    external_id=item.external_id,
                    media_type=media_type,
                    title=item.title,
                    poster_url=item.poster_url,
                    year=item.year,
                    raw={
                        "source": "tmdb_search",
                        "backdrop_url": item.backdrop_url,
                        "sinopse": item.sinopse,
                        "genres": list(item.genres),
                    },
                )
            )
            if len(items) >= self.limit:
                break
        return items, tmdb_calls

    def _superflix_limited_search(
        self,
        normalized_query: str,
        catalog_index: dict[str, set[str]],
    ) -> list[SuperFlixMediaItem]:
        search_limited = getattr(self.superflix_client, "search_limited", None)
        if search_limited is not None:
            rows = search_limited(normalized_query, limit=self.limit)
        else:
            rows = self.superflix_client.search(normalized_query)
        return [
            typed
            for item in rows[: self.limit]
            if (typed := self._with_catalog_type(item, catalog_index)) is not None
        ]

    def _catalog_index(self) -> dict[str, set[str]]:
        index: dict[str, set[str]] = {media_type: set() for media_type in TYPE_PRIORITY}
        caches = CacheCatalogo.objects.filter(
            cache_key__in=[
                f"superflix:catalog:{media_type}" for media_type in TYPE_PRIORITY
            ]
        )
        for cache in caches:
            media_type = cache.cache_key.rsplit(":", 1)[-1]
            if media_type not in index or not isinstance(cache.payload_json, list):
                continue
            for row in cache.payload_json:
                external_id = self._external_id_from_payload(row)
                if external_id:
                    index[media_type].add(external_id)
        return {media_type: ids for media_type, ids in index.items() if ids}

    def _available_type_for_metadata(
        self,
        metadata: TmdbMetadata,
        catalog_index: dict[str, set[str]],
    ) -> str:
        if metadata.media_type == TipoMidia.FILME:
            return (
                TipoMidia.FILME
                if metadata.external_id in catalog_index.get(TipoMidia.FILME, set())
                else ""
            )
        for media_type in (TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA):
            if metadata.external_id in catalog_index.get(media_type, set()):
                return media_type
        return ""

    def _with_catalog_type(
        self,
        item: SuperFlixMediaItem,
        catalog_index: dict[str, set[str]],
    ) -> SuperFlixMediaItem | None:
        if item.media_type in TipoMidia.values:
            return item
        for media_type in TYPE_PRIORITY:
            if item.external_id in catalog_index.get(media_type, set()):
                return SuperFlixMediaItem(
                    external_id=item.external_id,
                    media_type=media_type,
                    title=item.title,
                    poster_url=item.poster_url,
                    year=item.year,
                    raw=item.raw,
                )
        return None

    def _persist_tmdb_items(self, items: list[SuperFlixMediaItem]) -> None:
        references = {
            (item.media_type, item.external_id)
            for item in items
            if item.raw.get("source") == "tmdb_search"
        }
        if not references:
            return
        existing = Midia.objects.filter(
            provider=ProviderCatalogo.SUPERFLIX,
            id_type=TipoIdentificador.TMDB,
            tipo__in={tipo for tipo, _external_id in references},
            external_id__in={external_id for _tipo, external_id in references},
        )
        existing_by_key = {(midia.tipo, midia.external_id): midia for midia in existing}
        missing = [
            Midia(
                provider=ProviderCatalogo.SUPERFLIX,
                id_type=TipoIdentificador.TMDB,
                tipo=tipo,
                external_id=external_id,
            )
            for tipo, external_id in references
            if (tipo, external_id) not in existing_by_key
        ]
        try:
            if missing:
                Midia.objects.bulk_create(missing, ignore_conflicts=True)
                existing = Midia.objects.filter(
                    provider=ProviderCatalogo.SUPERFLIX,
                    id_type=TipoIdentificador.TMDB,
                    tipo__in={tipo for tipo, _external_id in references},
                    external_id__in={external_id for _tipo, external_id in references},
                )
                existing_by_key = {
                    (midia.tipo, midia.external_id): midia for midia in existing
                }
            self._update_midias_from_items(existing_by_key, items)
        except OperationalError as exc:
            if "database is locked" not in str(exc).lower():
                raise
            logger.warning("SQLite ocupado ao gravar cache de resultados de busca.")

    def _update_midias_from_items(
        self,
        midias: dict[tuple[str, str], Midia],
        items: list[SuperFlixMediaItem],
    ) -> None:
        for item in items:
            midia = midias.get((item.media_type, item.external_id))
            if midia is None:
                continue
            changed_fields = []
            fields = {
                "titulo": item.title,
                "poster_url": item.poster_url,
                "backdrop_url": str(item.raw.get("backdrop_url") or ""),
                "sinopse": str(item.raw.get("sinopse") or ""),
                "ano": item.year,
            }
            for field_name, value in fields.items():
                if value and getattr(midia, field_name) != value:
                    setattr(midia, field_name, value)
                    changed_fields.append(field_name)
            if changed_fields:
                midia.metadata_atualizada_em = timezone.now()
                changed_fields.extend(["metadata_atualizada_em", "atualizado_em"])
                midia.save(update_fields=changed_fields)

            payload = {
                "tmdb_id": item.external_id,
                "media_type": item.media_type,
                "title": item.title,
                "poster_url": item.poster_url,
                "backdrop_url": str(item.raw.get("backdrop_url") or ""),
                "sinopse": str(item.raw.get("sinopse") or ""),
                "year": item.year,
                "genres": list(item.raw.get("genres") or []),
                "raw": {"source": "tmdb_search"},
            }
            CacheMetadata.objects.update_or_create(
                midia=midia,
                provider_metadata=ProviderMetadata.TMDB,
                defaults={
                    "payload_json": payload,
                    "expiracao": timezone.now()
                    + timedelta(hours=settings.TMDB_CACHE_TTL_HOURS),
                },
            )

    def _get_valid_cache(self, cache_key: str) -> CachePesquisa | None:
        return CachePesquisa.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()

    def _get_stale_cache(self, cache_key: str) -> CachePesquisa | None:
        return CachePesquisa.objects.filter(cache_key=cache_key).first()

    def _save_search_cache(
        self,
        cache_key: str,
        query: str,
        items: list[SuperFlixMediaItem],
        strategy: str,
    ) -> None:
        try:
            CachePesquisa.objects.update_or_create(
                cache_key=cache_key,
                defaults={
                    "termo": query,
                    "estrategia": strategy,
                    "payload_json": [self._item_to_payload(item) for item in items],
                    "expiracao": timezone.now()
                    + timedelta(minutes=settings.SEARCH_CACHE_MINUTES),
                },
            )
        except OperationalError as exc:
            if "database is locked" not in str(exc).lower():
                raise
            logger.warning("SQLite ocupado ao salvar cache de pesquisa.")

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
            return []
        items = []
        for row in payload:
            if not isinstance(row, dict) or not row.get("external_id"):
                continue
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

    @staticmethod
    def _external_id_from_payload(row) -> str:
        if isinstance(row, str | int):
            return str(row).strip()
        if isinstance(row, dict):
            return str(row.get("external_id") or row.get("id") or "").strip()
        return ""

    @staticmethod
    def _dedupe(items: list[SuperFlixMediaItem]) -> list[SuperFlixMediaItem]:
        seen = set()
        deduped = []
        for item in items:
            key = (item.media_type, item.external_id)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        return deduped

    def _rank_items(
        self,
        normalized_query: str,
        query_year: int | None,
        items: list[SuperFlixMediaItem],
    ) -> list[SuperFlixMediaItem]:
        return sorted(
            items,
            key=lambda item: self._item_score(normalized_query, query_year, item),
        )

    @staticmethod
    def _item_score(
        normalized_query: str,
        query_year: int | None,
        item: SuperFlixMediaItem,
    ) -> tuple[int, int, int, int, int, str]:
        title = normalize_search_text(item.title)
        aliases = " ".join(str(value) for value in item.raw.get("aliases", []))
        alias_text = normalize_search_text(
            f"{item.raw.get('original_title', '')} {aliases}"
        )
        if title == normalized_query:
            rank = 0
        elif title.startswith(normalized_query):
            rank = 1
        elif normalized_query in title:
            rank = 2
        elif normalized_query in alias_text:
            rank = 3
        elif item.external_id == normalized_query:
            rank = 4
        else:
            rank = 5
        year_rank = 0
        if query_year is not None:
            year_rank = 0 if item.year == query_year else 1
        provider_count = int(item.raw.get("provider_count") or 1)
        return (
            rank,
            0 if item.poster_url else 1,
            -provider_count,
            year_rank,
            len(title),
            title,
        )

    def _cache_key(self, normalized_query: str) -> str:
        digest = hashlib.sha256(normalized_query.encode("utf-8")).hexdigest()[:24]
        return f"search:{self.limit}:{digest}"

    @staticmethod
    def _normalize_query(query: str) -> str:
        return normalize_query_text(query)

    def _log_search(
        self,
        query: str,
        *,
        source: str,
        started: float,
        results: int,
        tmdb_calls: int,
        superflix_started: float | None = None,
        superflix_timeout: bool = False,
    ) -> None:
        total_ms = int((time.perf_counter() - started) * 1000)
        superflix_ms = (
            int((time.perf_counter() - superflix_started) * 1000)
            if superflix_started is not None
            else 0
        )
        logger.info(
            (
                'catalogo.search query="%s" source=%s superflix_ms=%s '
                "tmdb_calls=%s total_ms=%s results=%s superflix_timeout=%s"
            ),
            query,
            source,
            superflix_ms,
            tmdb_calls,
            total_ms,
            results,
            str(superflix_timeout).lower(),
        )
