"""Integracoes app tests."""

import logging
from datetime import timedelta

import httpx
import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    CacheTemporada,
    Midia,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from catalogo.services.channel_categories import (
    category_matches,
    merge_channel_categories,
    slugify_channel_category,
)
from config.logging import RedactSecretsFilter
from integracoes.dto import SuperFlixChannelCategory, SuperFlixChannelItem
from integracoes.exceptions import (
    BetterFlixTimeoutError,
    PomfyTimeoutError,
    SuperFlixHTTPError,
    SuperFlixResponseError,
    SuperFlixTimeoutError,
    SuperFlixValidationError,
    TmdbHTTPError,
    TmdbTimeoutError,
)
from integracoes.services.betterflix_client import BetterFlixClient
from integracoes.services.pomfy_client import PomfyClient
from integracoes.services.superflix_catalog_service import SuperFlixCatalogService
from integracoes.services.superflix_channels import SuperFlixChannelsService
from integracoes.services.superflix_client import SuperFlixClient
from integracoes.services.tmdb_client import TmdbClient


def build_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(
        base_url="https://superflix.test",
        timeout=httpx.Timeout(5.0),
        transport=transport,
    )
    return SuperFlixClient(
        base_url="https://superflix.test",
        timeout=5.0,
        client=http_client,
    )


def build_pomfy_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(
        base_url="https://pomfy.test",
        timeout=httpx.Timeout(5.0),
        transport=transport,
    )
    return PomfyClient(
        base_url="https://pomfy.test",
        timeout=5.0,
        client=http_client,
    )


def build_betterflix_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(
        base_url="https://betterflix.test",
        timeout=httpx.Timeout(5.0),
        transport=transport,
    )
    return BetterFlixClient(
        base_url="https://betterflix.test",
        timeout=5.0,
        client=http_client,
    )


def json_response(payload, status_code=200):
    return httpx.Response(status_code, json=payload)


def build_tmdb_client(handler, api_token="token", cache_ttl_hours=24):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(
        base_url=TmdbClient.BASE_URL,
        timeout=httpx.Timeout(5.0),
        transport=transport,
    )
    return TmdbClient(
        api_token=api_token,
        language="pt-BR",
        region="BR",
        cache_ttl_hours=cache_ttl_hours,
        timeout=5.0,
        client=http_client,
    )


def criar_midia_tmdb(tipo=TipoMidia.FILME, external_id="550"):
    return Midia.objects.create(
        tipo=tipo,
        provider="superflix",
        external_id=external_id,
        id_type=TipoIdentificador.TMDB,
    )


def test_build_movie_player_url():
    client = SuperFlixClient(base_url="https://superflix.test")

    url = client.build_movie_player_url(550)

    assert url == "https://superflix.test/filme/550"


def test_build_episode_player_url():
    client = SuperFlixClient(base_url="https://superflix.test")

    url = client.build_episode_player_url(tmdb_id=1399, season=2, episode=9)

    assert url == "https://superflix.test/serie/1399/2/9"


def test_build_player_url_with_customization():
    client = SuperFlixClient(base_url="https://superflix.test")

    url = client.build_episode_player_url(
        tmdb_id=1399,
        season=1,
        episode=1,
        options={
            "noEpList": True,
            "color": "#F45D48",
            "noLink": True,
            "transparent": True,
        },
    )

    assert url == (
        "https://superflix.test/serie/1399/1/1"
        "#noEpList&color:f45d48&noLink&transparent"
    )


def test_build_player_url_rejects_invalid_customization():
    client = SuperFlixClient(base_url="https://superflix.test")

    with pytest.raises(SuperFlixValidationError):
        client.build_movie_player_url(550, options={"color": "not-a-color"})


def test_pomfy_list_ids_uses_documented_endpoint_and_normalizes():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["tipo"] == "filmes"
        assert request.url.params["formato"] == "json"
        return json_response({"lista": ["550", {"tmdb_id": 551}]})

    client = build_pomfy_client(handler)

    assert client.list_movie_ids() == {"550", "551"}


def test_pomfy_timeout_is_treated():
    def handler(_request):
        raise httpx.ReadTimeout("timeout")

    client = build_pomfy_client(handler)

    with pytest.raises(PomfyTimeoutError):
        client.list_series_ids()


def test_betterflix_recents_and_player_url_do_not_log_or_require_key(settings):
    settings.BETTERFLIX_DEFAULT_SOURCE = "server2"
    settings.BETTERFLIX_B2B_KEY = ""
    settings.BETTERFLIX_APP_ID = ""

    def handler(request):
        assert request.url.path == "/api/recents/movies"
        assert request.url.params["page"] == "1"
        assert request.url.params["limit"] == "100"
        return json_response({"results": [{"id": 550}, {"tmdb_id": "551"}]})

    client = build_betterflix_client(handler)

    assert client.list_recent_ids("movies") == {"550", "551"}
    assert client.build_movie_url("550") == (
        "https://betterflix.test/api/player?id=550&type=movie&source=server2"
    )


def test_betterflix_player_url_aplica_key_e_app_id_quando_configurados(settings):
    settings.BETTERFLIX_DEFAULT_SOURCE = ""
    settings.BETTERFLIX_B2B_KEY = "secret-key"
    settings.BETTERFLIX_APP_ID = "sinema-local"
    client = BetterFlixClient(base_url="https://betterflix.test")

    url = client.build_episode_url("1399", season=1, episode=2)

    assert url == (
        "https://betterflix.test/api/player?id=1399&type=tv&season=1"
        "&episode=2&key=secret-key&app_id=sinema-local"
    )


def test_betterflix_timeout_is_treated():
    def handler(_request):
        raise httpx.ConnectTimeout("timeout")

    client = build_betterflix_client(handler)

    with pytest.raises(BetterFlixTimeoutError):
        client.list_recent_ids("series")


def test_search_sends_encoded_query_and_returns_normalized_items():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "pesquisa"
        assert request.url.params["q"] == "cidade orbital"
        assert request.url.params["format"] == "json"
        return json_response(
            [
                {
                    "id": 10,
                    "titulo": "Cidade Orbital",
                    "poster": "https://img.test/poster.jpg",
                    "ano": "2025",
                    "tipo": "serie",
                }
            ]
        )

    client = build_client(handler)

    results = client.search(" cidade orbital ")

    assert len(results) == 1
    assert results[0].external_id == "10"
    assert results[0].media_type == "serie"
    assert results[0].title == "Cidade Orbital"
    assert results[0].year == 2025


def test_search_limited_uses_documented_limited_endpoint():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "busca"
        assert request.url.params["q"] == "cidade orbital"
        assert request.url.params["limit"] == "24"
        assert request.url.params["format"] == "json"
        return json_response([{"id": 10, "titulo": "Cidade Orbital"}])

    client = build_client(handler)

    results = client.search_limited("cidade orbital", limit=24)

    assert len(results) == 1
    assert results[0].external_id == "10"


def test_list_movies_uses_catalog_endpoint():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "filme"
        assert request.url.params["type"] == "tmdb"
        assert request.url.params["format"] == "json"
        return json_response([{"tmdb_id": "550", "title": "Clube da Luta"}])

    client = build_client(handler)

    results = client.list_movies()

    assert results[0].external_id == "550"
    assert results[0].media_type == "filme"


def test_list_movies_accepts_tmdb_id_list_payload():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "filme"
        assert request.url.params["type"] == "tmdb"
        assert request.url.params["format"] == "json"
        return json_response(["501624", "491480"])

    client = build_client(handler)

    results = client.list_movies()

    assert [item.external_id for item in results] == ["501624", "491480"]
    assert results[0].media_type == "filme"
    assert results[0].title == ""
    assert results[0].raw == {"id": "501624"}


def test_list_genres_when_available():
    def handler(request):
        assert request.url.params["category"] == "serie"
        assert request.url.params["type"] == "generos"
        return json_response([{"id": "drama", "nome": "Drama"}])

    client = build_client(handler)

    genres = client.list_genres("serie")

    assert genres[0].name == "Drama"
    assert genres[0].external_id == "drama"


def test_list_channels_uses_documented_endpoint_and_normalizes_fields():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "canais"
        assert request.url.params["q"] == "sportv"
        assert request.url.params["genre"] == "esportes"
        assert request.url.params["limit"] == "20"
        assert request.url.params["format"] == "json"
        return json_response(
            {
                "channels": [
                    {
                        "id": "sportv",
                        "name": "SporTV",
                        "logo": "/logos/sportv.png",
                        "category": "Esportes",
                        "embed_url": "/canal/sportv",
                        "stream_url": "https://stream.test/live.m3u8",
                    }
                ]
            }
        )

    client = build_client(handler)

    results = client.list_channels(query="sportv", genre="esportes", limit=20)

    assert len(results) == 1
    channel = results[0]
    assert channel.external_id == "sportv"
    assert channel.title == "SporTV"
    assert channel.logo_url == "https://superflix.test/logos/sportv.png"
    assert channel.categories == ("Esportes",)
    assert channel.embed_url == "https://superflix.test/canal/sportv"
    assert channel.player_url == channel.embed_url
    assert "stream_url" not in channel.raw


def test_list_channels_ignores_direct_stream_url_as_player():
    client = build_client(
        lambda request: json_response(
            [{"id": "x", "title": "Canal X", "url": "https://cdn.test/live.m3u8"}]
        )
    )

    results = client.list_channels(limit=1)

    assert results[0].player_url == ""


def test_list_channel_categories_normalizes_payload():
    def handler(request):
        assert request.url.path == "/lista"
        assert request.url.params["category"] == "channel_categories"
        assert request.url.params["format"] == "json"
        return json_response(
            {"categories": [{"slug": "noticias", "name": "Noticias"}, "Infantil"]}
        )

    client = build_client(handler)

    categories = client.list_channel_categories()

    assert [(item.slug, item.name) for item in categories] == [
        ("noticias", "Notícias"),
        ("infantil", "Infantil"),
    ]


def test_channel_category_normalization_handles_accents_plural_and_slugs():
    assert category_matches("Notícias", "Noticias")
    assert category_matches("Séries", "Series")
    assert category_matches("Inglês", "Ingles")
    assert category_matches("Casa do Patrão", "Casa do patrao")
    assert category_matches("Canais aberto", "Canais Abertos")
    assert slugify_channel_category("24 horas") == "24-horas"


@pytest.mark.django_db
@override_settings(
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto", "adult", "xxx"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto", "adult", "xxx", "porn", "sex"],
)
def test_superflix_channels_merge_endpoint_and_channel_categories():
    def handler(request):
        category = request.url.params["category"]
        if category == "channel_categories":
            return json_response(
                {
                    "categories": [
                        {"name": "Noticias", "slug": "noticias"},
                        {"name": "Adulto", "slug": "adulto"},
                    ]
                }
            )
        return json_response(
            {
                "channels": [
                    {
                        "id": "series",
                        "name": "Series TV",
                        "category": "Séries",
                        "embed_url": "https://superflix.test/canal/series",
                    },
                    {
                        "id": "ingles",
                        "name": "Ingles TV",
                        "category": "Ingles",
                        "embed_url": "https://superflix.test/canal/ingles",
                    },
                    {
                        "id": "adulto-1",
                        "name": "Canal Adulto",
                        "category": "Adulto",
                        "embed_url": "https://superflix.test/canal/adulto-1",
                    },
                ]
            }
        )

    service = SuperFlixChannelsService(client=build_client(handler))

    categories = service.list_channel_categories(force_refresh=True).items

    assert [category.name for category in categories] == [
        "Séries",
        "Notícias",
        "Inglês",
    ]
    assert [category.slug for category in categories] == [
        "series",
        "noticias",
        "ingles",
    ]


def test_merge_channel_categories_keeps_expected_labels_and_removes_duplicates():
    endpoint = [
        SuperFlixChannelCategory("Noticias", "noticias"),
        SuperFlixChannelCategory("Canais Abertos", "canais-abertos"),
    ]
    channels = [
        SuperFlixChannelItem("1", "Canal 1", categories=("Notícias",)),
        SuperFlixChannelItem("2", "Canal 2", categories=("Canais aberto",)),
        SuperFlixChannelItem("3", "Canal 3", categories=("Casa do patrao",)),
    ]

    merged = merge_channel_categories(endpoint, channels)

    assert [(category.slug, category.name) for category in merged] == [
        ("canais-aberto", "Canais aberto"),
        ("noticias", "Notícias"),
        ("casa-do-patrao", "Casa do patrão"),
    ]


@pytest.mark.django_db
@override_settings(
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto", "adult", "xxx", "porn", "erotico"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto", "adult", "xxx", "porn", "sex", "playboy"],
)
def test_superflix_channels_normal_categories_are_not_blocked():
    service = SuperFlixChannelsService(
        client=build_client(lambda request: json_response({}))
    )
    normal_categories = [
        "24 horas",
        "Animes",
        "Canais aberto",
        "Casa do patrão",
        "Filmes",
        "Globo",
        "Infantil",
        "Inglês",
        "Notícias",
        "Reality",
        "Séries",
        "Variedades",
    ]

    assert not any(
        service._contains_blocked_term(
            category,
            [
                *settings.CHANNELS_BLOCKED_CATEGORIES,
                *settings.CHANNELS_BLOCKED_KEYWORDS,
            ],
        )
        for category in normal_categories
    )


@pytest.mark.django_db
def test_superflix_channels_genre_fallback_filters_general_cache_locally():
    general_limit = 20
    service = SuperFlixChannelsService(
        client=build_client(lambda request: json_response({}))
    )
    CacheCatalogo.objects.create(
        cache_key=service._channels_cache_key(query="", genre="", limit=general_limit),
        payload_json=[
            {
                "external_id": "noticias",
                "slug": "noticias",
                "title": "Canal Notícias",
                "logo_url": "",
                "categories": ["Notícias"],
                "genre": "Notícias",
                "description": "",
                "watch_url": "",
                "embed_url": "https://superflix.test/canal/noticias",
                "source_url": "",
                "provider": "superflix",
                "media_type": "canal",
                "raw": {},
            },
            {
                "external_id": "series",
                "slug": "series",
                "title": "Canal Séries",
                "logo_url": "",
                "categories": ["Séries"],
                "genre": "Séries",
                "description": "",
                "watch_url": "",
                "embed_url": "https://superflix.test/canal/series",
                "source_url": "",
                "provider": "superflix",
                "media_type": "canal",
                "raw": {},
            },
        ],
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        if request.url.params.get("genre"):
            raise httpx.ReadTimeout("timeout", request=request)
        raise AssertionError("A lista geral deve vir do cache local.")

    service = SuperFlixChannelsService(client=build_client(handler))

    by_slug = service.list_channels(genre="noticias", limit=general_limit).items
    by_accent = service.list_channels(genre="séries", limit=general_limit).items

    assert [channel.external_id for channel in by_slug] == ["noticias"]
    assert [channel.external_id for channel in by_accent] == ["series"]


def test_timeout_error_is_mapped():
    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    client = build_client(handler)

    with pytest.raises(SuperFlixTimeoutError):
        client.list_movies()


def test_http_error_is_mapped():
    def handler(request):
        return httpx.Response(503, request=request, text="unavailable")

    client = build_client(handler)

    with pytest.raises(SuperFlixHTTPError):
        client.list_movies()


def test_invalid_json_is_mapped():
    def handler(request):
        return httpx.Response(200, request=request, content=b"not-json")

    client = build_client(handler)

    with pytest.raises(SuperFlixResponseError):
        client.list_movies()


def test_channels_invalid_json_is_mapped():
    client = build_client(
        lambda request: httpx.Response(200, request=request, text="x")
    )

    with pytest.raises(SuperFlixResponseError):
        client.list_channels()


def test_unexpected_json_shape_is_mapped():
    client = build_client(lambda request: json_response({"items": "not-a-list"}))

    with pytest.raises(SuperFlixResponseError):
        client.list_movies()


def test_episode_url_rejects_invalid_parameters():
    client = SuperFlixClient(base_url="https://superflix.test")

    with pytest.raises(SuperFlixValidationError):
        client.build_episode_player_url(tmdb_id="12/34", season=1, episode=1)

    with pytest.raises(SuperFlixValidationError):
        client.build_episode_player_url(tmdb_id=1234, season=0, episode=1)


def test_tmdb_without_token_returns_unavailable_without_request():
    def handler(request):
        raise AssertionError("TMDB nao deveria ser chamado sem token.")

    client = build_tmdb_client(handler, api_token="")

    result = client.get_movie_details(550)

    assert result.available is False
    assert result.metadata is None
    assert "TMDB_API_TOKEN" in result.reason


def test_tmdb_valid_movie_metadata():
    def handler(request):
        assert request.url.path == "/3/movie/550"
        assert request.url.params["language"] == "pt-BR"
        assert request.url.params["region"] == "BR"
        assert request.headers["authorization"] == "Bearer token"
        return json_response(
            {
                "id": 550,
                "title": "Clube da Luta",
                "overview": "Um trabalhador conhece Tyler Durden.",
                "release_date": "1999-10-15",
                "poster_path": "/poster.jpg",
                "backdrop_path": "/backdrop.jpg",
                "genres": [{"id": 18, "name": "Drama"}],
            }
        )

    client = build_tmdb_client(handler)

    result = client.get_movie_details(550)

    assert result.available is True
    assert result.metadata is not None
    assert result.metadata.title == "Clube da Luta"
    assert result.metadata.poster_url == "https://image.tmdb.org/t/p/w500/poster.jpg"
    assert result.metadata.backdrop_url.endswith("/w1280/backdrop.jpg")
    assert result.metadata.year == 1999
    assert result.metadata.genres == ("Drama",)


def test_tmdb_valid_series_metadata():
    def handler(request):
        assert request.url.path == "/3/tv/1399"
        return json_response(
            {
                "id": 1399,
                "name": "Game of Thrones",
                "overview": "",
                "first_air_date": "2011-04-17",
                "poster_path": None,
                "backdrop_path": "/got.jpg",
                "genres": [{"id": 10765, "name": "Sci-Fi & Fantasy"}],
            }
        )

    client = build_tmdb_client(handler)

    result = client.get_series_details(1399)

    assert result.available is True
    assert result.metadata is not None
    assert result.metadata.title == "Game of Thrones"
    assert result.metadata.poster_url == ""
    assert result.metadata.display_sinopse == "Sinopse nao disponivel."
    assert result.metadata.year == 2011
    assert result.metadata.genres == ("Sci-Fi & Fantasy",)


def test_tmdb_season_details_normalizes_episodes():
    def handler(request):
        assert request.url.path == "/3/tv/1399/season/2"
        assert request.url.params["language"] == "pt-BR"
        return json_response(
            {
                "id": 3627,
                "season_number": 2,
                "episodes": [
                    {
                        "episode_number": 1,
                        "season_number": 2,
                        "name": "O Norte se lembra",
                        "overview": "Tyrion chega a Porto Real.",
                        "still_path": "/still.jpg",
                        "air_date": "2012-04-01",
                        "runtime": 53,
                    }
                ],
            }
        )

    client = build_tmdb_client(handler)

    result = client.get_season_details(1399, 2)

    assert result.available is True
    assert result.series_id == "1399"
    assert result.season_number == 2
    assert len(result.episodes) == 1
    episode = result.episodes[0]
    assert episode.episode_number == 1
    assert episode.name == "O Norte se lembra"
    assert episode.still_url.endswith("/w300/still.jpg")
    assert episode.runtime == 53


@pytest.mark.django_db
def test_tmdb_season_cache_valid_avoids_new_request():
    midia = criar_midia_tmdb(TipoMidia.SERIE, "1399")
    CacheTemporada.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        temporada=2,
        idioma="pt-BR",
        payload_json={
            "series_id": "1399",
            "season_number": 2,
            "episodes": [
                {
                    "episode_number": 1,
                    "season_number": 2,
                    "name": "Cache",
                    "overview": "",
                    "still_url": "",
                    "air_date": "",
                    "runtime": None,
                    "raw": {},
                }
            ],
        },
        expiracao=timezone.now() + timedelta(hours=1),
    )

    def handler(request):
        raise AssertionError("Cache valido deveria evitar chamada TMDB.")

    client = build_tmdb_client(handler)

    result = client.get_cached_season_details(midia, 2)

    assert result.available is True
    assert result.from_cache is True
    assert result.episodes[0].name == "Cache"


@pytest.mark.django_db
def test_tmdb_season_cache_expired_allows_refresh():
    midia = criar_midia_tmdb(TipoMidia.SERIE, "1399")
    CacheTemporada.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        temporada=2,
        idioma="pt-BR",
        payload_json={"series_id": "1399", "season_number": 2, "episodes": []},
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        assert request.url.path == "/3/tv/1399/season/2"
        return json_response(
            {
                "season_number": 2,
                "episodes": [
                    {
                        "episode_number": 1,
                        "season_number": 2,
                        "name": "Atualizado",
                    }
                ],
            }
        )

    client = build_tmdb_client(handler)

    result = client.get_cached_season_details(midia, 2)
    cache = CacheTemporada.objects.get(midia=midia, temporada=2, idioma="pt-BR")

    assert result.available is True
    assert result.from_cache is False
    assert result.episodes[0].name == "Atualizado"
    assert cache.payload_json["episodes"][0]["name"] == "Atualizado"


def test_tmdb_search_movies_normalizes_results_without_details_call():
    def handler(request):
        assert request.url.path == "/3/search/movie"
        assert request.url.params["query"] == "garota abrigo"
        return json_response(
            {
                "results": [
                    {
                        "id": 501624,
                        "title": "A Garota do Abrigo",
                        "overview": "Sinopse curta.",
                        "release_date": "2018-01-12",
                        "poster_path": "/poster.jpg",
                        "backdrop_path": "/backdrop.jpg",
                    }
                ]
            }
        )

    client = build_tmdb_client(handler)

    results = client.search_movies("garota abrigo")

    assert len(results) == 1
    assert results[0].external_id == "501624"
    assert results[0].title == "A Garota do Abrigo"
    assert results[0].poster_url.endswith("/w500/poster.jpg")


def test_tmdb_search_tv_normalizes_results():
    def handler(request):
        assert request.url.path == "/3/search/tv"
        return json_response(
            {
                "results": [
                    {
                        "id": 121787,
                        "name": "Takt Op. Destiny",
                        "overview": "",
                        "first_air_date": "2021-10-06",
                    }
                ]
            }
        )

    client = build_tmdb_client(handler)

    results = client.search_tv("takt")

    assert len(results) == 1
    assert results[0].external_id == "121787"
    assert results[0].media_type == TipoMidia.SERIE
    assert results[0].year == 2021


@pytest.mark.parametrize("media_type", [TipoMidia.ANIME, TipoMidia.DORAMA])
def test_tmdb_anime_and_dorama_use_tv_endpoint(media_type):
    def handler(request):
        assert request.url.path == "/3/tv/94693"
        return json_response(
            {
                "id": 94693,
                "name": "Titulo TV",
                "overview": "Sinopse TV",
                "first_air_date": "2020-01-01",
                "poster_path": "/tv.jpg",
                "backdrop_path": None,
                "genres": [],
            }
        )

    client = build_tmdb_client(handler)

    result = client.get_details(94693, media_type)

    assert result.available is True
    assert result.metadata is not None
    assert result.metadata.tipo == media_type
    assert result.metadata.external_id == "94693"
    assert result.metadata.provider_metadata == "tmdb"


def test_tmdb_401_is_mapped():
    def handler(request):
        return httpx.Response(401, request=request, json={"status_code": 7})

    client = build_tmdb_client(handler)

    with pytest.raises(TmdbHTTPError) as exc_info:
        client.get_movie_details(550)

    assert exc_info.value.status_code == 401


def test_tmdb_404_is_mapped():
    def handler(request):
        return httpx.Response(404, request=request, json={"status_code": 34})

    client = build_tmdb_client(handler)

    with pytest.raises(TmdbHTTPError) as exc_info:
        client.get_movie_details(999999)

    assert exc_info.value.status_code == 404


def test_tmdb_timeout_is_mapped():
    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    client = build_tmdb_client(handler)

    with pytest.raises(TmdbTimeoutError):
        client.get_movie_details(550)


@pytest.mark.django_db
def test_tmdb_valid_cache_avoids_new_request():
    midia = criar_midia_tmdb()
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={
            "tmdb_id": "550",
            "media_type": "filme",
            "title": "Titulo em cache",
            "poster_url": "https://img.test/cache.jpg",
            "backdrop_url": "",
            "sinopse": "Sinopse em cache",
            "year": 1999,
            "genres": ["Drama"],
            "raw": {"id": 550},
        },
        expiracao=timezone.now() + timedelta(hours=1),
    )

    def handler(request):
        raise AssertionError("Cache valido deveria evitar chamada TMDB.")

    client = build_tmdb_client(handler)

    result = client.enrich_midia(midia)
    midia.refresh_from_db()

    assert result.available is True
    assert result.from_cache is True
    assert midia.titulo == "Titulo em cache"
    assert midia.poster_url == "https://img.test/cache.jpg"


@pytest.mark.django_db
def test_tmdb_expired_cache_allows_refresh():
    midia = criar_midia_tmdb(TipoMidia.SERIE, "1399")
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={
            "tmdb_id": "1399",
            "media_type": "serie",
            "title": "Titulo antigo",
            "poster_url": "",
            "backdrop_url": "",
            "sinopse": "",
            "year": 2010,
            "genres": [],
            "raw": {},
        },
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        assert request.url.path == "/3/tv/1399"
        return json_response(
            {
                "id": 1399,
                "name": "Titulo atualizado",
                "overview": "Nova sinopse",
                "first_air_date": "2011-04-17",
                "poster_path": "/serie.jpg",
                "backdrop_path": None,
                "genres": [],
            }
        )

    client = build_tmdb_client(handler)

    result = client.enrich_midia(midia)
    midia.refresh_from_db()
    cache = CacheMetadata.objects.get(midia=midia, provider_metadata="tmdb")

    assert result.available is True
    assert result.from_cache is False
    assert midia.titulo == "Titulo atualizado"
    assert midia.sinopse == "Nova sinopse"
    assert cache.payload_json["title"] == "Titulo atualizado"
    assert cache.expiracao > timezone.now()


@pytest.mark.django_db
def test_superflix_catalog_cache_valid_avoids_new_request():
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[
            {
                "external_id": "550",
                "media_type": "filme",
                "title": "Titulo em cache",
                "poster_url": "",
                "year": 1999,
                "raw": {},
            }
        ],
        expiracao=timezone.now() + timedelta(minutes=10),
    )

    def handler(request):
        raise AssertionError("Cache valido deveria evitar SuperFlix.")

    service = SuperFlixCatalogService(client=build_client(handler))

    items, from_cache = service.list_movies()

    assert from_cache is True
    assert items[0].title == "Titulo em cache"


@pytest.mark.django_db
def test_superflix_catalog_cache_expired_uses_stale_without_request():
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[
            {
                "external_id": "550",
                "media_type": "filme",
                "title": "Catalogo salvo",
                "poster_url": "",
                "year": 1999,
                "raw": {},
            }
        ],
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        raise AssertionError("Cache expirado nao vazio deve responder primeiro.")

    service = SuperFlixCatalogService(client=build_client(handler))

    items, from_cache = service.list_movies()

    assert from_cache is True
    assert items[0].title == "Catalogo salvo"


@pytest.mark.django_db
def test_superflix_catalog_force_refresh_updates_expired_cache():
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[],
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        return json_response([{"id": "551", "title": "Novo catalogo"}])

    service = SuperFlixCatalogService(client=build_client(handler))

    items, from_cache = service.list_movies(force_refresh=True)

    cache = CacheCatalogo.objects.get(cache_key="superflix:catalog:filme")
    assert from_cache is False
    assert items[0].external_id == "551"
    assert cache.payload_json[0]["title"] == "Novo catalogo"
    assert cache.expiracao > timezone.now()


@pytest.mark.django_db
def test_superflix_channels_cache_valid_avoids_new_request():
    CacheCatalogo.objects.create(
        cache_key="superflix:channels:list:9d608acac03a725b0b12e8dc",
        payload_json=[
            {
                "external_id": "sportv",
                "slug": "sportv",
                "title": "SporTV",
                "logo_url": "",
                "categories": ["Esportes"],
                "genre": "Esportes",
                "description": "",
                "watch_url": "",
                "embed_url": "https://superflix.test/canal/sportv",
                "source_url": "",
                "provider": "superflix",
                "media_type": "canal",
                "raw": {},
            }
        ],
        expiracao=timezone.now() + timedelta(minutes=10),
    )

    def handler(request):
        raise AssertionError("Cache valido deveria evitar chamada externa.")

    service = SuperFlixChannelsService(client=build_client(handler))

    result = service.list_channels(query="", genre="", limit=20)

    assert result.from_cache is True
    assert result.items[0].title == "SporTV"


@pytest.mark.django_db
def test_superflix_channels_expired_cache_is_fallback_on_timeout():
    CacheCatalogo.objects.create(
        cache_key="superflix:channels:list:9d608acac03a725b0b12e8dc",
        payload_json=[
            {
                "external_id": "sportv",
                "slug": "sportv",
                "title": "SporTV salvo",
                "logo_url": "",
                "categories": ["Esportes"],
                "genre": "Esportes",
                "description": "",
                "watch_url": "",
                "embed_url": "https://superflix.test/canal/sportv",
                "source_url": "",
                "provider": "superflix",
                "media_type": "canal",
                "raw": {},
            }
        ],
        expiracao=timezone.now() - timedelta(minutes=1),
    )

    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    service = SuperFlixChannelsService(client=build_client(handler))

    result = service.list_channels(query="", genre="", limit=20)

    assert result.from_cache is True
    assert result.items[0].title == "SporTV salvo"


@pytest.mark.django_db
@override_settings(
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto", "adult", "xxx"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto", "adult", "xxx", "porn", "sex"],
)
def test_superflix_channels_remove_categorias_e_canais_adultos():
    def handler(request):
        category = request.url.params["category"]
        if category == "channel_categories":
            return json_response(
                {
                    "categories": [
                        {"name": "Adulto", "slug": "adulto"},
                        {"name": "Noticias", "slug": "noticias"},
                    ]
                }
            )
        return json_response(
            {
                "channels": [
                    {
                        "id": "adulto-1",
                        "name": "Canal Adulto",
                        "category": "Adulto",
                        "embed_url": "https://superflix.test/canal/adulto-1",
                    },
                    {
                        "id": "noticias",
                        "name": "Canal Noticias",
                        "category": "Noticias",
                        "embed_url": "https://superflix.test/canal/noticias",
                    },
                ]
            }
        )

    service = SuperFlixChannelsService(client=build_client(handler))

    categories = service.list_channel_categories().items
    channels = service.list_channels(limit=20).items

    assert [category.slug for category in categories] == ["noticias"]
    assert [channel.external_id for channel in channels] == ["noticias"]


@pytest.mark.django_db
@override_settings(
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto", "xxx", "porn", "sex"],
)
def test_superflix_channels_busca_e_rota_direta_nao_encontram_adulto():
    def handler(request):
        return json_response(
            {
                "channels": [
                    {
                        "id": "adulto-1",
                        "name": "Canal Normal",
                        "description": "conteudo adulto",
                        "category": "Variedades",
                        "embed_url": "https://superflix.test/canal/adulto-1",
                    },
                    {
                        "id": "globo",
                        "name": "Globo",
                        "category": "Noticias",
                        "embed_url": "https://superflix.test/canal/globo",
                    },
                ]
            }
        )

    service = SuperFlixChannelsService(client=build_client(handler))

    assert service.search_channels("adulto", limit=20).items == []
    assert service.find_channel("adulto-1") is None
    assert service.find_channel("globo").title == "Globo"


@pytest.mark.django_db
@override_settings(CHANNELS_BLOCK_ADULT_CONTENT=False)
def test_superflix_channels_filtro_adulto_pode_ser_desativado():
    def handler(request):
        return json_response(
            {
                "channels": [
                    {
                        "id": "adulto-1",
                        "name": "Canal Adulto",
                        "category": "Adulto",
                        "embed_url": "https://superflix.test/canal/adulto-1",
                    }
                ]
            }
        )

    service = SuperFlixChannelsService(client=build_client(handler))

    assert service.list_channels(limit=20).items[0].external_id == "adulto-1"


@override_settings(TMDB_API_TOKEN="token-secreto")
def test_logging_filter_redacts_tokens():
    record = logging.LogRecord(
        name="integracoes.tests",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Falha com Bearer token-secreto e api_token=token-secreto",
        args=(),
        exc_info=None,
    )

    RedactSecretsFilter().filter(record)

    message = record.getMessage()
    assert "token-secreto" not in message
    assert "[redacted]" in message
