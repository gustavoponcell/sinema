"""Contract tests for sanitized external provider fixtures."""

import json
import logging
from pathlib import Path

import httpx
import pytest
from django.test import override_settings

from catalogo.models import TipoMidia
from config.logging import RedactSecretsFilter
from integracoes.exceptions import (
    BetterFlixResponseError,
    BetterFlixTimeoutError,
    PomfyResponseError,
    PomfyTimeoutError,
    SuperFlixResponseError,
    SuperFlixTimeoutError,
    TmdbResponseError,
    TmdbTimeoutError,
)
from integracoes.services.betterflix_client import BetterFlixClient
from integracoes.services.pomfy_client import PomfyClient
from integracoes.services.superflix_client import SuperFlixClient
from integracoes.services.tmdb_client import TmdbClient

FIXTURES = Path(__file__).parent / "fixtures" / "providers"


def load_json(relative_path: str):
    return json.loads((FIXTURES / relative_path).read_text(encoding="utf-8"))


def load_text(relative_path: str) -> str:
    return (FIXTURES / relative_path).read_text(encoding="utf-8")


def mock_client(payload_by_path, *, timeout_paths=()):
    def handler(request):
        if request.url.path in timeout_paths:
            raise httpx.ReadTimeout("timeout", request=request)
        payload = payload_by_path.get(request.url.path)
        if payload is None:
            return httpx.Response(404, json={"error": "not found"}, request=request)
        if isinstance(payload, str):
            return httpx.Response(200, text=payload, request=request)
        return httpx.Response(200, json=payload, request=request)

    return httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://provider.test",
    )


def test_all_provider_fixtures_load():
    expected = [
        "superflix/catalog_filme_ids.json",
        "superflix/catalog_serie_ids.json",
        "superflix/channels_valid.json",
        "superflix/channels_categories.json",
        "pomfy/filmes_ids.json",
        "pomfy/series_ids.json",
        "betterflix/recents_movies.json",
        "betterflix/recents_series.json",
        "betterflix/player_sample.json",
        "tmdb/movie_details.json",
        "tmdb/tv_details.json",
        "tmdb/tv_season_details.json",
        "tmdb/search_movie.json",
        "tmdb/search_tv.json",
    ]

    for relative_path in expected:
        assert load_json(relative_path)
    assert "<html" in load_text("superflix/html_error.html").lower()
    assert "not valid json" in load_text("pomfy/invalid_json.txt")


def test_superflix_contract_catalog_channels_and_categories():
    client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client(
            {
                "/lista": load_json("superflix/catalog_filme_ids.json"),
            }
        ),
    )

    movies = client.list_movies()

    assert [item.external_id for item in movies] == ["501624", "491480", "480530"]
    assert all(item.media_type == TipoMidia.FILME for item in movies)

    channel_client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": load_json("superflix/channels_valid.json")}),
    )
    channels = channel_client.list_channels()

    assert [channel.external_id for channel in channels] == [
        "sportv",
        "noticias",
        "series",
        "variedades",
    ]
    assert channels[0].player_url == "https://superflixapi.best/canal/sportv"
    assert channels[0].categories == ("Esportes",)
    assert not channels[0].raw.get("embed_url")

    category_client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client(
            {"/lista": load_json("superflix/channels_categories.json")}
        ),
    )
    categories = category_client.list_channel_categories()

    assert "noticias" in [category.slug for category in categories]
    assert "series" in [category.slug for category in categories]
    assert "canais-aberto" in [category.slug for category in categories]


def test_superflix_contract_bad_payloads_and_timeout():
    html_client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": load_text("superflix/html_error.html")}),
    )
    with pytest.raises(SuperFlixResponseError):
        html_client.list_movies()

    invalid_client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": {"unexpected": []}}),
    )
    with pytest.raises(SuperFlixResponseError):
        invalid_client.list_movies()

    timeout_client = SuperFlixClient(
        base_url="https://provider.test",
        client=mock_client({}, timeout_paths={"/lista"}),
    )
    with pytest.raises(SuperFlixTimeoutError):
        timeout_client.list_movies()


def test_pomfy_contract_ids_empty_invalid_and_timeout():
    client = PomfyClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": load_json("pomfy/filmes_ids.json")}),
    )

    assert client.list_movie_ids() == {"550", "501624", "259693"}

    series_client = PomfyClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": load_json("pomfy/series_ids.json")}),
    )
    assert series_client.list_series_ids() == {"1399", "121787", "888"}

    empty_client = PomfyClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": {"ids": []}}),
    )
    assert empty_client.list_movie_ids() == set()

    invalid_client = PomfyClient(
        base_url="https://provider.test",
        client=mock_client({"/lista": load_text("pomfy/invalid_json.txt")}),
    )
    with pytest.raises(PomfyResponseError):
        invalid_client.list_movie_ids()

    timeout_client = PomfyClient(
        base_url="https://provider.test",
        client=mock_client({}, timeout_paths={"/lista"}),
    )
    with pytest.raises(PomfyTimeoutError):
        timeout_client.list_movie_ids()


@override_settings(
    BETTERFLIX_DEFAULT_SOURCE="source2",
    BETTERFLIX_B2B_KEY="secret-key",
    BETTERFLIX_APP_ID="secret-app",
)
def test_betterflix_contract_recents_urls_and_redaction():
    movie_client = BetterFlixClient(
        base_url="https://provider.test",
        client=mock_client(
            {"/api/recents/movies": load_json("betterflix/recents_movies.json")}
        ),
    )
    assert movie_client.list_recent_ids("movies") == {"550", "501624", "259693"}

    series_client = BetterFlixClient(
        base_url="https://provider.test",
        client=mock_client(
            {"/api/recents/series": load_json("betterflix/recents_series.json")}
        ),
    )
    assert series_client.list_recent_ids("series") == {"1399", "121787", "888"}

    missing_fields_client = BetterFlixClient(
        base_url="https://provider.test",
        client=mock_client({"/api/recents/movies": {"items": [{"title": "Sem ID"}]}}),
    )
    assert missing_fields_client.list_recent_ids("movies") == set()

    player_url = movie_client.build_movie_url("550")
    assert "type=movie" in player_url
    assert "source=source2" in player_url
    assert "key=secret-key" in player_url
    assert "app_id=secret-app" in player_url

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=player_url,
        args=(),
        exc_info=None,
    )
    RedactSecretsFilter().filter(record)
    assert "secret-key" not in record.getMessage()
    assert "secret-app" not in record.getMessage()
    assert "key=[redacted]" in record.getMessage()
    assert "app_id=[redacted]" in record.getMessage()


def test_betterflix_contract_bad_payload_and_timeout():
    invalid_client = BetterFlixClient(
        base_url="https://provider.test",
        client=mock_client({"/api/recents/movies": {"unexpected": []}}),
    )
    with pytest.raises(BetterFlixResponseError):
        invalid_client.list_recent_ids("movies")

    timeout_client = BetterFlixClient(
        base_url="https://provider.test",
        client=mock_client({}, timeout_paths={"/api/recents/movies"}),
    )
    with pytest.raises(BetterFlixTimeoutError):
        timeout_client.list_recent_ids("movies")


@override_settings(TMDB_API_TOKEN="token")
def test_tmdb_contract_details_season_search_and_missing_fields():
    client = TmdbClient(
        api_token="token",
        client=mock_client(
            {
                "/movie/550": load_json("tmdb/movie_details.json"),
                "/tv/1399": load_json("tmdb/tv_details.json"),
                "/tv/1399/season/1": load_json("tmdb/tv_season_details.json"),
                "/search/movie": load_json("tmdb/search_movie.json"),
                "/search/tv": load_json("tmdb/search_tv.json"),
                "/movie/1": {
                    "id": 1,
                    "title": "Sem imagens",
                    "release_date": "",
                    "overview": "",
                },
            }
        ),
    )

    movie = client.get_movie_details("550").metadata
    assert movie.title == "Clube da Luta"
    assert movie.poster_url.endswith("/w500/poster-movie.jpg")
    assert movie.backdrop_url.endswith("/w1280/backdrop-movie.jpg")
    assert movie.year == 1999

    tv = client.get_details("1399", TipoMidia.SERIE).metadata
    assert tv.title == "Serie Sanitizada"
    assert tv.media_type == TipoMidia.SERIE
    assert tv.genres == ("Sci-Fi & Fantasy",)

    season = client.get_season_details("1399", 1)
    assert season.available is True
    assert len(season.episodes) == 2
    assert season.episodes[0].still_url.endswith("/w300/still-1.jpg")
    assert season.episodes[1].overview == ""

    assert [item.external_id for item in client.search_movies("clube")] == ["550"]
    assert [item.external_id for item in client.search_tv("serie")] == ["1399"]

    missing = client.get_movie_details("1").metadata
    assert missing.poster_url == ""
    assert missing.backdrop_url == ""
    assert missing.sinopse == ""


@override_settings(TMDB_API_TOKEN="token")
def test_tmdb_contract_bad_payload_and_timeout():
    invalid_client = TmdbClient(
        api_token="token",
        client=mock_client({"/movie/550": []}),
    )
    with pytest.raises(TmdbResponseError):
        invalid_client.get_movie_details("550")

    timeout_client = TmdbClient(
        api_token="token",
        client=mock_client({}, timeout_paths={"/movie/550"}),
    )
    with pytest.raises(TmdbTimeoutError):
        timeout_client.get_movie_details("550")
