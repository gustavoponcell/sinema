from datetime import timedelta
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.utils import timezone

from biblioteca.models import Favorito
from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    CachePesquisa,
    CacheTemporada,
    Midia,
    ProviderCatalogo,
    ProviderMetadata,
    TipoIdentificador,
    TipoMidia,
)
from integracoes.dto import SuperFlixMediaItem
from integracoes.exceptions import TmdbTimeoutError
from player.models import HistoricoReproducao, ProgressoSerie


def create_catalog_cache(category=TipoMidia.FILME, ids=None):
    return CacheCatalogo.objects.create(
        cache_key=f"superflix:catalog:{category}",
        payload_json=[
            {"external_id": str(external_id), "media_type": category}
            for external_id in (ids or ["1", "2", "3"])
        ],
        expiracao=timezone.now() + timedelta(hours=1),
    )


def create_midia(tipo=TipoMidia.FILME, external_id="1"):
    return Midia.objects.create(
        tipo=tipo,
        provider=ProviderCatalogo.SUPERFLIX,
        external_id=external_id,
        id_type=TipoIdentificador.TMDB,
    )


class FakeTmdbClient:
    is_available = True

    def __init__(self, *args, **kwargs):
        self.calls = []

    def enrich_midia(self, midia):
        self.calls.append(midia.external_id)
        return SimpleNamespace(metadata=object())


@pytest.mark.django_db
def test_warm_metadata_nao_roda_sem_tmdb(settings):
    settings.TMDB_API_TOKEN = ""
    create_catalog_cache(ids=["1"])
    stdout = StringIO()

    call_command("warm_metadata", "--category", "filme", stdout=stdout)

    assert "nao configurado" in stdout.getvalue()
    assert Midia.objects.count() == 0


@pytest.mark.django_db
def test_warm_metadata_respeita_limit(monkeypatch, settings):
    settings.TMDB_API_TOKEN = "token"
    create_catalog_cache(ids=["1", "2", "3", "4"])
    fake_client = FakeTmdbClient()
    monkeypatch.setattr(
        "catalogo.management.commands.warm_metadata.TmdbClient",
        lambda *args, **kwargs: fake_client,
    )

    call_command("warm_metadata", "--category", "filme", "--limit", "2")

    assert fake_client.calls == ["1", "2"]
    assert Midia.objects.count() == 2


@pytest.mark.django_db
def test_warm_metadata_pula_cache_valido_com_missing_only(monkeypatch, settings):
    settings.TMDB_API_TOKEN = "token"
    create_catalog_cache(ids=["1", "2"])
    midia = create_midia(external_id="1")
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={"title": "Cache valido"},
        expiracao=timezone.now() + timedelta(hours=1),
    )
    fake_client = FakeTmdbClient()
    monkeypatch.setattr(
        "catalogo.management.commands.warm_metadata.TmdbClient",
        lambda *args, **kwargs: fake_client,
    )

    call_command("warm_metadata", "--category", "filme", "--missing-only")

    assert fake_client.calls == ["2"]


@pytest.mark.django_db
def test_warm_metadata_falha_item_a_item_nao_aborta(monkeypatch, settings):
    settings.TMDB_API_TOKEN = "token"
    create_catalog_cache(ids=["1", "2", "3"])

    class PartiallyFailingTmdbClient(FakeTmdbClient):
        def enrich_midia(self, midia):
            self.calls.append(midia.external_id)
            if midia.external_id == "2":
                raise TmdbTimeoutError("timeout")
            return SimpleNamespace(metadata=object())

    fake_client = PartiallyFailingTmdbClient()
    monkeypatch.setattr(
        "catalogo.management.commands.warm_metadata.TmdbClient",
        lambda *args, **kwargs: fake_client,
    )

    call_command("warm_metadata", "--category", "filme")

    assert fake_client.calls == ["1", "2", "3"]


@pytest.mark.django_db
def test_clear_expired_cache_remove_expirados(settings):
    expired = timezone.now() - timedelta(minutes=1)
    valid = timezone.now() + timedelta(hours=1)
    midia = create_midia()
    CacheMetadata.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={},
        expiracao=expired,
    )
    CacheMetadata.objects.create(
        midia=create_midia(external_id="2"),
        provider_metadata=ProviderMetadata.TMDB,
        payload_json={},
        expiracao=valid,
    )
    CachePesquisa.objects.create(
        cache_key="search:expired",
        termo="x",
        estrategia="local",
        payload_json=[],
        expiracao=expired,
    )
    CacheTemporada.objects.create(
        midia=midia,
        provider_metadata=ProviderMetadata.TMDB,
        temporada=1,
        payload_json={},
        expiracao=expired,
    )
    CacheCatalogo.objects.create(
        cache_key="superflix:catalog:filme",
        payload_json=[],
        expiracao=expired,
    )

    call_command("clear_expired_cache")

    assert CacheMetadata.objects.count() == 1
    assert CachePesquisa.objects.count() == 0
    assert CacheTemporada.objects.count() == 0
    assert CacheCatalogo.objects.count() == 1

    call_command("clear_expired_cache", "--include-catalog")

    assert CacheCatalogo.objects.count() == 0


@pytest.mark.django_db
def test_refresh_catalog_atualiza_categoria_correta(monkeypatch):
    class FakeSuperFlixClient:
        def list_movies(self):
            return [SuperFlixMediaItem(external_id="10", media_type="filme")]

    monkeypatch.setattr(
        "catalogo.management.commands.refresh_catalog.SuperFlixClient",
        lambda *args, **kwargs: FakeSuperFlixClient(),
    )

    call_command("refresh_catalog", "--category", "filme")

    cache = CacheCatalogo.objects.get(cache_key="superflix:catalog:filme")
    assert cache.payload_json[0]["external_id"] == "10"
    assert not CacheCatalogo.objects.filter(
        cache_key="superflix:catalog:serie"
    ).exists()


@pytest.mark.django_db
def test_refresh_provider_availability_atualiza_pomfy_betterflix(monkeypatch, settings):
    settings.POMFY_ENABLED = True
    settings.BETTERFLIX_ENABLED = True

    class FakePomfyClient:
        def list_movie_ids(self):
            return {"10"}

        def list_series_ids(self):
            return {"20"}

    class FakeBetterFlixClient:
        def list_recent_ids(self, kind, *, page=1, limit=100):
            return {"30"} if kind == "movies" else {"40"}

    monkeypatch.setattr(
        "catalogo.management.commands.refresh_provider_availability.PomfyClient",
        lambda *args, **kwargs: FakePomfyClient(),
    )
    monkeypatch.setattr(
        "catalogo.management.commands.refresh_provider_availability.BetterFlixClient",
        lambda *args, **kwargs: FakeBetterFlixClient(),
    )

    call_command("refresh_provider_availability", "--all")

    assert CacheCatalogo.objects.get(cache_key="pomfy:filmes").payload_json == ["10"]
    assert CacheCatalogo.objects.get(cache_key="pomfy:series").payload_json == ["20"]
    assert CacheCatalogo.objects.get(
        cache_key="betterflix:recents:movies:page:1:limit:100"
    ).payload_json == ["30"]
    assert CacheCatalogo.objects.get(
        cache_key="betterflix:recents:series:page:1:limit:100"
    ).payload_json == ["40"]


@pytest.mark.django_db
def test_refresh_channels_atualiza_lista_e_categorias(monkeypatch):
    class FakeChannelsService:
        def list_channel_categories(self, force_refresh=False):
            assert force_refresh is True
            CacheCatalogo.objects.create(
                cache_key="superflix:channels:categories",
                payload_json=[{"name": "Notícias", "slug": "noticias"}],
                expiracao=timezone.now() + timedelta(minutes=30),
            )
            return SimpleNamespace(items=[object()])

        def list_channels(self, limit=None, force_refresh=False):
            assert force_refresh is True
            assert limit is not None
            CacheCatalogo.objects.create(
                cache_key="superflix:channels:list:test",
                payload_json=[{"title": "Canal Noticias"}],
                expiracao=timezone.now() + timedelta(minutes=30),
            )
            return SimpleNamespace(items=[object()])

    monkeypatch.setattr(
        "catalogo.management.commands.refresh_channels.SuperFlixChannelsService",
        lambda *args, **kwargs: FakeChannelsService(),
    )

    call_command("refresh_channels")

    assert CacheCatalogo.objects.filter(
        cache_key="superflix:channels:categories"
    ).exists()
    assert CacheCatalogo.objects.filter(
        cache_key="superflix:channels:list:test"
    ).exists()


@pytest.mark.django_db
def test_comandos_nao_alteram_favoritos_historico_progresso(monkeypatch, settings):
    settings.POMFY_ENABLED = True
    midia = create_midia(tipo=TipoMidia.SERIE, external_id="20")
    Favorito.objects.create(midia=midia)
    HistoricoReproducao.objects.create(midia=midia, temporada=1, episodio=1)
    ProgressoSerie.objects.create(
        midia=midia,
        temporada_atual=1,
        episodio_atual=1,
    )

    class FakePomfyClient:
        def list_movie_ids(self):
            return {"10"}

        def list_series_ids(self):
            return {"20"}

    monkeypatch.setattr(
        "catalogo.management.commands.refresh_provider_availability.PomfyClient",
        lambda *args, **kwargs: FakePomfyClient(),
    )

    call_command("refresh_provider_availability", "--provider", "pomfy")
    call_command("clear_expired_cache")

    assert Favorito.objects.count() == 1
    assert HistoricoReproducao.objects.count() == 1
    assert ProgressoSerie.objects.count() == 1
