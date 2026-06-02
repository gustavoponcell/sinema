"""Catalogo app tests."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError
from django.utils import timezone

from biblioteca.models import Favorito
from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    CachePesquisa,
    Midia,
    ProviderMetadata,
    TipoIdentificador,
)
from catalogo.services.metadata_enrichment import VisibleMetadataEnricher
from catalogo.services.search_service import CatalogSearchService
from integracoes.dto import (
    SuperFlixChannelCategory,
    SuperFlixChannelItem,
    SuperFlixMediaItem,
    TmdbMetadata,
    TmdbMetadataResult,
)
from integracoes.exceptions import SuperFlixTimeoutError, TmdbTimeoutError


class FakeSuperFlixClient:
    def __init__(self, *args, **kwargs):
        pass

    def list_movies(self):
        return [
            SuperFlixMediaItem(
                external_id="550",
                media_type="filme",
                title="Clube da Luta",
                poster_url="https://img.test/fight.jpg",
                year=1999,
            )
        ]

    def list_series(self):
        return [
            SuperFlixMediaItem(
                external_id="1399",
                media_type="serie",
                title="Game of Thrones",
                year=2011,
            )
        ]

    def list_animes(self):
        return [
            SuperFlixMediaItem(
                external_id="1",
                media_type="anime",
                title="Anime Teste",
            )
        ]

    def list_doramas(self):
        return [
            SuperFlixMediaItem(
                external_id="2",
                media_type="dorama",
                title="Dorama Teste",
            )
        ]

    def search(self, query):
        if query == "vazio":
            return []
        return [
            SuperFlixMediaItem(
                external_id="10",
                media_type="filme",
                title="Resultado Teste",
            )
        ]

    def search_limited(self, query, limit):
        return self.search(query)[:limit]

    def build_movie_player_url(self, movie_id, options=None):
        return f"https://superflix.test/filme/{movie_id}"

    def build_series_player_url(self, tmdb_id, options=None):
        return f"https://superflix.test/serie/{tmdb_id}"


class FakeChannelsResult:
    def __init__(self, items, from_cache=False):
        self.items = items
        self.from_cache = from_cache


class FakeChannelCategoriesResult(FakeChannelsResult):
    pass


class FakeSuperFlixChannelsService:
    last_query = ""
    last_genre = ""

    def __init__(self, *args, **kwargs):
        pass

    def list_channels(self, query="", genre="", limit=None, force_refresh=False):
        self.__class__.last_query = query
        self.__class__.last_genre = genre
        items = [
            SuperFlixChannelItem(
                external_id=f"canal-{index}",
                slug=f"canal-{index}",
                title=f"Canal {index}",
                logo_url=f"https://img.test/canal-{index}.png",
                categories=("Esportes",) if index % 2 == 0 else ("Noticias",),
                genre="Esportes" if index % 2 == 0 else "Noticias",
                embed_url=f"https://superflix.test/canal/canal-{index}",
            )
            for index in range(45)
        ]
        if query:
            items = [item for item in items if query.lower() in item.title.lower()]
        if genre:
            items = [
                item
                for item in items
                if genre.lower() in {value.lower() for value in item.categories}
                or genre.lower() == item.genre.lower()
            ]
        return FakeChannelsResult(items)

    def list_channel_categories(self, force_refresh=False):
        return FakeChannelCategoriesResult(
            [
                SuperFlixChannelCategory("Esportes", "esportes"),
                SuperFlixChannelCategory("Noticias", "noticias"),
            ]
        )

    def get_stale_channel_categories(self):
        return []


class EmptySuperFlixChannelsService(FakeSuperFlixChannelsService):
    def list_channels(self, query="", genre="", limit=None, force_refresh=False):
        return FakeChannelsResult([])


class FailingSuperFlixChannelsService(FakeSuperFlixChannelsService):
    def list_channels(self, query="", genre="", limit=None, force_refresh=False):
        raise SuperFlixTimeoutError("timeout")


class CategoryFallbackChannelsClient:
    def list_channel_categories(self):
        return [
            SuperFlixChannelCategory("Noticias", "noticias"),
            SuperFlixChannelCategory("Series", "series"),
        ]

    def list_channels(self, query="", genre="", limit=None):
        if genre:
            return []
        return [
            SuperFlixChannelItem(
                external_id="noticias",
                slug="noticias",
                title="Canal Noticias",
                categories=("Notícias",),
                genre="Notícias",
                embed_url="https://superflix.test/canal/noticias",
            ),
            SuperFlixChannelItem(
                external_id="series",
                slug="series",
                title="Canal Series",
                categories=("Séries",),
                genre="Séries",
                embed_url="https://superflix.test/canal/series",
            ),
        ]


class FailingSuperFlixClient(FakeSuperFlixClient):
    def list_movies(self):
        raise SuperFlixTimeoutError("timeout")

    def list_series(self):
        raise SuperFlixTimeoutError("timeout")

    def list_animes(self):
        raise SuperFlixTimeoutError("timeout")

    def list_doramas(self):
        raise SuperFlixTimeoutError("timeout")

    def search(self, query):
        raise SuperFlixTimeoutError("timeout")


class ChannelsOnlySearchClient(FakeSuperFlixClient):
    def search_limited(self, query, limit):
        return [
            SuperFlixMediaItem(
                external_id="canal-1",
                media_type="channel",
                title="Canal Fora do Escopo",
            )
        ]


class IdOnlySuperFlixClient(FakeSuperFlixClient):
    def list_movies(self):
        return [SuperFlixMediaItem(str(100 + index), "filme") for index in range(30)]

    def list_series(self):
        return [SuperFlixMediaItem(str(200 + index), "serie") for index in range(30)]

    def list_animes(self):
        return [SuperFlixMediaItem(str(300 + index), "anime") for index in range(30)]

    def list_doramas(self):
        return [SuperFlixMediaItem(str(400 + index), "dorama") for index in range(30)]

    def search(self, query):
        return [SuperFlixMediaItem(str(500 + index), "filme") for index in range(30)]


class FakeTmdbClient:
    def enrich_midia(self, midia):
        midia.titulo = "Titulo TMDB"
        midia.poster_url = "https://img.test/tmdb.jpg"
        midia.backdrop_url = "https://img.test/backdrop.jpg"
        midia.sinopse = "Sinopse TMDB"
        midia.ano = 2024
        midia.save()
        return TmdbMetadataResult(
            available=True,
            metadata=TmdbMetadata(
                tmdb_id=midia.external_id,
                media_type=midia.tipo,
                title=midia.titulo,
                poster_url=midia.poster_url,
                backdrop_url=midia.backdrop_url,
                sinopse=midia.sinopse,
                year=midia.ano,
                genres=("Drama",),
            ),
        )


class UnavailableTmdbClient:
    is_available = False

    def __init__(self, *args, **kwargs):
        pass

    def enrich_midia(self, midia):
        return TmdbMetadataResult(
            available=False,
            reason="TMDB_API_TOKEN nao configurado.",
        )


class CountingTmdbClient:
    is_available = True
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    def enrich_midia(self, midia):
        self.calls.append((midia.tipo, midia.external_id))
        metadata = TmdbMetadata(
            tmdb_id=midia.external_id,
            media_type=midia.tipo,
            title=f"Titulo {midia.external_id}",
            poster_url=f"https://img.test/{midia.external_id}.jpg",
            backdrop_url="",
            sinopse=f"Sinopse {midia.external_id}",
            year=2024,
            genres=("Drama",),
        )
        midia.titulo = metadata.title
        midia.poster_url = metadata.poster_url
        midia.sinopse = metadata.sinopse
        midia.ano = metadata.year
        midia.metadata_atualizada_em = timezone.now()
        midia.save()
        CacheMetadata.objects.update_or_create(
            midia=midia,
            provider_metadata=ProviderMetadata.TMDB,
            defaults={
                "payload_json": {
                    "tmdb_id": metadata.tmdb_id,
                    "media_type": metadata.media_type,
                    "title": metadata.title,
                    "poster_url": metadata.poster_url,
                    "backdrop_url": metadata.backdrop_url,
                    "sinopse": metadata.sinopse,
                    "year": metadata.year,
                    "genres": list(metadata.genres),
                    "raw": {},
                },
                "expiracao": timezone.now() + timedelta(days=7),
            },
        )
        return TmdbMetadataResult(available=True, metadata=metadata)

    def metadata_from_cache(self, payload):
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

    def search_movies(self, query, limit=24):
        return []

    def search_tv(self, query, limit=24):
        return []


class FakeProviderBadge:
    def __init__(self, label, status_label="Disponivel"):
        self.label = label
        self.status_label = status_label


class FakeProviderBadgeService:
    def __init__(self, *args, **kwargs):
        pass

    def badges_for_media(self, **kwargs):
        return (
            FakeProviderBadge("SuperFlix"),
            FakeProviderBadge("BetterFlix", "Pode funcionar"),
        )


class RaisingTmdbClient(CountingTmdbClient):
    calls = []

    def enrich_midia(self, midia):
        self.calls.append((midia.tipo, midia.external_id))
        raise AssertionError("TMDB nao deveria ser chamado.")


class UnavailableRaisingTmdbClient(RaisingTmdbClient):
    is_available = False


class PartiallyFailingTmdbClient(CountingTmdbClient):
    calls = []

    def enrich_midia(self, midia):
        if midia.external_id == "2":
            self.calls.append((midia.tipo, midia.external_id))
            raise TmdbTimeoutError("timeout")
        return super().enrich_midia(midia)


class LockedTmdbClient(CountingTmdbClient):
    is_available = True
    calls = []

    def enrich_midia(self, midia):
        self.calls.append((midia.tipo, midia.external_id))
        raise OperationalError("database is locked")


@pytest.fixture
def mock_catalog_clients(monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", FakeSuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", UnavailableTmdbClient)


@pytest.mark.django_db
def test_midia_impede_referencia_duplicada():
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="550",
        id_type=TipoIdentificador.TMDB,
        titulo="Clube da Luta",
    )

    with pytest.raises(IntegrityError):
        Midia.objects.create(
            tipo="filme",
            provider="superflix",
            external_id="550",
            id_type=TipoIdentificador.TMDB,
            titulo="Duplicado",
        )


@pytest.mark.django_db
def test_midia_permite_mesmo_id_em_tipos_diferentes():
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="100",
        id_type=TipoIdentificador.TMDB,
    )
    serie = Midia.objects.create(
        tipo="serie",
        provider="superflix",
        external_id="100",
        id_type=TipoIdentificador.TMDB,
    )

    assert serie.pk is not None


@pytest.mark.django_db
def test_cache_metadata_impede_provider_repetido_por_midia():
    midia = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="200",
        id_type=TipoIdentificador.TMDB,
    )
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.SUPERFLIX,
        payload_json={"titulo": "Teste"},
        expiracao=timezone.now(),
    )

    with pytest.raises(ValidationError):
        CacheMetadata.objects.create(
            midia=midia,
            provider_metadata=ProviderMetadata.SUPERFLIX,
            payload_json={"titulo": "Teste 2"},
            expiracao=timezone.now(),
        )


@pytest.mark.django_db
def test_cache_metadata_rejeita_payload_null():
    midia = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="201",
        id_type=TipoIdentificador.TMDB,
    )
    cache = CacheMetadata(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json=None,
        expiracao=timezone.now(),
    )

    with pytest.raises(ValidationError):
        cache.full_clean()


@pytest.mark.django_db
def test_catalog_routes_return_success(client, mock_catalog_clients):
    routes = [
        "/",
        "/filmes/",
        "/series/",
        "/animes/",
        "/doramas/",
        "/buscar/?q=teste",
        "/midia/filme/550/",
    ]

    for route in routes:
        response = client.get(route)
        assert response.status_code == 200


@pytest.mark.django_db
def test_home_with_mocked_superflix_response(client, mock_catalog_clients):
    from catalogo.views import HOME_FEATURED_HERO

    response = client.get("/")
    content = response.content.decode()

    assert response.status_code == 200
    assert HOME_FEATURED_HERO["title"] in content
    assert HOME_FEATURED_HERO["subtitle"] in content
    assert "Especial do Sínema" in content
    assert "s-de-sao-paulo-poster.png" in content
    assert "Explorar catálogo" in content
    assert 'href="/filmes/"' in content
    assert "/midia/filme/s-de-sao-paulo/" not in content
    assert "Filmes disponiveis" in content
    assert "Clube da Luta" in content
    assert "Series disponiveis" in content
    assert "Game of Thrones" in content


@pytest.mark.django_db
def test_search_with_result(client, mock_catalog_clients):
    response = client.get("/buscar/?q=teste")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Resultado Teste" in content
    assert "Nenhum resultado encontrado" not in content


@pytest.mark.django_db
def test_search_without_result(client, mock_catalog_clients):
    response = client.get("/buscar/?q=vazio")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Nenhum resultado encontrado" in content


@pytest.mark.django_db
def test_detail_with_tmdb_metadata(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", FakeSuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", FakeTmdbClient)

    response = client.get("/midia/filme/550/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Titulo TMDB" in content
    assert "Sinopse TMDB" in content
    assert "Drama" in content
    assert Midia.objects.filter(external_id="550", tipo="filme").exists()


@pytest.mark.django_db
def test_detail_without_tmdb_metadata_uses_placeholder(client, mock_catalog_clients):
    response = client.get("/midia/filme/550/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Filme 550" in content
    assert "placeholder.svg" in content
    assert "TMDB_API_TOKEN nao configurado" not in content


@pytest.mark.django_db
def test_superflix_failure_shows_friendly_interface(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", FailingSuperFlixClient)

    response = client.get("/filmes/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Nao foi possivel carregar os titulos" in content
    assert "demorou mais que o esperado" in content
    assert "Tentar novamente" in content


@pytest.mark.django_db
def test_enrichment_without_tmdb_token_keeps_placeholder_flow():
    item = SuperFlixMediaItem("550", "filme")

    result = VisibleMetadataEnricher(
        tmdb_client=UnavailableRaisingTmdbClient()
    ).enrich([item])

    assert result.tmdb_available is False
    assert result.items[0].title == ""
    assert result.items[0].poster_url == ""
    assert Midia.objects.filter(external_id="550", tipo="filme").exists()


@pytest.mark.django_db
def test_enrichment_uses_valid_cache_without_tmdb_call():
    midia = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="551",
        id_type=TipoIdentificador.TMDB,
    )
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={
            "tmdb_id": "551",
            "media_type": "filme",
            "title": "Titulo em cache",
            "poster_url": "https://img.test/cache.jpg",
            "backdrop_url": "",
            "sinopse": "Sinopse em cache",
            "year": 1999,
            "genres": ["Drama"],
            "raw": {},
        },
        expiracao=timezone.now() + timedelta(days=1),
    )

    result = VisibleMetadataEnricher(
        tmdb_client=RaisingTmdbClient()
    ).enrich([SuperFlixMediaItem("551", "filme")])
    midia.refresh_from_db()

    assert result.items[0].title == "Titulo em cache"
    assert result.items[0].poster_url == "https://img.test/cache.jpg"
    assert midia.titulo == "Titulo em cache"


@pytest.mark.django_db
def test_enrichment_calls_tmdb_for_visible_item_with_token():
    fake_tmdb = CountingTmdbClient()
    fake_tmdb.calls = []

    result = VisibleMetadataEnricher(tmdb_client=fake_tmdb).enrich(
        [SuperFlixMediaItem("552", "filme")]
    )
    midia = Midia.objects.get(external_id="552", tipo="filme")

    assert fake_tmdb.calls == [("filme", "552")]
    assert result.items[0].title == "Titulo 552"
    assert midia.titulo == "Titulo 552"
    assert CacheMetadata.objects.filter(midia=midia).exists()


@pytest.mark.django_db
def test_enrichment_expired_cache_allows_update():
    midia = Midia.objects.create(
        tipo="serie",
        provider="superflix",
        external_id="553",
        id_type=TipoIdentificador.TMDB,
        metadata_atualizada_em=timezone.now() - timedelta(days=8),
    )
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={
            "tmdb_id": "553",
            "media_type": "serie",
            "title": "Titulo antigo",
            "poster_url": "",
            "backdrop_url": "",
            "sinopse": "",
            "year": 2020,
            "genres": [],
            "raw": {},
        },
        expiracao=timezone.now() - timedelta(minutes=1),
    )
    fake_tmdb = CountingTmdbClient()
    fake_tmdb.calls = []

    result = VisibleMetadataEnricher(tmdb_client=fake_tmdb).enrich(
        [SuperFlixMediaItem("553", "serie")]
    )
    midia.refresh_from_db()

    assert fake_tmdb.calls == [("serie", "553")]
    assert result.items[0].title == "Titulo 553"
    assert midia.titulo == "Titulo 553"


@pytest.mark.django_db
def test_enrichment_partial_failure_does_not_block_other_items():
    fake_tmdb = PartiallyFailingTmdbClient()
    fake_tmdb.calls = []

    result = VisibleMetadataEnricher(tmdb_client=fake_tmdb).enrich(
        [
            SuperFlixMediaItem("1", "filme"),
            SuperFlixMediaItem("2", "filme"),
            SuperFlixMediaItem("3", "filme"),
        ]
    )

    assert [item.title for item in result.items] == ["Titulo 1", "", "Titulo 3"]
    assert ("filme", "2") in fake_tmdb.calls


@pytest.mark.django_db
def test_enrichment_database_locked_keeps_catalog_available():
    fake_tmdb = LockedTmdbClient()
    fake_tmdb.calls = []

    result = VisibleMetadataEnricher(tmdb_client=fake_tmdb).enrich(
        [SuperFlixMediaItem("121787", "anime")]
    )

    assert fake_tmdb.calls == [("anime", "121787")]
    assert result.items[0].external_id == "121787"
    assert result.items[0].title == ""


@pytest.mark.django_db
def test_home_with_tmdb_enrichment_shows_real_titles(client, monkeypatch):
    from catalogo import views

    CountingTmdbClient.calls = []
    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", CountingTmdbClient)

    response = client.get("/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Titulo 100" in content
    assert "https://img.test/100.jpg" in content
    assert "Filme 100" not in content
    assert len(CountingTmdbClient.calls) == 4


@pytest.mark.django_db
def test_catalog_page_enriches_only_visible_limit(client, monkeypatch):
    from catalogo import views

    CountingTmdbClient.calls = []
    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", CountingTmdbClient)

    response = client.get("/filmes/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Titulo 100" in content
    assert "Titulo indisponivel" in content
    assert "ID 123" in content
    assert "Titulo 124" not in content
    assert len(CountingTmdbClient.calls) == 4


@pytest.mark.django_db
def test_catalog_page_two_shows_next_items_and_enriches_only_that_page(
    client,
    monkeypatch,
):
    from catalogo import views

    CountingTmdbClient.calls = []
    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", CountingTmdbClient)

    response = client.get("/filmes/?page=2")
    content = response.content.decode()

    assert response.status_code == 200
    assert "ID 100" not in content
    assert "Titulo 124" in content
    assert "ID 129" in content
    assert "Pagina 2 de 2" in content
    assert 'aria-label="Paginas"' in content
    assert 'aria-current="page"' in content
    assert len(CountingTmdbClient.calls) == 4
    assert CountingTmdbClient.calls[0] == ("filme", "124")
    assert "metadata/cards/" in content


@pytest.mark.django_db
def test_metadata_batch_enriches_cards_after_initial_limit(client, monkeypatch):
    from catalogo import views

    CountingTmdbClient.calls = []
    monkeypatch.setattr(views, "TmdbClient", CountingTmdbClient)

    response = client.get("/metadata/cards/?tipo=filme&ids=128,129")
    content = response.content.decode()

    assert response.status_code == 200
    assert 'hx-swap-oob="outerHTML"' in content
    assert "Titulo 128" in content
    assert "https://img.test/129.jpg" in content
    assert CountingTmdbClient.calls == [("filme", "128"), ("filme", "129")]


@pytest.mark.django_db
def test_search_enriches_only_visible_results(client, monkeypatch):
    from catalogo import views

    CountingTmdbClient.calls = []
    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", CountingTmdbClient)

    response = client.get("/buscar/?q=teste")
    content = response.content.decode()

    assert response.status_code == 200
    assert "ID 500" in content
    assert "ID 523" in content
    assert "Titulo 524" not in content
    assert len(CountingTmdbClient.calls) == 0


@pytest.mark.django_db
def test_search_cards_show_provider_badges(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", UnavailableTmdbClient)
    monkeypatch.setattr(views, "ProviderBadgeService", FakeProviderBadgeService)

    response = client.get("/buscar/?q=teste")
    content = response.content.decode()

    assert response.status_code == 200
    assert "SuperFlix" in content
    assert "BetterFlix" in content
    assert "Pode funcionar" in content


@pytest.mark.django_db
def test_search_page_two_preserves_query_and_limits_visible_results(
    client,
    monkeypatch,
):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", UnavailableTmdbClient)

    response = client.get("/buscar/?q=teste&page=2")
    content = response.content.decode()

    assert response.status_code == 200
    assert "ID 500" not in content
    assert "ID 524" in content
    assert "ID 529" in content
    assert "Pagina 2 de 2" in content
    assert "q=teste" in content
    assert "page=1" in content


@pytest.mark.django_db
def test_catalog_without_tmdb_token_shows_single_notice(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", IdOnlySuperFlixClient)
    monkeypatch.setattr(views, "TmdbClient", UnavailableTmdbClient)

    response = client.get("/filmes/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Configure o TMDB" not in content
    assert "ID 100" in content
    assert "placeholder.svg" in content


@pytest.mark.django_db
def test_common_catalog_interface_does_not_show_technical_terms(
    client,
    mock_catalog_clients,
):
    response = client.get("/")
    content = response.content.decode()

    assert response.status_code == 200
    for term in (
        "SuperFlixAPI",
        "TMDB",
        "cache local",
        "127.0.0.1",
        "localhost",
        "sandbox",
        "nolink_only",
        "postMessage",
    ):
        assert term not in content


@pytest.mark.django_db
def test_channels_page_returns_success_and_lists_channels(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixChannelsService", FakeSuperFlixChannelsService)

    response = client.get("/canais/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Canais ao vivo" in content
    assert "Canal 0" in content
    assert "Canal 39" in content
    assert "Canal 40" not in content
    assert "Pagina 1 de 2" in content
    assert "/assistir/canal/canal-0/" in content


@pytest.mark.django_db
def test_channels_search_and_genre_filter_are_passed_to_service(client, monkeypatch):
    from catalogo import views

    FakeSuperFlixChannelsService.last_query = ""
    FakeSuperFlixChannelsService.last_genre = ""
    monkeypatch.setattr(views, "SuperFlixChannelsService", FakeSuperFlixChannelsService)

    response = client.get("/canais/?q=Canal 2&genre=Esportes")
    content = response.content.decode()

    assert response.status_code == 200
    assert FakeSuperFlixChannelsService.last_query == "Canal 2"
    assert FakeSuperFlixChannelsService.last_genre == "Esportes"
    assert "Canal 2" in content
    assert "Canal 3" not in content


@pytest.mark.django_db
def test_channels_genre_variations_use_local_fallback(client, monkeypatch):
    from catalogo import views
    from integracoes.services.superflix_channels import SuperFlixChannelsService

    monkeypatch.setattr(
        views,
        "SuperFlixChannelsService",
        lambda: SuperFlixChannelsService(client=CategoryFallbackChannelsClient()),
    )

    response = client.get("/canais/?genre=noticias")
    accented_response = client.get("/canais/?genre=s%C3%A9ries")
    content = response.content.decode()
    accented_content = accented_response.content.decode()

    assert response.status_code == 200
    assert accented_response.status_code == 200
    assert "Canal Noticias" in content
    assert "Canal Series" not in content
    assert "Canal Series" in accented_content
    assert "Notícias" in content
    assert "Séries" in accented_content


@pytest.mark.django_db
def test_channels_category_route_sets_genre(client, monkeypatch):
    from catalogo import views

    FakeSuperFlixChannelsService.last_genre = ""
    monkeypatch.setattr(views, "SuperFlixChannelsService", FakeSuperFlixChannelsService)

    response = client.get("/canais/categoria/esportes/")

    assert response.status_code == 200
    assert FakeSuperFlixChannelsService.last_genre == "esportes"


@pytest.mark.django_db
def test_channels_pagination_preserves_query_params(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixChannelsService", FakeSuperFlixChannelsService)

    response = client.get("/canais/?page=2&q=Canal")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Pagina 2 de 2" in content
    assert "q=Canal" in content
    assert "page=1" in content


@pytest.mark.django_db
def test_channels_empty_state(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(
        views,
        "SuperFlixChannelsService",
        EmptySuperFlixChannelsService,
    )

    response = client.get("/canais/?q=inexistente")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Nenhum canal encontrado" in content


@pytest.mark.django_db
def test_channels_external_error_is_friendly(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(
        views,
        "SuperFlixChannelsService",
        FailingSuperFlixChannelsService,
    )

    response = client.get("/canais/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Nao foi possivel carregar os canais" in content
    assert "demorou mais que o esperado" in content
    assert "SuperFlixAPI" not in content
    assert "provider" not in content


class SearchTmdbClient:
    is_available = True
    movie_queries = []
    tv_queries = []
    detail_calls = []

    def search_movies(self, query, limit=24):
        self.movie_queries.append((query, limit))
        return [
            TmdbMetadata(
                tmdb_id="501624",
                media_type="filme",
                title="A Garota do Abrigo",
                poster_url="https://img.test/501624.jpg",
                year=2018,
            ),
            TmdbMetadata(
                tmdb_id="999999",
                media_type="filme",
                title="Indisponivel",
            ),
        ]

    def search_tv(self, query, limit=24):
        self.tv_queries.append((query, limit))
        return [
            TmdbMetadata(
                tmdb_id="121787",
                media_type="serie",
                title="Takt Op. Destiny",
                poster_url="https://img.test/121787.jpg",
                year=2021,
            )
        ]

    def enrich_midia(self, midia):
        self.detail_calls.append(midia.external_id)
        raise AssertionError("Busca nao deve consultar detalhes TMDB por card.")


@pytest.mark.django_db
def test_search_short_query_does_not_call_external_services():
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("a")

    assert outcome.items == []
    assert outcome.source == "empty"


@pytest.mark.django_db
def test_search_valid_cache_avoids_external_services():
    CachePesquisa.objects.create(
        cache_key="search:24:2bb80d537b1da3e38bd30361",
        termo="secret",
        estrategia="tmdb_intersection",
        payload_json=[
            {
                "external_id": "501624",
                "media_type": "filme",
                "title": "A Garota do Abrigo",
                "poster_url": "",
                "year": 2018,
                "raw": {},
            }
        ],
        expiracao=timezone.now() + timedelta(minutes=10),
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("secret")

    assert outcome.source == "search_cache"
    assert outcome.items[0].title == "A Garota do Abrigo"


@pytest.mark.django_db
def test_search_local_result_returns_without_remote_timeout():
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="259693",
        id_type=TipoIdentificador.TMDB,
        titulo="Invocacao do Mal 2",
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("invocacao")

    assert outcome.source == "local_cache"
    assert outcome.items[0].external_id == "259693"
    assert not outcome.warning


@pytest.mark.django_db
def test_search_local_encontra_titulo_com_acento_sem_rede():
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="259693",
        id_type=TipoIdentificador.TMDB,
        titulo="Invocação do Mal 2",
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("invocacao")

    assert outcome.source == "local_cache"
    assert outcome.items[0].external_id == "259693"


@pytest.mark.django_db
def test_search_local_encontra_alias_em_cache_metadata():
    midia = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="600",
        id_type=TipoIdentificador.TMDB,
        titulo="A Garota do Abrigo",
    )
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={
            "title": "A Garota do Abrigo",
            "poster_url": "",
            "year": 2018,
            "raw": {
                "original_title": "The Shelter Girl",
                "alternative_titles": {"titles": [{"title": "Shelter"}]},
            },
        },
        expiracao=timezone.now() + timedelta(days=7),
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("shelter")

    assert outcome.source == "local_cache"
    assert outcome.items[0].external_id == "600"


@pytest.mark.django_db
def test_search_local_prioriza_titulo_exato_e_inicio_sem_rede():
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="1",
        id_type=TipoIdentificador.TMDB,
        titulo="Uma Noite Takt",
    )
    Midia.objects.create(
        tipo="anime",
        provider="superflix",
        external_id="121787",
        id_type=TipoIdentificador.TMDB,
        titulo="Takt Op. Destiny",
    )
    Midia.objects.create(
        tipo="serie",
        provider="superflix",
        external_id="2",
        id_type=TipoIdentificador.TMDB,
        titulo="Takt",
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("takt")

    assert outcome.source == "local_cache"
    assert [item.external_id for item in outcome.items[:3]] == [
        "2",
        "121787",
        "1",
    ]


@pytest.mark.django_db
def test_search_local_ranking_considera_poster_provider_ano_e_biblioteca():
    ano_correto = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="10",
        id_type=TipoIdentificador.TMDB,
        titulo="Matrix",
        poster_url="https://img.test/matrix.jpg",
        ano=1999,
    )
    sem_bonus = Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="11",
        id_type=TipoIdentificador.TMDB,
        titulo="Matrix",
        poster_url="https://img.test/matrix-2.jpg",
        ano=2003,
    )
    Favorito.objects.create(midia=ano_correto)
    Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id="12",
        id_type=TipoIdentificador.TMDB,
        titulo="Matrix",
        ano=1999,
    )
    CacheCatalogo.objects.create(
        cache_key="pomfy:filmes",
        payload_json=["10"],
        expiracao=timezone.now() + timedelta(hours=1),
    )
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("matrix 1999")

    assert outcome.source == "local_cache"
    assert outcome.items[0].external_id == "10"
    assert outcome.items[0].raw["provider_count"] == 2
    assert sem_bonus.external_id in [item.external_id for item in outcome.items]


@pytest.mark.django_db
def test_search_tmdb_intersection_returns_only_superflix_available_items():
    now = timezone.now()
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[{"external_id": "501624", "media_type": "filme"}],
        expiracao=now + timedelta(minutes=30),
    )
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:anime",
        payload_json=[{"external_id": "121787", "media_type": "anime"}],
        expiracao=now + timedelta(minutes=30),
    )
    tmdb_client = SearchTmdbClient()
    service = CatalogSearchService(
        superflix_client=FailingSuperFlixClient(),
        tmdb_client=tmdb_client,
        limit=24,
    )

    outcome = service.search("takt")

    assert outcome.source == "tmdb_intersection"
    assert [(item.media_type, item.external_id) for item in outcome.items] == [
        ("anime", "121787"),
        ("filme", "501624"),
    ]
    assert tmdb_client.detail_calls == []
    assert CachePesquisa.objects.filter(termo="takt").exists()
    assert Midia.objects.filter(external_id="121787", tipo="anime").exists()


@pytest.mark.django_db
def test_search_superflix_fallback_ignora_channels_events_fora_do_catalogo():
    service = CatalogSearchService(
        superflix_client=ChannelsOnlySearchClient(),
        tmdb_client=UnavailableTmdbClient(),
        limit=24,
    )

    outcome = service.search("sportv")

    assert outcome.source == "remote_superflix"
    assert outcome.items == []
