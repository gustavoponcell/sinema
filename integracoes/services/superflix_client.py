"""HTTP client for the SuperFlixAPI."""

import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx
from django.conf import settings

from catalogo.services.channel_categories import (
    display_channel_category_name,
    slugify_channel_category,
)
from integracoes.dto import (
    SuperFlixChannelCategory,
    SuperFlixChannelItem,
    SuperFlixGenre,
    SuperFlixMediaItem,
)
from integracoes.exceptions import (
    SuperFlixConnectionError,
    SuperFlixHTTPError,
    SuperFlixResponseError,
    SuperFlixTimeoutError,
    SuperFlixValidationError,
)

logger = logging.getLogger(__name__)


class SuperFlixClient:
    CATALOG_CATEGORIES = frozenset({"filme", "serie", "anime", "dorama"})
    GENRE_CATEGORIES = frozenset({"filme", "serie"})
    CHANNEL_CATEGORIES = frozenset({"canais", "canal", "channels", "channel"})
    EPISODIC_CATEGORIES = frozenset({"serie", "anime", "dorama"})
    PLAYER_FLAGS = frozenset({"noEpList", "noLink", "transparent"})
    STREAM_EXTENSIONS = (".m3u8", ".mp4", ".mpd")

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        client: httpx.Client | None = None,
    ):
        self.base_url = self._normalize_base_url(
            base_url or settings.SUPERFLIX_BASE_URL
        )
        self.timeout = timeout if timeout is not None else settings.SUPERFLIX_TIMEOUT
        self._client = client

    def list_movies(self) -> list[SuperFlixMediaItem]:
        return self.list_catalog("filme")

    def list_series(self) -> list[SuperFlixMediaItem]:
        return self.list_catalog("serie")

    def list_animes(self) -> list[SuperFlixMediaItem]:
        return self.list_catalog("anime")

    def list_doramas(self) -> list[SuperFlixMediaItem]:
        return self.list_catalog("dorama")

    def list_catalog(self, category: str) -> list[SuperFlixMediaItem]:
        self._validate_choice(category, self.CATALOG_CATEGORIES, "category")
        payload = self._get_json(
            "/lista",
            params={"category": category, "type": "tmdb", "format": "json"},
        )
        return self._normalize_media_list(payload, category)

    def search(self, query: str) -> list[SuperFlixMediaItem]:
        query = query.strip()
        if not query:
            raise SuperFlixValidationError("O termo de busca nao pode ser vazio.")

        payload = self._get_json(
            "/lista",
            params={"category": "pesquisa", "q": query, "format": "json"},
        )
        return self._normalize_media_list(payload, media_type="")

    def search_limited(
        self,
        query: str,
        *,
        limit: int,
    ) -> list[SuperFlixMediaItem]:
        query = query.strip()
        if not query:
            raise SuperFlixValidationError("O termo de busca nao pode ser vazio.")
        if limit <= 0:
            raise SuperFlixValidationError("O limite da busca deve ser positivo.")

        payload = self._get_json(
            "/lista",
            params={
                "category": "busca",
                "q": query,
                "limit": str(limit),
                "format": "json",
            },
        )
        return self._normalize_media_list(payload, media_type="")

    def list_genres(self, media_type: str) -> list[SuperFlixGenre]:
        self._validate_choice(media_type, self.GENRE_CATEGORIES, "media_type")
        payload = self._get_json(
            "/lista",
            params={"category": media_type, "type": "generos", "format": "json"},
        )
        return self._normalize_genres(payload)

    def list_channels(
        self,
        *,
        query: str = "",
        genre: str = "",
        limit: int | None = None,
        category: str = "canais",
    ) -> list[SuperFlixChannelItem]:
        self._validate_choice(category, self.CHANNEL_CATEGORIES, "category")
        params = {"category": category, "format": "json"}
        if query.strip():
            params["q"] = query.strip()
        if genre.strip():
            params["genre"] = genre.strip()
        if limit is not None:
            if limit <= 0:
                raise SuperFlixValidationError("O limite de canais deve ser positivo.")
            params["limit"] = str(limit)

        payload = self._get_json("/lista", params=params)
        return self._normalize_channels(payload)

    def list_channel_categories(self) -> list[SuperFlixChannelCategory]:
        payload = self._get_json(
            "/lista",
            params={"category": "channel_categories", "format": "json"},
        )
        return self._normalize_channel_categories(payload)

    def build_movie_player_url(
        self,
        movie_id: str | int,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        safe_id = self._validate_external_id(movie_id, "movie_id")
        return self._build_url(f"/filme/{quote(safe_id)}", options)

    def build_episode_player_url(
        self,
        tmdb_id: str | int,
        season: int,
        episode: int,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        safe_season = self._validate_positive_int(season, "season")
        safe_episode = self._validate_positive_int(episode, "episode")
        path = f"/serie/{quote(safe_id)}/{safe_season}/{safe_episode}"
        return self._build_url(path, options)

    def build_series_player_url(
        self,
        tmdb_id: str | int,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        safe_id = self._validate_external_id(tmdb_id, "tmdb_id")
        return self._build_url(f"/serie/{quote(safe_id)}", options)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    @property
    def http_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=True,
            )
        return self._client

    def _get_json(
        self,
        path: str,
        params: Mapping[str, str] | None = None,
    ) -> Any:
        try:
            response = self.http_client.get(path, params=params)
            response.raise_for_status()
        except httpx.ConnectTimeout as exc:
            message = "Tempo esgotado ao conectar ao SuperFlix."
            logger.warning("Timeout de conexao ao consultar SuperFlix em %s.", path)
            raise SuperFlixTimeoutError(message) from exc
        except httpx.ReadTimeout as exc:
            message = "Tempo esgotado ao ler resposta do SuperFlix."
            logger.warning("Timeout de leitura ao consultar SuperFlix em %s.", path)
            raise SuperFlixTimeoutError(message) from exc
        except httpx.PoolTimeout as exc:
            message = "Tempo esgotado aguardando conexao HTTP com SuperFlix."
            logger.warning("Timeout de pool ao consultar SuperFlix em %s.", path)
            raise SuperFlixTimeoutError(message) from exc
        except httpx.TimeoutException as exc:
            message = "Tempo esgotado ao consultar SuperFlix."
            logger.warning("Timeout ao consultar SuperFlix em %s.", path)
            raise SuperFlixTimeoutError(message) from exc
        except httpx.ConnectError as exc:
            message = "Nao foi possivel conectar ao SuperFlix."
            logger.warning("Falha de conexao ao consultar SuperFlix em %s.", path)
            raise SuperFlixConnectionError(message) from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            logger.warning(
                "SuperFlix retornou status HTTP %s em %s.",
                status_code,
                path,
            )
            raise SuperFlixHTTPError(
                f"SuperFlix retornou status HTTP {status_code}."
            ) from exc
        except httpx.HTTPError as exc:
            message = "Falha HTTP ao consultar SuperFlix."
            logger.warning("Falha HTTP generica ao consultar SuperFlix em %s.", path)
            raise SuperFlixConnectionError(message) from exc

        try:
            return response.json()
        except ValueError as exc:
            logger.warning("SuperFlix retornou JSON invalido em %s.", path)
            raise SuperFlixResponseError("SuperFlix retornou JSON invalido.") from exc

    def _build_url(
        self,
        path: str,
        options: Mapping[str, Any] | None = None,
    ) -> str:
        fragment = self._build_player_fragment(options)
        return f"{self.base_url}{path}{fragment}"

    def _build_player_fragment(self, options: Mapping[str, Any] | None = None) -> str:
        if not options:
            return ""

        parts: list[str] = []
        for key, value in options.items():
            if key in self.PLAYER_FLAGS:
                if value:
                    parts.append(key)
                continue
            if key == "color":
                color = self._validate_hex_color(value)
                parts.append(f"color:{color}")
                continue
            raise SuperFlixValidationError(f"Opcao de player invalida: {key}.")

        if not parts:
            return ""
        return "#" + "&".join(parts)

    def _normalize_media_list(
        self,
        payload: Any,
        media_type: str,
    ) -> list[SuperFlixMediaItem]:
        rows = self._extract_rows(payload)
        return [self._normalize_media_item(row, media_type) for row in rows]

    def _normalize_media_item(
        self,
        row: Any,
        fallback_media_type: str,
    ) -> SuperFlixMediaItem:
        if isinstance(row, str | int):
            external_id = str(row).strip()
            if not external_id:
                raise SuperFlixResponseError(
                    "Item SuperFlix sem identificador externo."
                )
            return SuperFlixMediaItem(
                external_id=external_id,
                media_type=fallback_media_type,
                raw={"id": external_id},
            )

        if not isinstance(row, Mapping):
            raise SuperFlixResponseError("Itens SuperFlix devem ser objetos ou IDs.")

        external_id = self._first_value(
            row,
            ("id", "tmdb_id", "imdb_id", "external_id", "ID"),
        )
        if external_id is None:
            raise SuperFlixResponseError("Item SuperFlix sem identificador externo.")

        title = self._first_value(row, ("titulo", "title", "nome", "name")) or ""
        poster_url = self._first_value(row, ("poster", "poster_url", "capa")) or ""
        raw_year = self._first_value(row, ("ano", "year", "release_year"))
        media_type = (
            self._first_value(row, ("tipo", "type", "category")) or fallback_media_type
        )

        return SuperFlixMediaItem(
            external_id=str(external_id),
            media_type=str(media_type),
            title=str(title),
            poster_url=str(poster_url),
            year=self._normalize_year(raw_year),
            raw=dict(row),
        )

    def _normalize_genres(self, payload: Any) -> list[SuperFlixGenre]:
        rows = self._extract_rows(payload)
        genres: list[SuperFlixGenre] = []
        for row in rows:
            name = self._first_value(row, ("nome", "name", "genero", "title"))
            if name is None:
                raise SuperFlixResponseError("Genero SuperFlix sem nome.")
            external_id = self._first_value(row, ("id", "slug", "external_id")) or ""
            genres.append(
                SuperFlixGenre(
                    name=str(name),
                    external_id=str(external_id),
                    raw=dict(row),
                )
            )
        return genres

    def _normalize_channels(self, payload: Any) -> list[SuperFlixChannelItem]:
        rows = self._extract_channel_rows(payload)
        channels = []
        for row in rows:
            channel = self._normalize_channel_item(row)
            if channel.title:
                channels.append(channel)
        return channels

    def _normalize_channel_item(self, row: Any) -> SuperFlixChannelItem:
        if not isinstance(row, Mapping):
            raise SuperFlixResponseError("Canal SuperFlix deve ser um objeto JSON.")

        title = self._first_value(
            row,
            ("titulo", "title", "nome", "name", "canal", "channel"),
        )
        if title is None:
            raise SuperFlixResponseError("Canal SuperFlix sem nome.")

        slug = self._first_value(row, ("slug", "permalink", "key")) or ""
        external_id = (
            self._first_value(
                row,
                ("id", "channel_id", "canal_id", "external_id", "uuid", "code"),
            )
            or slug
            or self._slugify(str(title))
        )
        categories = self._normalize_text_tuple(
            self._first_value(
                row,
                ("categories", "categorias", "genres", "generos", "groups"),
            )
        )
        genre = (
            self._first_value(
                row,
                ("genre", "genero", "category", "categoria", "group", "grupo"),
            )
            or ""
        )
        if not categories and genre:
            categories = (str(genre),)

        embed_url = self._first_playback_url(
            row,
            ("embed_url", "iframe_url", "player_url", "embed", "iframe", "player"),
        )
        watch_url = self._first_playback_url(
            row,
            ("watch_url", "url", "link", "href"),
        )
        source_url = self._first_playback_url(row, ("source_url", "source", "src"))

        return SuperFlixChannelItem(
            external_id=str(external_id),
            slug=str(slug or ""),
            title=str(title),
            logo_url=self._normalize_public_url(
                self._first_value(
                    row,
                    (
                        "logo_url",
                        "logo",
                        "image_url",
                        "image",
                        "imagem",
                        "icon",
                        "thumb",
                        "thumbnail",
                        "poster",
                    ),
                )
            ),
            categories=categories,
            genre=str(genre),
            description=str(
                self._first_value(row, ("description", "descricao", "desc", "sinopse"))
                or ""
            ),
            watch_url=watch_url,
            embed_url=embed_url,
            source_url=source_url,
            raw=self._safe_raw(row),
        )

    def _normalize_channel_categories(
        self,
        payload: Any,
    ) -> list[SuperFlixChannelCategory]:
        rows = self._extract_channel_rows(payload)
        categories = []
        for row in rows:
            if isinstance(row, str):
                name = row.strip()
                slug = slugify_channel_category(name)
                raw = {}
            elif isinstance(row, Mapping):
                name = self._first_value(
                    row,
                    ("nome", "name", "titulo", "title", "genre", "genero"),
                )
                if name is None:
                    continue
                slug_source = self._first_value(row, ("slug", "id", "key")) or name
                slug = slugify_channel_category(str(slug_source))
                raw = self._safe_raw(row)
            else:
                continue
            if name:
                categories.append(
                    SuperFlixChannelCategory(
                        name=display_channel_category_name(str(name)),
                        slug=slug or slugify_channel_category(str(name)),
                        raw=raw,
                    )
                )
        return categories

    def _extract_rows(self, payload: Any) -> list[Any]:
        if isinstance(payload, list):
            rows = payload
        elif isinstance(payload, dict):
            rows = self._first_value(
                payload,
                ("results", "items", "data", "lista", "catalogo", "generos"),
            )
        else:
            raise SuperFlixResponseError("Resposta SuperFlix inesperada.")

        if not isinstance(rows, list):
            raise SuperFlixResponseError("Lista SuperFlix ausente ou invalida.")
        return rows

    def _extract_channel_rows(self, payload: Any) -> list[Any]:
        if isinstance(payload, list):
            rows = payload
        elif isinstance(payload, dict):
            rows = self._first_value(
                payload,
                (
                    "channels",
                    "canais",
                    "results",
                    "items",
                    "data",
                    "lista",
                    "categories",
                    "categorias",
                ),
            )
        else:
            raise SuperFlixResponseError("Resposta SuperFlix de canais inesperada.")

        if not isinstance(rows, list):
            raise SuperFlixResponseError("Lista de canais ausente ou invalida.")
        return rows

    @staticmethod
    def _first_value(row: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
        for key in keys:
            if key in row and row[key] not in (None, ""):
                return row[key]
        return None

    def _first_playback_url(self, row: Mapping[str, Any], keys: tuple[str, ...]) -> str:
        for key in keys:
            value = self._first_value(row, (key,))
            normalized = self._normalize_playback_url(value)
            if normalized:
                return normalized
        return ""

    def _normalize_public_url(self, value: Any) -> str:
        value = str(value or "").strip()
        if not value or value.lower().startswith(("javascript:", "data:")):
            return ""
        return urljoin(f"{self.base_url}/", value)

    def _normalize_playback_url(self, value: Any) -> str:
        url = self._normalize_public_url(value)
        if not url:
            return ""
        parsed = urlparse(url)
        lower_path = parsed.path.lower()
        if any(lower_path.endswith(extension) for extension in self.STREAM_EXTENSIONS):
            return ""
        if any(extension in lower_path for extension in self.STREAM_EXTENSIONS):
            return ""
        return url

    @staticmethod
    def _normalize_text_tuple(value: Any) -> tuple[str, ...]:
        if value in (None, ""):
            return ()
        if isinstance(value, str):
            parts = [part.strip() for part in re.split(r"[,|;/]", value)]
            return tuple(part for part in parts if part)
        if isinstance(value, list | tuple):
            return tuple(str(item).strip() for item in value if str(item).strip())
        return (str(value).strip(),) if str(value).strip() else ()

    @staticmethod
    def _slugify(value: str) -> str:
        value = value.strip().lower()
        value = re.sub(r"[^a-z0-9]+", "-", value)
        return value.strip("-") or "canal"

    @staticmethod
    def _safe_raw(row: Mapping[str, Any]) -> dict[str, Any]:
        unsafe_tokens = (
            "url",
            "link",
            "player",
            "embed",
            "watch",
            "source",
            "stream",
            "iframe",
            "src",
            "href",
        )
        safe = {}
        for key, value in row.items():
            if any(token in str(key).lower() for token in unsafe_tokens):
                continue
            if isinstance(value, str | int | float | bool) or value is None:
                safe[key] = value
            elif isinstance(value, list):
                safe[key] = [
                    item
                    for item in value
                    if isinstance(item, str | int | float | bool) or item is None
                ]
        return safe

    @staticmethod
    def _normalize_base_url(base_url: str) -> str:
        base_url = base_url.strip().rstrip("/")
        if not base_url.startswith(("http://", "https://")):
            message = "SUPERFLIX_BASE_URL deve usar HTTP ou HTTPS."
            raise SuperFlixValidationError(message)
        return base_url

    @staticmethod
    def _validate_choice(value: str, allowed: frozenset[str], field_name: str) -> None:
        if value not in allowed:
            allowed_values = ", ".join(sorted(allowed))
            raise SuperFlixValidationError(
                f"{field_name} invalido. Valores permitidos: {allowed_values}."
            )

    @staticmethod
    def _validate_external_id(value: str | int, field_name: str) -> str:
        value = str(value).strip()
        if not value:
            raise SuperFlixValidationError(f"{field_name} nao pode ser vazio.")
        if "/" in value or "#" in value or "?" in value:
            raise SuperFlixValidationError(f"{field_name} contem caracteres invalidos.")
        return value

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise SuperFlixValidationError(f"{field_name} deve ser inteiro.") from exc
        if number < 1:
            raise SuperFlixValidationError(f"{field_name} deve ser maior que zero.")
        return number

    @staticmethod
    def _validate_hex_color(value: Any) -> str:
        color = str(value).strip().lstrip("#")
        if len(color) not in {3, 6}:
            raise SuperFlixValidationError("Cor do player deve ser hexadecimal.")
        if any(char not in "0123456789abcdefABCDEF" for char in color):
            raise SuperFlixValidationError("Cor do player deve ser hexadecimal.")
        return color.lower()

    @staticmethod
    def _normalize_year(value: Any) -> int | None:
        if value in (None, ""):
            return None
        try:
            return int(str(value)[:4])
        except ValueError:
            return None
