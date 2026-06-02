"""Cached access to SuperFlix channel JSON endpoints."""

import hashlib
import logging
import unicodedata
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from catalogo.models import CacheCatalogo
from catalogo.services.channel_categories import (
    CHANNEL_CATEGORY_NORMALIZER_VERSION,
    channel_matches_category,
    display_channel_category_name,
    merge_channel_categories,
    normalize_channel_category_name,
    slugify_channel_category,
)
from integracoes.dto import SuperFlixChannelCategory, SuperFlixChannelItem
from integracoes.exceptions import SuperFlixResponseError
from integracoes.services.superflix_client import SuperFlixClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ChannelsResult:
    items: list[SuperFlixChannelItem]
    from_cache: bool = False


@dataclass(frozen=True, slots=True)
class ChannelCategoriesResult:
    items: list[SuperFlixChannelCategory]
    from_cache: bool = False


class SuperFlixChannelsService:
    def __init__(self, client: SuperFlixClient | None = None):
        timeout = getattr(settings, "SUPERFLIX_CHANNELS_TIMEOUT_SECONDS", None)
        self.client = client or SuperFlixClient(timeout=timeout)

    def list_channels(
        self,
        *,
        query: str = "",
        genre: str = "",
        limit: int | None = None,
        force_refresh: bool = False,
    ) -> ChannelsResult:
        if self._is_blocked_lookup(query=query, genre=genre):
            logger.info(
                "channels.adult_filter total_channels_before=0 "
                "total_channels_after=0 adult_filter_enabled=true "
                "adult_filtered_count=0"
            )
            return ChannelsResult([], False)

        cache_key = self._channels_cache_key(query=query, genre=genre, limit=limit)
        if not force_refresh:
            cached = self._get_valid_cache(cache_key)
            if cached is not None:
                items = self._apply_local_filters(
                    self._filter_channels(
                        self._channels_from_payload(cached.payload_json)
                    ),
                    query=query,
                    genre=genre,
                )
                self._log_filter_diagnostics(
                    requested_genre=genre,
                    source_count=len(cached.payload_json)
                    if isinstance(cached.payload_json, list)
                    else 0,
                    category_count=len(items),
                    adult_count=len(items),
                    cache_hit=True,
                    refresh=force_refresh,
                )
                return ChannelsResult(items, True)

        try:
            items = self.client.list_channels(query=query, genre=genre, limit=limit)
        except Exception:
            stale_items = self.get_stale_channels(
                query=query,
                genre=genre,
                limit=limit,
            )
            if not stale_items and genre:
                stale_items = self._fallback_general_channels(
                    query=query,
                    genre=genre,
                    limit=limit,
                )
            if stale_items:
                self._log_filter_diagnostics(
                    requested_genre=genre,
                    source_count=len(stale_items),
                    category_count=len(stale_items),
                    adult_count=len(stale_items),
                    cache_hit=True,
                    refresh=force_refresh,
                )
                return ChannelsResult(stale_items, True)
            raise

        filtered_items = self._apply_local_filters(
            self._filter_channels(items),
            query=query,
            genre=genre,
        )
        if genre and not filtered_items:
            fallback_items = self._fallback_general_channels(
                query=query,
                genre=genre,
                limit=limit,
            )
            if fallback_items:
                filtered_items = fallback_items
        self._save_cache(
            cache_key,
            [self._channel_to_payload(item) for item in filtered_items],
        )
        self._log_filter_diagnostics(
            requested_genre=genre,
            source_count=len(items),
            category_count=len(filtered_items),
            adult_count=len(filtered_items),
            cache_hit=False,
            refresh=force_refresh,
        )
        return ChannelsResult(filtered_items, False)

    def search_channels(
        self,
        query: str,
        *,
        limit: int | None = None,
        force_refresh: bool = False,
    ) -> ChannelsResult:
        return self.list_channels(
            query=query,
            limit=limit,
            force_refresh=force_refresh,
        )

    def list_channel_categories(
        self,
        *,
        force_refresh: bool = False,
    ) -> ChannelCategoriesResult:
        cache_key = "superflix:channels:categories"
        if not force_refresh:
            cached = self._get_valid_category_cache(cache_key)
            if cached is not None:
                categories = self._filter_categories(
                    self._categories_from_payload(cached.payload_json)
                )
                return ChannelCategoriesResult(categories, True)

        channels_for_categories = self._channels_for_category_merge(
            force_refresh=force_refresh,
        )
        try:
            items = self.client.list_channel_categories()
        except Exception:
            stale_items = self.get_stale_channel_categories()
            if stale_items or channels_for_categories:
                merged_items = merge_channel_categories(
                    stale_items,
                    channels_for_categories,
                )
                return ChannelCategoriesResult(
                    self._filter_categories(merged_items),
                    True,
                )
            raise

        merged_items = merge_channel_categories(items, channels_for_categories)
        filtered_items = self._filter_categories(merged_items)
        self._save_cache(
            cache_key,
            [self._category_to_payload(item) for item in filtered_items],
        )
        logger.info(
            "channels.categories total_categories_from_endpoint=%s "
            "total_categories_from_channels=%s total_categories_merged=%s "
            "total_categories_after_adult_filter=%s cache_hit=false refresh=%s",
            len(items),
            len(
                {
                    normalize_channel_category_name(value)
                    for channel in channels_for_categories
                    for value in (*channel.categories, channel.genre)
                    if value
                }
            ),
            len(merged_items),
            len(filtered_items),
            force_refresh,
        )
        return ChannelCategoriesResult(filtered_items, False)

    def get_stale_channels(
        self,
        *,
        query: str = "",
        genre: str = "",
        limit: int | None = None,
    ) -> list[SuperFlixChannelItem]:
        cache = (
            CacheCatalogo.objects.filter(
                cache_key=self._channels_cache_key(
                    query=query,
                    genre=genre,
                    limit=limit,
                )
            )
            .order_by("-atualizado_em")
            .first()
        )
        if cache is None:
            return []
        try:
            return self._apply_local_filters(
                self._filter_channels(
                    self._channels_from_payload(cache.payload_json)
                ),
                query=query,
                genre=genre,
            )
        except SuperFlixResponseError:
            logger.warning("Cache de canais invalido ignorado.")
            return []

    def get_stale_channel_categories(self) -> list[SuperFlixChannelCategory]:
        cache = (
            CacheCatalogo.objects.filter(cache_key="superflix:channels:categories")
            .order_by("-atualizado_em")
            .first()
        )
        if cache is None:
            return []
        try:
            return self._filter_categories(
                self._categories_from_payload(cache.payload_json)
            )
        except SuperFlixResponseError:
            logger.warning("Cache de categorias de canais invalido ignorado.")
            return []

    def find_channel(
        self,
        identifier: str,
        *,
        force_refresh: bool = False,
    ) -> SuperFlixChannelItem | None:
        identifier = identifier.strip()
        if not identifier:
            return None

        for channel in self._iter_cached_channels():
            if self._matches_identifier(channel, identifier):
                return channel

        result = self.list_channels(
            limit=settings.CHANNELS_PAGE_SIZE * settings.CHANNELS_MAX_PROVIDER_PAGES,
            force_refresh=force_refresh,
        )
        for channel in result.items:
            if self._matches_identifier(channel, identifier):
                return channel
        return None

    def _iter_cached_channels(self):
        caches = CacheCatalogo.objects.filter(
            cache_key__startswith="superflix:channels:list:"
        ).order_by("-atualizado_em")
        seen = set()
        for cache in caches:
            try:
                items = self._channels_from_payload(cache.payload_json)
            except SuperFlixResponseError:
                continue
            for item in items:
                key = (item.external_id, item.slug)
                if key in seen:
                    continue
                seen.add(key)
                yield item

    @staticmethod
    def _matches_identifier(channel: SuperFlixChannelItem, identifier: str) -> bool:
        return identifier in {
            channel.external_id,
            channel.slug,
            SuperFlixClient._slugify(channel.title),
        }

    def _filter_channels(
        self,
        items: list[SuperFlixChannelItem],
    ) -> list[SuperFlixChannelItem]:
        if not settings.CHANNELS_BLOCK_ADULT_CONTENT:
            return items

        filtered = [item for item in items if not self._is_blocked_channel(item)]
        removed = len(items) - len(filtered)
        if removed:
            logger.info(
                "channels.adult_filter total_channels_before=%s "
                "total_channels_after=%s adult_filter_enabled=true "
                "adult_filtered_count=%s",
                len(items),
                len(filtered),
                removed,
            )
        return filtered

    def _apply_local_filters(
        self,
        items: list[SuperFlixChannelItem],
        *,
        query: str,
        genre: str,
    ) -> list[SuperFlixChannelItem]:
        filtered = items
        if genre:
            filtered = [
                item for item in filtered if channel_matches_category(item, genre)
            ]
        if query:
            normalized_query = normalize_channel_category_name(query)
            filtered = [
                item
                for item in filtered
                if normalized_query
                in normalize_channel_category_name(
                    " ".join(
                        (
                            item.title,
                            item.description,
                            item.genre,
                            item.slug,
                            " ".join(item.categories),
                        )
                    )
                )
            ]
        return filtered

    def _fallback_general_channels(
        self,
        *,
        query: str,
        genre: str,
        limit: int | None,
    ) -> list[SuperFlixChannelItem]:
        general_limit = limit or settings.CHANNELS_PAGE_SIZE * (
            settings.CHANNELS_MAX_PROVIDER_PAGES
        )
        cache = (
            CacheCatalogo.objects.filter(
                cache_key=self._channels_cache_key(
                    query="",
                    genre="",
                    limit=general_limit,
                )
            )
            .order_by("-atualizado_em")
            .first()
        )
        if cache is None:
            return []
        try:
            items = self._filter_channels(
                self._channels_from_payload(cache.payload_json)
            )
        except SuperFlixResponseError:
            logger.warning("Cache geral de canais invalido ignorado.")
            return []
        return self._apply_local_filters(items, query=query, genre=genre)

    def _filter_categories(
        self,
        items: list[SuperFlixChannelCategory],
    ) -> list[SuperFlixChannelCategory]:
        if not settings.CHANNELS_BLOCK_ADULT_CONTENT:
            return items

        filtered = [
            item
            for item in items
            if not self._contains_blocked_term(
                " ".join((item.name, item.slug)),
                settings.CHANNELS_BLOCKED_CATEGORIES,
            )
        ]
        removed = len(items) - len(filtered)
        if removed:
            logger.info(
                "channels.category_filter total_categories_before=%s "
                "total_categories_after=%s adult_filter_enabled=true "
                "adult_filtered_count=%s",
                len(items),
                len(filtered),
                removed,
            )
        return filtered

    def _is_blocked_channel(self, item: SuperFlixChannelItem) -> bool:
        text = " ".join(
            (
                item.title,
                item.description,
                item.genre,
                item.slug,
                " ".join(item.categories),
            )
        )
        if self._contains_blocked_term(text, settings.CHANNELS_BLOCKED_KEYWORDS):
            return True
        return self._contains_blocked_term(
            " ".join((*item.categories, item.genre)),
            settings.CHANNELS_BLOCKED_CATEGORIES,
        )

    def _is_blocked_lookup(self, *, query: str, genre: str) -> bool:
        if not settings.CHANNELS_BLOCK_ADULT_CONTENT:
            return False
        blocked_terms = [
            *settings.CHANNELS_BLOCKED_CATEGORIES,
            *settings.CHANNELS_BLOCKED_KEYWORDS,
        ]
        return self._contains_blocked_term(
            " ".join((query, genre)),
            blocked_terms,
        )

    @classmethod
    def _contains_blocked_term(cls, value: str, terms: list[str]) -> bool:
        normalized_value = cls._normalize_text(value)
        return any(cls._normalize_text(term) in normalized_value for term in terms)

    @staticmethod
    def _normalize_text(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", str(value).lower())
        return "".join(char for char in normalized if not unicodedata.combining(char))

    def _get_valid_cache(self, cache_key: str) -> CacheCatalogo | None:
        return CacheCatalogo.objects.filter(
            cache_key=cache_key,
            expiracao__gt=timezone.now(),
        ).first()

    def _get_valid_category_cache(self, cache_key: str) -> CacheCatalogo | None:
        cache = self._get_valid_cache(cache_key)
        if cache is None:
            return None
        if not self._category_cache_has_current_version(cache.payload_json):
            return None
        return cache

    def _save_cache(self, cache_key: str, payload: list[dict[str, object]]) -> None:
        CacheCatalogo.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                "payload_json": payload,
                "expiracao": timezone.now()
                + timedelta(minutes=settings.SUPERFLIX_CHANNELS_CACHE_MINUTES),
            },
        )

    @staticmethod
    def _channels_cache_key(*, query: str, genre: str, limit: int | None) -> str:
        raw = "|".join(
            (
                query.strip().lower(),
                slugify_channel_category(genre) if genre.strip() else "",
                str(limit or ""),
            )
        )
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]
        return f"superflix:channels:list:{digest}"

    @staticmethod
    def _channel_to_payload(item: SuperFlixChannelItem) -> dict[str, object]:
        return {
            "external_id": item.external_id,
            "slug": item.slug,
            "title": item.title,
            "logo_url": item.logo_url,
            "categories": list(item.categories),
            "genre": item.genre,
            "description": item.description,
            "watch_url": item.watch_url,
            "embed_url": item.embed_url,
            "source_url": item.source_url,
            "provider": item.provider,
            "media_type": item.media_type,
            "raw": item.raw,
        }

    @staticmethod
    def _channels_from_payload(payload) -> list[SuperFlixChannelItem]:
        if not isinstance(payload, list):
            raise SuperFlixResponseError("Cache de canais invalido.")
        items = []
        for row in payload:
            if not isinstance(row, dict) or not row.get("title"):
                raise SuperFlixResponseError("Item de canal em cache invalido.")
            items.append(
                SuperFlixChannelItem(
                    external_id=str(row.get("external_id") or ""),
                    slug=str(row.get("slug") or ""),
                    title=str(row.get("title") or ""),
                    logo_url=str(row.get("logo_url") or ""),
                    categories=tuple(row.get("categories") or ()),
                    genre=str(row.get("genre") or ""),
                    description=str(row.get("description") or ""),
                    watch_url=str(row.get("watch_url") or ""),
                    embed_url=str(row.get("embed_url") or ""),
                    source_url=str(row.get("source_url") or ""),
                    provider=str(row.get("provider") or "superflix"),
                    media_type=str(row.get("media_type") or "canal"),
                    raw=dict(row.get("raw") or {}),
                )
            )
        return items

    @staticmethod
    def _category_to_payload(item: SuperFlixChannelCategory) -> dict[str, object]:
        return {
            "name": display_channel_category_name(item.name),
            "slug": slugify_channel_category(item.slug or item.name),
            "raw": item.raw,
            "normalizer_version": CHANNEL_CATEGORY_NORMALIZER_VERSION,
        }

    @staticmethod
    def _categories_from_payload(payload) -> list[SuperFlixChannelCategory]:
        if not isinstance(payload, list):
            raise SuperFlixResponseError("Cache de categorias de canais invalido.")
        categories = []
        for row in payload:
            if not isinstance(row, dict) or not row.get("name"):
                raise SuperFlixResponseError("Categoria de canal em cache invalida.")
            categories.append(
                SuperFlixChannelCategory(
                    name=display_channel_category_name(str(row.get("name") or "")),
                    slug=slugify_channel_category(
                        str(row.get("slug") or row.get("name") or "")
                    ),
                    raw=dict(row.get("raw") or {}),
                )
            )
        return categories

    @staticmethod
    def _category_cache_has_current_version(payload) -> bool:
        if not isinstance(payload, list):
            return False
        return all(
            isinstance(row, dict)
            and row.get("normalizer_version") == CHANNEL_CATEGORY_NORMALIZER_VERSION
            for row in payload
        )

    def _channels_for_category_merge(
        self,
        *,
        force_refresh: bool,
    ) -> list[SuperFlixChannelItem]:
        limit = settings.CHANNELS_PAGE_SIZE * settings.CHANNELS_MAX_PROVIDER_PAGES
        cache_key = self._channels_cache_key(query="", genre="", limit=limit)
        if not force_refresh:
            cache = self._get_valid_cache(cache_key)
            if cache is not None:
                try:
                    return self._filter_channels(
                        self._channels_from_payload(cache.payload_json)
                    )
                except SuperFlixResponseError:
                    logger.warning("Cache geral de canais invalido ignorado.")
        try:
            items = self.client.list_channels(limit=limit)
        except Exception:
            return self._fallback_general_channels(query="", genre="", limit=limit)
        filtered = self._filter_channels(items)
        self._save_cache(
            cache_key,
            [self._channel_to_payload(item) for item in filtered],
        )
        return filtered

    def _log_filter_diagnostics(
        self,
        *,
        requested_genre: str,
        source_count: int,
        category_count: int,
        adult_count: int,
        cache_hit: bool,
        refresh: bool,
    ) -> None:
        if not requested_genre:
            return
        logger.info(
            "channels.category_filter requested_genre=%s "
            "requested_genre_normalized=%s matched_category_slug=%s "
            "channels_before_filter=%s channels_after_category_filter=%s "
            "channels_after_adult_filter=%s cache_hit=%s refresh=%s",
            requested_genre,
            normalize_channel_category_name(requested_genre),
            slugify_channel_category(requested_genre),
            source_count,
            category_count,
            adult_count,
            cache_hit,
            refresh,
        )
