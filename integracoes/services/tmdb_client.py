"""Optional TMDB client for metadata enrichment."""

import logging
import time
from datetime import timedelta
from typing import Any

import httpx
from django.conf import settings
from django.db import OperationalError
from django.utils import timezone

from catalogo.models import (
    CacheMetadata,
    CacheTemporada,
    Midia,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from core.constants import EPISODIC_MEDIA_TYPES
from integracoes.dto import (
    TmdbEpisode,
    TmdbMetadata,
    TmdbMetadataResult,
    TmdbSeasonResult,
)
from integracoes.exceptions import (
    TmdbConnectionError,
    TmdbHTTPError,
    TmdbResponseError,
    TmdbTimeoutError,
    TmdbValidationError,
)

logger = logging.getLogger(__name__)


class TmdbClient:
    BASE_URL = "https://api.themoviedb.org/3"
    IMAGE_BASE_URL = "https://image.tmdb.org/t/p"
    POSTER_SIZE = "w500"
    BACKDROP_SIZE = "w1280"
    STILL_SIZE = "w300"
    EPISODIC_TYPES = EPISODIC_MEDIA_TYPES

    def __init__(
        self,
        api_token: str | None = None,
        language: str | None = None,
        region: str | None = None,
        cache_ttl_hours: int | None = None,
        timeout: float | None = None,
        client: httpx.Client | None = None,
    ):
        self.api_token = api_token if api_token is not None else settings.TMDB_API_TOKEN
        self.language = language or settings.TMDB_LANGUAGE
        self.region = region or settings.TMDB_REGION
        self.cache_ttl_hours = (
            cache_ttl_hours
            if cache_ttl_hours is not None
            else settings.TMDB_CACHE_TTL_HOURS
        )
        self.timeout = timeout if timeout is not None else settings.TMDB_TIMEOUT
        self._client = client

    @property
    def is_available(self) -> bool:
        return bool(self.api_token)

    def get_movie_details(self, tmdb_id: str | int) -> TmdbMetadataResult:
        if not self.is_available:
            return self._unavailable_result()
        payload = self._get_json(f"/movie/{self._validate_tmdb_id(tmdb_id)}")
        metadata = self._normalize_movie(payload)
        return TmdbMetadataResult(available=True, metadata=metadata)

    def get_series_details(self, tmdb_id: str | int) -> TmdbMetadataResult:
        return self._get_tv_details(tmdb_id, TipoMidia.SERIE)

    def _get_tv_details(
        self,
        tmdb_id: str | int,
        media_type: str,
    ) -> TmdbMetadataResult:
        if not self.is_available:
            return self._unavailable_result()
        payload = self._get_json(f"/tv/{self._validate_tmdb_id(tmdb_id)}")
        metadata = self._normalize_series(payload, media_type=media_type)
        return TmdbMetadataResult(available=True, metadata=metadata)

    def get_details(self, tmdb_id: str | int, media_type: str) -> TmdbMetadataResult:
        if media_type == TipoMidia.FILME:
            return self.get_movie_details(tmdb_id)
        if media_type in self.EPISODIC_TYPES:
            return self._get_tv_details(tmdb_id, media_type)
        raise TmdbValidationError(f"Tipo de midia invalido: {media_type}.")

    def search_movies(self, query: str, *, limit: int = 24) -> list[TmdbMetadata]:
        if not self.is_available:
            return []
        payload = self._get_json(
            "/search/movie",
            extra_params={"query": query.strip(), "page": "1"},
        )
        return [
            self._normalize_movie(row)
            for row in self._search_results(payload, limit=limit)
        ]

    def search_tv(self, query: str, *, limit: int = 24) -> list[TmdbMetadata]:
        if not self.is_available:
            return []
        payload = self._get_json(
            "/search/tv",
            extra_params={"query": query.strip(), "page": "1"},
        )
        return [
            self._normalize_series(row, media_type=TipoMidia.SERIE)
            for row in self._search_results(payload, limit=limit)
        ]

    def get_season_details(
        self,
        series_id: str | int,
        season_number: int,
    ) -> TmdbSeasonResult:
        if not self.is_available:
            return TmdbSeasonResult(
                available=False,
                reason="TMDB_API_TOKEN nao configurado.",
            )

        safe_series_id = self._validate_tmdb_id(series_id)
        safe_season = self._validate_season_number(season_number)
        payload = self._get_json(f"/tv/{safe_series_id}/season/{safe_season}")
        return self._normalize_season(payload, series_id=str(safe_series_id))

    def list_season_episodes(
        self,
        series_id: str | int,
        season_number: int,
    ) -> tuple[TmdbEpisode, ...]:
        result = self.get_season_details(series_id, season_number)
        return result.episodes

    def get_cached_season_details(
        self,
        midia: Midia,
        season_number: int,
        force_refresh: bool = False,
    ) -> TmdbSeasonResult:
        if not self.is_available:
            return TmdbSeasonResult(
                available=False,
                reason="TMDB_API_TOKEN nao configurado.",
            )
        if midia.id_type != TipoIdentificador.TMDB:
            return TmdbSeasonResult(
                available=False,
                reason="Midia sem identificador TMDB.",
            )
        if midia.tipo not in self.EPISODIC_TYPES:
            return TmdbSeasonResult(
                available=False,
                reason="Metadados de temporada so existem para conteudo episodico.",
            )

        cached = self._get_valid_season_cache(
            midia,
            season_number=season_number,
            force_refresh=force_refresh,
        )
        if cached is not None:
            result = self.season_from_cache(cached.payload_json)
            return TmdbSeasonResult(
                available=True,
                series_id=result.series_id,
                season_number=result.season_number,
                episodes=result.episodes,
                from_cache=True,
            )

        result = self.get_season_details(midia.external_id, season_number)
        if result.available:
            self._save_season_cache(midia, result)
        return result

    def enrich_midia(
        self,
        midia: Midia,
        force_refresh: bool = False,
    ) -> TmdbMetadataResult:
        if not self.is_available:
            return self._unavailable_result()
        if midia.id_type != TipoIdentificador.TMDB:
            return TmdbMetadataResult(
                available=False,
                reason="Midia sem identificador TMDB.",
            )

        cached = self._get_valid_cache(midia, force_refresh=force_refresh)
        if cached is not None:
            metadata = self.metadata_from_cache(cached.payload_json)
            self._update_midia(midia, metadata)
            return TmdbMetadataResult(
                available=True,
                metadata=metadata,
                from_cache=True,
            )

        result = self.get_details(midia.external_id, midia.tipo)

        if result.metadata is None:
            return result

        self._save_cache(midia, result.metadata)
        self._update_midia(midia, result.metadata)
        return result

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    @property
    def http_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.BASE_URL,
                timeout=httpx.Timeout(self.timeout),
            )
        return self._client

    def _get_json(
        self,
        path: str,
        *,
        extra_params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        params = {"language": self.language, "region": self.region}
        if extra_params:
            params.update(extra_params)
        try:
            response = self.http_client.get(
                path,
                params=params,
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "accept": "application/json",
                },
            )
            response.raise_for_status()
        except httpx.ConnectTimeout as exc:
            logger.warning("Timeout de conexao ao consultar TMDB em %s.", path)
            raise TmdbTimeoutError("Tempo esgotado ao conectar ao TMDB.") from exc
        except httpx.ReadTimeout as exc:
            logger.warning("Timeout de leitura ao consultar TMDB em %s.", path)
            raise TmdbTimeoutError("Tempo esgotado ao ler resposta do TMDB.") from exc
        except httpx.PoolTimeout as exc:
            logger.warning("Timeout de pool ao consultar TMDB em %s.", path)
            raise TmdbTimeoutError("Tempo esgotado aguardando conexao TMDB.") from exc
        except httpx.TimeoutException as exc:
            logger.warning("Timeout ao consultar TMDB em %s.", path)
            raise TmdbTimeoutError("Tempo esgotado ao consultar TMDB.") from exc
        except httpx.ConnectError as exc:
            logger.warning("Falha de conexao ao consultar TMDB em %s.", path)
            raise TmdbConnectionError("Nao foi possivel conectar ao TMDB.") from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            logger.warning(
                "TMDB retornou status HTTP %s em %s.",
                status_code,
                path,
            )
            raise TmdbHTTPError(
                f"TMDB retornou status HTTP {status_code}.",
                status_code=status_code,
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Falha HTTP generica ao consultar TMDB em %s.", path)
            raise TmdbConnectionError("Falha HTTP ao consultar TMDB.") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("TMDB retornou JSON invalido em %s.", path)
            raise TmdbResponseError("TMDB retornou JSON invalido.") from exc
        if not isinstance(payload, dict):
            logger.warning("TMDB retornou resposta inesperada em %s.", path)
            raise TmdbResponseError("Resposta TMDB inesperada.")
        return payload

    def _normalize_movie(self, payload: dict[str, Any]) -> TmdbMetadata:
        tmdb_id = payload.get("id")
        title = payload.get("title") or payload.get("original_title") or ""
        release_date = payload.get("release_date") or ""
        return self._build_metadata(
            payload=payload,
            tmdb_id=tmdb_id,
            media_type=TipoMidia.FILME,
            title=title,
            date_value=release_date,
        )

    def _normalize_series(
        self,
        payload: dict[str, Any],
        media_type: str = TipoMidia.SERIE,
    ) -> TmdbMetadata:
        tmdb_id = payload.get("id")
        title = payload.get("name") or payload.get("original_name") or ""
        first_air_date = payload.get("first_air_date") or ""
        return self._build_metadata(
            payload=payload,
            tmdb_id=tmdb_id,
            media_type=media_type,
            title=title,
            date_value=first_air_date,
        )

    def _build_metadata(
        self,
        payload: dict[str, Any],
        tmdb_id: Any,
        media_type: str,
        title: str,
        date_value: str,
    ) -> TmdbMetadata:
        if tmdb_id is None:
            raise TmdbResponseError("Resposta TMDB sem id.")

        return TmdbMetadata(
            tmdb_id=str(tmdb_id),
            media_type=media_type,
            title=str(title),
            poster_url=self._image_url(payload.get("poster_path"), self.POSTER_SIZE),
            backdrop_url=self._image_url(
                payload.get("backdrop_path"),
                self.BACKDROP_SIZE,
            ),
            sinopse=str(payload.get("overview") or ""),
            year=self._year_from_date(date_value),
            genres=self._normalize_genres(payload.get("genres")),
            raw=payload,
        )

    def _normalize_season(
        self,
        payload: dict[str, Any],
        *,
        series_id: str,
    ) -> TmdbSeasonResult:
        season_number = payload.get("season_number")
        if season_number is None:
            raise TmdbResponseError("Resposta TMDB de temporada sem season_number.")
        rows = payload.get("episodes")
        if not isinstance(rows, list):
            raise TmdbResponseError("Resposta TMDB de temporada sem episodios.")

        episodes = tuple(
            self._normalize_episode(row, fallback_season=int(season_number))
            for row in rows
            if isinstance(row, dict) and row.get("episode_number") is not None
        )
        return TmdbSeasonResult(
            available=True,
            series_id=series_id,
            season_number=int(season_number),
            episodes=episodes,
        )

    def _normalize_episode(
        self,
        payload: dict[str, Any],
        *,
        fallback_season: int,
    ) -> TmdbEpisode:
        return TmdbEpisode(
            episode_number=int(payload.get("episode_number")),
            season_number=int(payload.get("season_number") or fallback_season),
            name=str(payload.get("name") or ""),
            overview=str(payload.get("overview") or ""),
            still_url=self._image_url(payload.get("still_path"), self.STILL_SIZE),
            air_date=str(payload.get("air_date") or ""),
            runtime=self._normalize_runtime(payload.get("runtime")),
            raw=payload,
        )

    @staticmethod
    def _search_results(payload: dict[str, Any], *, limit: int) -> list[dict[str, Any]]:
        rows = payload.get("results")
        if not isinstance(rows, list):
            raise TmdbResponseError("Resposta TMDB de busca sem lista de resultados.")
        return [row for row in rows[:limit] if isinstance(row, dict) and row.get("id")]

    def _get_valid_cache(
        self,
        midia: Midia,
        force_refresh: bool,
    ) -> CacheMetadata | None:
        if force_refresh:
            return None
        cache = (
            CacheMetadata.objects.filter(
                midia=midia,
                provider_metadata=ProviderMetadata.TMDB,
                expiracao__gt=timezone.now(),
            )
            .order_by("-atualizado_em")
            .first()
        )
        return cache

    def _get_valid_season_cache(
        self,
        midia: Midia,
        *,
        season_number: int,
        force_refresh: bool,
    ) -> CacheTemporada | None:
        if force_refresh:
            return None
        return (
            CacheTemporada.objects.filter(
                midia=midia,
                provider_metadata=ProviderMetadata.TMDB,
                temporada=season_number,
                idioma=self.language,
                expiracao__gt=timezone.now(),
            )
            .order_by("-atualizado_em")
            .first()
        )

    def _save_cache(self, midia: Midia, metadata: TmdbMetadata) -> None:
        payload = self._metadata_to_cache_payload(metadata)
        self._run_sqlite_write(
            lambda: CacheMetadata.objects.update_or_create(
                midia=midia,
                provider_metadata=ProviderMetadata.TMDB,
                defaults={
                    "payload_json": payload,
                    "expiracao": timezone.now()
                    + timedelta(hours=self.cache_ttl_hours),
                },
            ),
            operation="salvar cache TMDB",
        )

    def _save_season_cache(self, midia: Midia, result: TmdbSeasonResult) -> None:
        if result.season_number is None:
            return
        payload = self._season_to_cache_payload(result)
        self._run_sqlite_write(
            lambda: CacheTemporada.objects.update_or_create(
                midia=midia,
                provider_metadata=ProviderMetadata.TMDB,
                temporada=result.season_number,
                idioma=self.language,
                defaults={
                    "payload_json": payload,
                    "expiracao": timezone.now()
                    + timedelta(hours=self.cache_ttl_hours),
                },
            ),
            operation="salvar cache de temporada TMDB",
        )

    def _update_midia(self, midia: Midia, metadata: TmdbMetadata) -> None:
        midia.titulo = metadata.title or midia.titulo
        midia.poster_url = metadata.poster_url or midia.poster_url
        midia.backdrop_url = metadata.backdrop_url or midia.backdrop_url
        midia.sinopse = metadata.sinopse or midia.sinopse
        midia.ano = metadata.year or midia.ano
        midia.metadata_atualizada_em = timezone.now()
        self._run_sqlite_write(
            lambda: midia.save(
                update_fields=[
                    "titulo",
                    "poster_url",
                    "backdrop_url",
                    "sinopse",
                    "ano",
                    "metadata_atualizada_em",
                    "atualizado_em",
                ]
            ),
            operation="atualizar midia com TMDB",
        )

    @staticmethod
    def _run_sqlite_write(operation_func, *, operation: str) -> None:
        delays = (0.1, 0.25, 0.5)
        for attempt, delay in enumerate((*delays, None), start=1):
            try:
                operation_func()
                return
            except OperationalError as exc:
                if "database is locked" not in str(exc).lower():
                    raise
                if delay is None:
                    logger.warning(
                        "Falha ao %s; metadados serao exibidos sem gravar cache.",
                        operation,
                    )
                    return
                logger.info(
                    "SQLite ocupado ao %s; nova tentativa %s.",
                    operation,
                    attempt,
                )
                time.sleep(delay)

    def _metadata_to_cache_payload(self, metadata: TmdbMetadata) -> dict[str, Any]:
        return {
            "tmdb_id": metadata.tmdb_id,
            "media_type": metadata.media_type,
            "title": metadata.title,
            "poster_url": metadata.poster_url,
            "backdrop_url": metadata.backdrop_url,
            "sinopse": metadata.sinopse,
            "year": metadata.year,
            "genres": list(metadata.genres),
            "raw": metadata.raw,
        }

    def _season_to_cache_payload(self, result: TmdbSeasonResult) -> dict[str, Any]:
        return {
            "series_id": result.series_id,
            "season_number": result.season_number,
            "episodes": [
                {
                    "episode_number": episode.episode_number,
                    "season_number": episode.season_number,
                    "name": episode.name,
                    "overview": episode.overview,
                    "still_url": episode.still_url,
                    "air_date": episode.air_date,
                    "runtime": episode.runtime,
                    "raw": episode.raw,
                }
                for episode in result.episodes
            ],
        }

    def metadata_from_cache(self, payload: dict[str, Any]) -> TmdbMetadata:
        return TmdbMetadata(
            tmdb_id=str(payload.get("tmdb_id") or ""),
            media_type=str(payload.get("media_type") or ""),
            title=str(payload.get("title") or ""),
            poster_url=str(payload.get("poster_url") or ""),
            backdrop_url=str(payload.get("backdrop_url") or ""),
            sinopse=str(payload.get("sinopse") or ""),
            year=payload.get("year"),
            genres=tuple(payload.get("genres") or ()),
            raw=dict(payload.get("raw") or {}),
        )

    def season_from_cache(self, payload: dict[str, Any]) -> TmdbSeasonResult:
        episodes = tuple(
            TmdbEpisode(
                episode_number=int(row.get("episode_number")),
                season_number=int(row.get("season_number")),
                name=str(row.get("name") or ""),
                overview=str(row.get("overview") or ""),
                still_url=str(row.get("still_url") or ""),
                air_date=str(row.get("air_date") or ""),
                runtime=row.get("runtime"),
                raw=dict(row.get("raw") or {}),
            )
            for row in payload.get("episodes", [])
            if isinstance(row, dict)
            and row.get("episode_number") is not None
            and row.get("season_number") is not None
        )
        return TmdbSeasonResult(
            available=True,
            series_id=str(payload.get("series_id") or ""),
            season_number=payload.get("season_number"),
            episodes=episodes,
            from_cache=True,
        )

    @staticmethod
    def _unavailable_result() -> TmdbMetadataResult:
        return TmdbMetadataResult(
            available=False,
            reason="TMDB_API_TOKEN nao configurado.",
        )

    @staticmethod
    def _validate_tmdb_id(value: str | int) -> int:
        try:
            tmdb_id = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise TmdbValidationError("ID TMDB deve ser inteiro.") from exc
        if tmdb_id < 1:
            raise TmdbValidationError("ID TMDB deve ser maior que zero.")
        return tmdb_id

    @staticmethod
    def _validate_season_number(value: int) -> int:
        try:
            season_number = int(value)
        except (TypeError, ValueError) as exc:
            raise TmdbValidationError("Temporada deve ser inteira.") from exc
        if season_number < 1:
            raise TmdbValidationError("Temporada deve ser maior que zero.")
        return season_number

    @classmethod
    def _image_url(cls, path: Any, size: str) -> str:
        if not path:
            return ""
        path = str(path)
        if not path.startswith("/"):
            path = f"/{path}"
        return f"{cls.IMAGE_BASE_URL}/{size}{path}"

    @staticmethod
    def _year_from_date(value: str) -> int | None:
        if not value:
            return None
        try:
            return int(value[:4])
        except ValueError:
            return None

    @staticmethod
    def _normalize_runtime(value: Any) -> int | None:
        if value in (None, ""):
            return None
        try:
            runtime = int(value)
        except (TypeError, ValueError):
            return None
        return runtime if runtime > 0 else None

    @staticmethod
    def _normalize_genres(value: Any) -> tuple[str, ...]:
        if not isinstance(value, list):
            return ()
        names = []
        for item in value:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
        return tuple(names)
