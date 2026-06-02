from datetime import timedelta

import pytest
from django.http import HttpResponse
from django.test import Client, override_settings
from django.urls import include, path
from django.utils import timezone

from catalogo.models import (
    CacheCatalogo,
    Midia,
    ProviderCatalogo,
    TipoIdentificador,
    TipoMidia,
)
from integracoes.dto import SuperFlixMediaItem
from player.models import HistoricoReproducao, ProgressoSerie


def broken_view(request):
    raise RuntimeError("falha intencional")


def ok_view(request):
    return HttpResponse("ok")


urlpatterns = [
    path("erro-500/", broken_view),
    path("ok/", ok_view),
    path("", include("catalogo.urls")),
]


class FakeSuperFlixClient:
    def list_movies(self):
        return [SuperFlixMediaItem("1", "filme", "Filme Teste")]

    def list_series(self):
        return []

    def list_animes(self):
        return []

    def list_doramas(self):
        return []


@pytest.mark.django_db
def test_home_page(client, monkeypatch):
    from catalogo import views

    monkeypatch.setattr(views, "SuperFlixClient", FakeSuperFlixClient)

    response = client.get("/")

    assert response.status_code == 200
    assert "Sínema" in response.content.decode()
    assert "Escolha o que assistir" in response.content.decode()


@override_settings(DEBUG=False, ROOT_URLCONF=__name__, ALLOWED_HOSTS=["testserver"])
def test_404_estilizado(client):
    response = client.get("/nao-existe/")

    assert response.status_code == 404
    assert "Pagina nao encontrada" in response.content.decode()


@override_settings(DEBUG=False, ROOT_URLCONF=__name__, ALLOWED_HOSTS=["testserver"])
def test_500_estilizado(client):
    client.raise_request_exception = False

    response = client.get("/erro-500/")

    assert response.status_code == 500
    assert "Erro interno" in response.content.decode()


@override_settings(DEBUG=False)
def test_debug_routes_return_404_when_debug_false(client):
    response = client.get("/debug/sinema/")

    assert response.status_code == 404


@pytest.mark.django_db
@override_settings(DEBUG=True, TMDB_API_TOKEN="")
def test_debug_dashboard_returns_200_when_debug_true(client):
    response = client.get("/debug/sinema/")

    assert response.status_code == 200
    assert "Painel de diagnostico" in response.content.decode()


@pytest.mark.django_db
@override_settings(
    DEBUG=True,
    TMDB_API_TOKEN="token-super-secreto",
    BETTERFLIX_B2B_KEY="betterflix-key-secreta",
    BETTERFLIX_APP_ID="app-id-secreto",
)
def test_debug_dashboard_nao_expoe_tokens(client):
    response = client.get("/debug/sinema/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "token-super-secreto" not in content
    assert "betterflix-key-secreta" not in content
    assert "app-id-secreto" not in content


@pytest.mark.django_db
@override_settings(DEBUG=True, POMFY_ENABLED=False, BETTERFLIX_ENABLED=False)
def test_debug_provider_nao_grava_historico_ou_progresso(client):
    Midia.objects.create(
        tipo=TipoMidia.ANIME,
        provider=ProviderCatalogo.SUPERFLIX,
        external_id="121787",
        id_type=TipoIdentificador.TMDB,
    )

    response = client.get("/debug/sinema/providers/anime/121787/1/1/")

    assert response.status_code == 200
    assert HistoricoReproducao.objects.count() == 0
    assert ProgressoSerie.objects.count() == 0


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_debug_cache_clear_exige_post_e_csrf():
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[],
        expiracao=timezone.now() + timedelta(hours=1),
    )
    csrf_client = Client(enforce_csrf_checks=True)

    get_response = csrf_client.get("/debug/sinema/cache/limpar/")
    post_without_csrf = csrf_client.post(
        "/debug/sinema/cache/limpar/",
        {"target": "catalogo"},
    )
    cache_page = csrf_client.get("/debug/sinema/cache/")
    csrf_token = cache_page.cookies["csrftoken"].value
    post_with_csrf = csrf_client.post(
        "/debug/sinema/cache/limpar/",
        {"target": "catalogo", "csrfmiddlewaretoken": csrf_token},
    )

    assert get_response.status_code == 405
    assert post_without_csrf.status_code == 403
    assert post_with_csrf.status_code == 302
    assert (
        CacheCatalogo.objects.filter(cache_key="superflix:catalog:filme").count() == 0
    )


@pytest.mark.django_db
@override_settings(
    DEBUG=True,
    TMDB_API_TOKEN="",
    POMFY_ENABLED=False,
    BETTERFLIX_ENABLED=False,
)
def test_debug_search_nao_quebra_sem_tmdb(client):
    Midia.objects.create(
        tipo=TipoMidia.FILME,
        provider=ProviderCatalogo.SUPERFLIX,
        external_id="259693",
        id_type=TipoIdentificador.TMDB,
        titulo="Invocacao do Mal 2",
    )

    response = client.get("/debug/sinema/search/?q=invocacao")

    assert response.status_code == 200
    assert "TMDB search usado" in response.content.decode()


@pytest.mark.django_db
@override_settings(DEBUG=True, CHANNELS_BLOCK_ADULT_CONTENT=True)
def test_debug_channels_respeita_bloqueio_adulto(client):
    CacheCatalogo.objects.create(
        cache_key="superflix:channels:list:test",
        payload_json=[
            {
                "external_id": "1",
                "slug": "canal-noticias",
                "title": "Canal Noticias",
                "categories": ["Noticias"],
                "genre": "Noticias",
            },
            {
                "external_id": "2",
                "slug": "adulto-bloqueado",
                "title": "Adulto Bloqueado",
                "categories": ["Adulto"],
                "genre": "Adulto",
            },
        ],
        expiracao=timezone.now() + timedelta(hours=1),
    )
    CacheCatalogo.objects.create(
        cache_key="superflix:channels:categories",
        payload_json=[
            {"name": "Noticias", "slug": "noticias"},
            {"name": "Adulto", "slug": "adulto"},
        ],
        expiracao=timezone.now() + timedelta(hours=1),
    )

    response = client.get("/debug/sinema/channels/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "Canais bloqueados</dt><dd>1" in content
    assert "Categorias bloqueadas</dt><dd>1" in content
    assert "Adulto Bloqueado" not in content
