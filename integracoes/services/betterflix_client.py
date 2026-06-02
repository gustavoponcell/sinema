"""HTTP client for documented BetterFlix player and recents endpoints."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

import httpx
from django.conf import settings

from integracoes.exceptions import (
    BetterFlixConnectionError,
    BetterFlixHTTPError,
    BetterFlixResponseError,
    BetterFlixTimeoutError,
    BetterFlixValidationError,
)


class BetterFlixClient:
    RECENT_KINDS = frozenset({"all", "movies", "series", "episodes"})

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        client: httpx.Client | None = None,
    ):
        self.base_url = self._normalize_base_url(
            base_url or settings.BETTERFLIX_BASE_URL
        )
        self.timeout = (
            timeout if timeout is not None else settings.BETTERFLIX_TIMEOUT_SECONDS
        )
        self._client = client

    @property
    def http_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout),
            )
        return self._client

    def list_recent_ids(
        self,
        kind: str,
        *,
        page: int = 1,
        limit: int = 100,
        force: bool = False,
    ) -> set[str]:
        if kind not in self.RECENT_KINDS:
            raise BetterFlixValidationError("Tipo de recentes BetterFlix invalido.")
        path = "/api/recents" if kind == "all" else f"/api/recents/{kind}"
        payload = self._get_json(
            path,
            params={
                "page": str(self._validate_positive_int(page, "page")),
                "limit": str(self._validate_positive_int(limit, "limit")),
                "force": "true" if force else "false",
            },
        )
        return self._normalize_id_set(payload)

    def build_movie_url(self, tmdb_id: str | int) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        params = self._player_params({"id": safe_id, "type": "movie"})
        return f"{self.base_url}/api/player?{urlencode(params)}"

    def build_episode_url(
        self,
        tmdb_id: str | int,
        *,
        season: int,
        episode: int,
    ) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        params = self._player_params(
            {
                "id": safe_id,
                "type": "tv",
                "season": str(self._validate_positive_int(season, "season")),
                "episode": str(self._validate_positive_int(episode, "episode")),
            }
        )
        return f"{self.base_url}/api/player?{urlencode(params)}"

    def build_channel_url(self, channel_id: str | int) -> str:
        safe_id = self._validate_external_id(channel_id, "channel_id")
        params = self._player_params({"id": safe_id, "type": "channel"})
        return f"{self.base_url}/api/player?{urlencode(params)}"

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def _player_params(self, params: dict[str, str]) -> dict[str, str]:
        source = str(settings.BETTERFLIX_DEFAULT_SOURCE or "").strip()
        if source:
            params["source"] = source
        key = str(settings.BETTERFLIX_B2B_KEY or "").strip()
        if key:
            params["key"] = key
        app_id = str(settings.BETTERFLIX_APP_ID or "").strip()
        if app_id:
            params["app_id"] = app_id
        return params

    def _get_json(
        self,
        path: str,
        params: Mapping[str, str] | None = None,
    ) -> Any:
        try:
            response = self.http_client.get(path, params=params)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise BetterFlixTimeoutError(
                "BetterFlix demorou demais para responder."
            ) from exc
        except httpx.ConnectError as exc:
            raise BetterFlixConnectionError(
                "Nao foi possivel conectar ao BetterFlix."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise BetterFlixHTTPError(
                f"BetterFlix retornou status HTTP {exc.response.status_code}."
            ) from exc
        except httpx.HTTPError as exc:
            raise BetterFlixConnectionError(
                "Falha HTTP ao consultar BetterFlix."
            ) from exc

        try:
            return response.json()
        except ValueError as exc:
            raise BetterFlixResponseError(
                "BetterFlix retornou JSON invalido."
            ) from exc

    @classmethod
    def _normalize_id_set(cls, payload: Any) -> set[str]:
        rows = cls._extract_rows(payload)
        ids = set()
        for row in rows:
            value = cls._extract_id(row)
            if value:
                ids.add(value)
        return ids

    @staticmethod
    def _extract_rows(payload: Any) -> list[Any]:
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("results", "items", "data", "recents", "movies", "series"):
                rows = payload.get(key)
                if isinstance(rows, list):
                    return rows
        raise BetterFlixResponseError("Lista BetterFlix ausente ou invalida.")

    @staticmethod
    def _extract_id(row: Any) -> str:
        if isinstance(row, str | int):
            return str(row).strip()
        if isinstance(row, Mapping):
            for key in (
                "id",
                "tmdb_id",
                "tmdb",
                "external_id",
                "movie_id",
                "series_id",
                "tv_id",
            ):
                value = row.get(key)
                if value not in (None, ""):
                    return str(value).strip()
        return ""

    @staticmethod
    def _normalize_base_url(base_url: str) -> str:
        base_url = str(base_url).strip().rstrip("/")
        if not base_url.startswith(("http://", "https://")):
            raise BetterFlixValidationError(
                "BETTERFLIX_BASE_URL deve usar HTTP ou HTTPS."
            )
        return base_url

    @staticmethod
    def _validate_external_id(value: str | int, field_name: str) -> str:
        value = str(value).strip()
        if not value:
            raise BetterFlixValidationError(f"{field_name} nao pode ser vazio.")
        if "/" in value or "#" in value or "?" in value:
            raise BetterFlixValidationError(
                f"{field_name} contem caracteres invalidos."
            )
        return value

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise BetterFlixValidationError(
                f"{field_name} deve ser inteiro."
            ) from exc
        if number < 1:
            raise BetterFlixValidationError(f"{field_name} deve ser maior que zero.")
        return number
