"""Local searchable index built from persisted catalog metadata."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from django.utils import timezone

from biblioteca.models import Favorito, ItemLista
from catalogo.models import (
    CacheCatalogo,
    Midia,
    ProviderCatalogo,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from integracoes.dto import SuperFlixMediaItem

TYPE_PRIORITY = (TipoMidia.FILME, TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA)
WORD_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
SPACE_RE = re.compile(r"\s+")
YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|21\d{2}|22\d{2})\b")


@dataclass(frozen=True, slots=True)
class SearchIndexEntry:
    midia: Midia
    title: str
    title_normalized: str
    original_title_normalized: str
    aliases_normalized: tuple[str, ...]
    poster_url: str
    year: int | None
    provider_count: int
    library_bonus: int


def normalize_search_text(value: object) -> str:
    """Normalize user/title text for accent-insensitive local search."""

    normalized = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    without_accents = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    without_punctuation = WORD_RE.sub(" ", without_accents)
    return SPACE_RE.sub(" ", without_punctuation).strip()


def normalize_query_text(value: object) -> str:
    return normalize_search_text(YEAR_RE.sub(" ", str(value or "")))


def extract_year(value: str) -> int | None:
    match = YEAR_RE.search(str(value or ""))
    return int(match.group(1)) if match else None


class SearchIndexService:
    """Search local Midia/CacheMetadata without network calls or migrations."""

    def __init__(self, *, limit: int):
        self.limit = limit
        self._provider_ids = self._load_provider_ids()

    def search(self, query: str) -> list[SuperFlixMediaItem]:
        normalized_query = normalize_query_text(query)
        if not normalized_query:
            return []

        query_year = extract_year(query)
        ranked = []
        for entry in self._entries():
            match_rank = self._match_rank(normalized_query, entry)
            if match_rank is None:
                continue
            ranked.append((self._score(match_rank, query_year, entry), entry))

        ranked.sort(key=lambda row: row[0])
        return [self._to_item(entry) for _score, entry in ranked[: self.limit]]

    def _entries(self) -> list[SearchIndexEntry]:
        midias = (
            Midia.objects.filter(
                provider=ProviderCatalogo.SUPERFLIX,
                id_type=TipoIdentificador.TMDB,
            )
            .prefetch_related("caches_metadata")
            .order_by("tipo", "titulo", "external_id")
        )
        midia_ids = [midia.id for midia in midias]
        favorite_ids = set(
            Favorito.objects.filter(midia_id__in=midia_ids).values_list(
                "midia_id",
                flat=True,
            )
        )
        list_ids = set(
            ItemLista.objects.filter(midia_id__in=midia_ids).values_list(
                "midia_id",
                flat=True,
            )
        )

        entries = []
        for midia in midias:
            payload = self._metadata_payload(midia)
            title = midia.titulo or str(payload.get("title") or "")
            if not title:
                continue
            aliases = self._aliases(payload)
            original_title = self._original_title(payload)
            provider_count = self._provider_count(midia.tipo, midia.external_id)
            entries.append(
                SearchIndexEntry(
                    midia=midia,
                    title=title,
                    title_normalized=normalize_search_text(title),
                    original_title_normalized=normalize_search_text(original_title),
                    aliases_normalized=tuple(
                        normalize_search_text(alias) for alias in aliases if alias
                    ),
                    poster_url=midia.poster_url or str(payload.get("poster_url") or ""),
                    year=midia.ano or self._payload_year(payload),
                    provider_count=provider_count,
                    library_bonus=int(midia.id in favorite_ids) + int(
                        midia.id in list_ids
                    ),
                )
            )
        return entries

    @staticmethod
    def _metadata_payload(midia: Midia) -> dict[str, Any]:
        for cache in midia.caches_metadata.all():
            if cache.provider_metadata == ProviderMetadata.TMDB:
                return dict(cache.payload_json or {})
        return {}

    @staticmethod
    def _aliases(payload: dict[str, Any]) -> tuple[str, ...]:
        aliases: list[str] = []
        raw = payload.get("raw") if isinstance(payload.get("raw"), dict) else {}
        for key in (
            "original_title",
            "original_name",
            "name",
            "title",
            "also_known_as",
            "alternative_titles",
        ):
            value = raw.get(key) if isinstance(raw, dict) else None
            aliases.extend(SearchIndexService._string_values(value))
        for key in ("aliases", "alternative_titles"):
            aliases.extend(SearchIndexService._string_values(payload.get(key)))
        return tuple(dict.fromkeys(alias for alias in aliases if alias))

    @staticmethod
    def _original_title(payload: dict[str, Any]) -> str:
        raw = payload.get("raw") if isinstance(payload.get("raw"), dict) else {}
        for key in ("original_title", "original_name"):
            value = raw.get(key) if isinstance(raw, dict) else ""
            if value:
                return str(value)
        return ""

    @staticmethod
    def _string_values(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            rows = value.get("titles") or value.get("results") or value.get("items")
            return SearchIndexService._string_values(rows)
        if isinstance(value, list | tuple):
            values = []
            for row in value:
                if isinstance(row, str):
                    values.append(row)
                elif isinstance(row, dict):
                    title = row.get("title") or row.get("name")
                    if title:
                        values.append(str(title))
            return values
        return []

    @staticmethod
    def _payload_year(payload: dict[str, Any]) -> int | None:
        value = payload.get("year")
        try:
            return int(value) if value else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _match_rank(
        normalized_query: str,
        entry: SearchIndexEntry,
    ) -> int | None:
        if entry.title_normalized == normalized_query:
            return 0
        if entry.title_normalized.startswith(normalized_query):
            return 1
        if normalized_query in entry.title_normalized:
            return 2
        if entry.original_title_normalized and normalized_query in (
            entry.original_title_normalized
        ):
            return 3
        if any(normalized_query in alias for alias in entry.aliases_normalized):
            return 3
        if str(entry.midia.external_id) == normalized_query:
            return 4
        return None

    @staticmethod
    def _score(
        match_rank: int,
        query_year: int | None,
        entry: SearchIndexEntry,
    ) -> tuple[int, int, int, int, int, int, str]:
        year_rank = 0
        if query_year is not None:
            year_rank = 0 if entry.year == query_year else 1
        return (
            match_rank,
            0 if entry.poster_url else 1,
            -entry.provider_count,
            year_rank,
            -entry.library_bonus,
            len(entry.title_normalized),
            entry.title_normalized,
        )

    def _provider_count(self, media_type: str, external_id: str) -> int:
        count = 1
        if media_type == TipoMidia.FILME and external_id in self._provider_ids.get(
            "pomfy:filmes",
            set(),
        ):
            count += 1
        if media_type in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}:
            if external_id in self._provider_ids.get("pomfy:series", set()):
                count += 1
        betterflix_key = (
            "betterflix:recents:movies:page:1:limit:100"
            if media_type == TipoMidia.FILME
            else "betterflix:recents:series:page:1:limit:100"
        )
        if external_id in self._provider_ids.get(betterflix_key, set()):
            count += 1
        return count

    @staticmethod
    def _load_provider_ids() -> dict[str, set[str]]:
        keys = (
            "pomfy:filmes",
            "pomfy:series",
            "betterflix:recents:movies:page:1:limit:100",
            "betterflix:recents:series:page:1:limit:100",
        )
        caches = CacheCatalogo.objects.filter(
            cache_key__in=keys,
            expiracao__gt=timezone.now(),
        )
        return {
            cache.cache_key: SearchIndexService._ids_from_payload(cache.payload_json)
            for cache in caches
        }

    @staticmethod
    def _ids_from_payload(payload: Any) -> set[str]:
        if not isinstance(payload, list):
            return set()
        ids = set()
        for row in payload:
            if isinstance(row, str | int):
                ids.add(str(row))
            elif isinstance(row, dict):
                value = row.get("external_id") or row.get("id") or row.get("tmdb_id")
                if value:
                    ids.add(str(value))
        return ids

    @staticmethod
    def _to_item(entry: SearchIndexEntry) -> SuperFlixMediaItem:
        return SuperFlixMediaItem(
            external_id=entry.midia.external_id,
            media_type=entry.midia.tipo,
            title=entry.title,
            poster_url=entry.poster_url,
            year=entry.year,
            raw={
                "source": "local_search_index",
                "provider_count": entry.provider_count,
                "aliases": list(entry.aliases_normalized),
            },
        )
