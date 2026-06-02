"""HTTP client for documented Pomfy playback/catalog endpoints."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urljoin

import httpx
from django.conf import settings

from integracoes.exceptions import (
    PomfyConnectionError,
    PomfyHTTPError,
    PomfyResponseError,
    PomfyTimeoutError,
    PomfyValidationError,
)


class PomfyClient:
    CATALOG_TYPES = frozenset({"filmes", "series"})

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        client: httpx.Client | None = None,
    ):
        self.base_url = self._normalize_base_url(base_url or settings.POMFY_BASE_URL)
        self.timeout = (
            timeout if timeout is not None else settings.POMFY_TIMEOUT_SECONDS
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

    def list_movie_ids(self) -> set[str]:
        return self.list_catalog_ids("filmes")

    def list_series_ids(self) -> set[str]:
        return self.list_catalog_ids("series")

    def list_catalog_ids(self, catalog_type: str) -> set[str]:
        if catalog_type not in self.CATALOG_TYPES:
            raise PomfyValidationError("Tipo de catalogo Pomfy invalido.")
        payload = self._get_json(
            "/lista",
            params={"tipo": catalog_type, "formato": "json"},
        )
        return self._normalize_id_set(payload)

    def build_movie_url(
        self,
        tmdb_id: str | int,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        return self._build_url(f"/filme/{quote(safe_id)}", options)

    def build_episode_url(
        self,
        tmdb_id: str | int,
        *,
        season: int,
        episode: int,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        safe_season = self._validate_positive_int(season, "season")
        safe_episode = self._validate_positive_int(episode, "episode")
        return self._build_url(
            f"/serie/{quote(safe_id)}/{safe_season}/{safe_episode}",
            options,
        )

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def _get_json(
        self,
        path: str,
        params: Mapping[str, str] | None = None,
    ) -> Any:
        try:
            response = self.http_client.get(path, params=params)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise PomfyTimeoutError("Pomfy demorou demais para responder.") from exc
        except httpx.ConnectError as exc:
            raise PomfyConnectionError("Nao foi possivel conectar ao Pomfy.") from exc
        except httpx.HTTPStatusError as exc:
            raise PomfyHTTPError(
                f"Pomfy retornou status HTTP {exc.response.status_code}."
            ) from exc
        except httpx.HTTPError as exc:
            raise PomfyConnectionError("Falha HTTP ao consultar Pomfy.") from exc

        try:
            return response.json()
        except ValueError as exc:
            raise PomfyResponseError("Pomfy retornou JSON invalido.") from exc

    def _build_url(self, path: str, options: Mapping[str, Any] | None = None) -> str:
        fragment = self._build_fragment(options)
        return f"{self.base_url}{path}{fragment}"

    @classmethod
    def _build_fragment(cls, options: Mapping[str, Any] | None = None) -> str:
        if not options:
            return ""
        parts = []
        if options.get("eplist"):
            parts.append("eplist")
        color = str(options.get("color") or "").strip().lstrip("#")
        if color:
            parts.append(f"cor:{cls._validate_hex_color(color)}")
        return "#" + "&".join(parts) if parts else ""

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
            for key in ("ids", "results", "items", "data", "lista", "catalogo"):
                rows = payload.get(key)
                if isinstance(rows, list):
                    return rows
        raise PomfyResponseError("Lista Pomfy ausente ou invalida.")

    @staticmethod
    def _extract_id(row: Any) -> str:
        if isinstance(row, str | int):
            return str(row).strip()
        if isinstance(row, Mapping):
            for key in ("id", "tmdb_id", "tmdb", "external_id", "ID"):
                value = row.get(key)
                if value not in (None, ""):
                    return str(value).strip()
        return ""

    @staticmethod
    def _normalize_base_url(base_url: str) -> str:
        base_url = str(base_url).strip().rstrip("/")
        if not base_url.startswith(("http://", "https://")):
            raise PomfyValidationError("POMFY_BASE_URL deve usar HTTP ou HTTPS.")
        return base_url

    @staticmethod
    def _validate_external_id(value: str | int, field_name: str) -> str:
        value = str(value).strip()
        if not value:
            raise PomfyValidationError(f"{field_name} nao pode ser vazio.")
        if "/" in value or "#" in value or "?" in value:
            raise PomfyValidationError(f"{field_name} contem caracteres invalidos.")
        return value

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise PomfyValidationError(f"{field_name} deve ser inteiro.") from exc
        if number < 1:
            raise PomfyValidationError(f"{field_name} deve ser maior que zero.")
        return number

    @staticmethod
    def _validate_hex_color(value: Any) -> str:
        color = str(value).strip().lstrip("#")
        if len(color) not in {3, 6}:
            raise PomfyValidationError("Cor Pomfy deve ser hexadecimal.")
        if any(char not in "0123456789abcdefABCDEF" for char in color):
            raise PomfyValidationError("Cor Pomfy deve ser hexadecimal.")
        return color.lower()

    def _normalize_public_url(self, value: str) -> str:
        return urljoin(f"{self.base_url}/", value)
