"""Player app tests."""

from datetime import timedelta
from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import CacheCatalogo, Midia, TipoIdentificador, TipoMidia
from integracoes.dto import (
    SuperFlixChannelItem,
    TmdbEpisode,
    TmdbMetadata,
    TmdbMetadataResult,
)
from integracoes.exceptions import PomfyTimeoutError, SuperFlixValidationError
from integracoes.services.superflix_channels import SuperFlixChannelsService
from player.episode_navigation import build_episode_navigation
from player.models import (
    HistoricoReproducao,
    PlayerFeedback,
    PreferenciaReproducao,
    ProgressoSerie,
)
from player.playback_resolver import PlaybackResolver
from player.provider_availability import (
    SOURCE_BETTERFLIX_RECENTS,
    SOURCE_CACHE,
    SOURCE_MANUAL_TRY,
    SOURCE_POMFY_CATALOG,
    SOURCE_SUPERFLIX_CATALOG,
    STATUS_CONFIRMED,
)
from player.provider_badges import ProviderBadgeService
from player.provider_registry import ProviderRegistry
from player.providers.base import (
    STATUS_AVAILABLE,
    STATUS_UNKNOWN,
    ProviderAvailability,
)
from player.providers.betterflix import BetterFlixPlaybackProvider
from player.providers.pomfy import PomfyPlaybackProvider
from player.providers.superflix import SuperFlixPlaybackProvider
from player.providers.superflix_embed import (
    BASELINE_ORIGINAL_MODE,
    IFRAME_ALLOW,
    NOLINK_ONLY_MODE,
    PROTECTED_FORMS_MODE,
    PROTECTED_FORMS_SANDBOX,
    PROTECTED_MINIMAL_MODE,
    PROTECTED_SANDBOX,
    SuperFlixEmbedProvider,
    assert_protected_sandbox_is_safe,
)

PLAYER_TEST_SETTINGS = {
    "TMDB_API_TOKEN": "",
    "SUPERFLIX_PLAYER_SECURITY_MODE": NOLINK_ONLY_MODE,
    "SUPERFLIX_PLAYER_COLOR": "ff5a4f",
    "SUPERFLIX_PLAYER_HIDE_EXTERNAL_LINK": True,
    "SUPERFLIX_PLAYER_HIDE_INTERNAL_EPISODE_LIST": True,
    "SUPERFLIX_PLAYER_TRANSPARENT": False,
    "SUPERFLIX_IFRAME_REFERRER_POLICY": "no-referrer",
    "SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS": False,
    "POMFY_ENABLED": False,
    "BETTERFLIX_ENABLED": False,
    "BETTERFLIX_SHOW_UNKNOWN_PROVIDER": False,
    "PREFERRED_PLAYBACK_PROVIDER": "",
}


@pytest.fixture(autouse=True)
def player_settings(settings):
    for key, value in PLAYER_TEST_SETTINGS.items():
        if key == "SUPERFLIX_PLAYER_SECURITY_MODE" and getattr(
            settings,
            key,
            None,
        ) in {
            BASELINE_ORIGINAL_MODE,
            PROTECTED_FORMS_MODE,
            PROTECTED_MINIMAL_MODE,
        }:
            continue
        setattr(settings, key, value)


def criar_midia(tipo=TipoMidia.SERIE, external_id="400"):
    return Midia.objects.create(
        tipo=tipo,
        provider="superflix",
        external_id=external_id,
        id_type=TipoIdentificador.TMDB,
        titulo="Midia episodica",
    )


def cache_catalogo(cache_key: str, payload):
    return CacheCatalogo.objects.create(
        cache_key=cache_key,
        payload_json=payload,
        expiracao=timezone.now() + timedelta(hours=1),
    )


@pytest.mark.django_db
def test_historico_reproducao_para_filme_sem_temporada_ou_episodio():
    midia = criar_midia(TipoMidia.FILME)
    historico = HistoricoReproducao.objects.create(midia=midia)

    assert historico.temporada is None
    assert historico.episodio is None
    assert "acesso" in str(historico)


@pytest.mark.django_db
def test_historico_reproducao_rejeita_episodio_sem_temporada():
    midia = criar_midia(TipoMidia.SERIE, "401")
    historico = HistoricoReproducao(midia=midia, episodio=2)

    with pytest.raises(ValidationError):
        historico.full_clean()


@pytest.mark.django_db
def test_historico_reproducao_rejeita_temporada_para_filme():
    midia = criar_midia(TipoMidia.FILME, "402")
    historico = HistoricoReproducao(midia=midia, temporada=1, episodio=1)

    with pytest.raises(ValidationError):
        historico.full_clean()


@pytest.mark.django_db
def test_progresso_serie_aceita_midia_episodica():
    midia = criar_midia(TipoMidia.ANIME, "403")
    progresso = ProgressoSerie.objects.create(
        midia=midia,
        temporada_atual=1,
        episodio_atual=3,
    )

    assert str(progresso).endswith("T1E3")


@pytest.mark.django_db
def test_progresso_serie_rejeita_filme():
    midia = criar_midia(TipoMidia.FILME, "404")
    progresso = ProgressoSerie(
        midia=midia,
        temporada_atual=1,
        episodio_atual=1,
    )

    with pytest.raises(ValidationError):
        progresso.full_clean()


@pytest.mark.django_db
def test_progresso_serie_impede_duplicidade_por_midia():
    midia = criar_midia(TipoMidia.DORAMA, "405")
    ProgressoSerie.objects.create(
        midia=midia,
        temporada_atual=1,
        episodio_atual=1,
    )

    with pytest.raises(ValidationError):
        ProgressoSerie.objects.create(
            midia=midia,
            temporada_atual=1,
            episodio_atual=2,
        )


class FakeSuperFlixClient:
    def build_movie_player_url(self, movie_id, options=None):
        return f"https://superflix.test/filme/{movie_id}{_fragment(options)}"

    def build_episode_player_url(self, tmdb_id, season, episode, options=None):
        return f"https://superflix.test/serie/{tmdb_id}/{season}/{episode}{_fragment(options)}"


class InvalidSuperFlixClient:
    def build_movie_player_url(self, movie_id, options=None):
        raise SuperFlixValidationError("ID invalido.")

    def build_episode_player_url(self, tmdb_id, season, episode, options=None):
        raise SuperFlixValidationError("Episodio invalido.")


class FakeSuperFlixChannelsService:
    def find_channel(self, identifier, force_refresh=False):
        if identifier == "sem-player":
            return SuperFlixChannelItem(
                external_id="sem-player",
                slug="sem-player",
                title="Canal sem player",
            )
        return SuperFlixChannelItem(
            external_id=identifier,
            slug=identifier,
            title="Canal Teste",
            logo_url="https://img.test/canal.png",
            categories=("Noticias",),
            embed_url=f"https://superflix.test/canal/{identifier}",
        )


class MissingSuperFlixChannelsService:
    def find_channel(self, identifier, force_refresh=False):
        return None


class AdultRouteSuperFlixClient:
    def list_channels(self, query="", genre="", limit=None, category="canais"):
        return [
            SuperFlixChannelItem(
                external_id="adulto-1",
                slug="adulto-1",
                title="Canal Adulto",
                categories=("Adulto",),
                genre="Adulto",
                embed_url="https://superflix.test/canal/adulto-1",
            ),
            SuperFlixChannelItem(
                external_id="noticias",
                slug="noticias",
                title="Noticias",
                categories=("Noticias",),
                genre="Noticias",
                embed_url="https://superflix.test/canal/noticias",
            ),
        ]


class FakePomfyClient:
    def __init__(self, movie_ids=None, series_ids=None):
        self.movie_ids = set(movie_ids or ())
        self.series_ids = set(series_ids or ())

    def list_movie_ids(self):
        return self.movie_ids

    def list_series_ids(self):
        return self.series_ids

    def build_movie_url(self, tmdb_id, options=None):
        return f"https://pomfy.test/filme/{tmdb_id}{_pomfy_fragment(options)}"

    def build_episode_url(self, tmdb_id, season, episode, options=None):
        return (
            f"https://pomfy.test/serie/{tmdb_id}/{season}/{episode}"
            f"{_pomfy_fragment(options)}"
        )


class FailingPomfyClient(FakePomfyClient):
    def list_movie_ids(self):
        raise PomfyTimeoutError("timeout")

    def list_series_ids(self):
        raise PomfyTimeoutError("timeout")


class ExplodingPomfyBuildClient(FakePomfyClient):
    def build_movie_url(self, tmdb_id, options=None):
        raise AssertionError("availability must not build iframe URLs")

    def build_episode_url(self, tmdb_id, season, episode, options=None):
        raise AssertionError("availability must not build iframe URLs")


class FakeBetterFlixClient:
    def __init__(self, recent_ids=None):
        self.recent_ids = set(recent_ids or ())

    def list_recent_ids(self, kind, page=1, limit=100, force=False):
        return self.recent_ids

    def build_movie_url(self, tmdb_id):
        return f"https://betterflix.test/api/player?id={tmdb_id}&type=movie"

    def build_episode_url(self, tmdb_id, season, episode):
        return (
            f"https://betterflix.test/api/player?id={tmdb_id}&type=tv"
            f"&season={season}&episode={episode}"
        )


class ExplodingBetterFlixBuildClient(FakeBetterFlixClient):
    def build_movie_url(self, tmdb_id):
        raise AssertionError("availability must not build iframe URLs")

    def build_episode_url(self, tmdb_id, season, episode):
        raise AssertionError("availability must not build iframe URLs")


class FakeSeasonTmdbClient:
    is_available = True

    def enrich_midia(self, midia):
        metadata = TmdbMetadata(
            tmdb_id=midia.external_id,
            media_type=midia.tipo,
            title=midia.titulo or "Serie Teste",
            poster_url="",
            backdrop_url="",
            sinopse="",
            year=2020,
            genres=(),
            raw={
                "number_of_seasons": 3,
                "seasons": [
                    {"season_number": 0, "name": "Especiais", "episode_count": 2},
                    {"season_number": 1, "name": "Temporada 1", "episode_count": 10},
                    {"season_number": 2, "name": "Temporada 2", "episode_count": 10},
                    {"season_number": 3, "name": "Temporada 3", "episode_count": 10},
                ],
            },
        )
        return TmdbMetadataResult(available=True, metadata=metadata)

    def get_cached_season_details(self, midia, season_number):
        return type(
            "SeasonResult",
            (),
            {
                "available": True,
                "episodes": (
                    TmdbEpisode(
                        episode_number=1,
                        season_number=season_number,
                        name="Primeiro",
                    ),
                    TmdbEpisode(
                        episode_number=2,
                        season_number=season_number,
                        name="Segundo",
                    ),
                ),
                "reason": "",
            },
        )()


class FakeSingleSeasonTmdbClient(FakeSeasonTmdbClient):
    def enrich_midia(self, midia):
        metadata = TmdbMetadata(
            tmdb_id=midia.external_id,
            media_type=midia.tipo,
            title=midia.titulo or "Anime Teste",
            poster_url="",
            backdrop_url="",
            sinopse="",
            year=2021,
            genres=(),
            raw={
                "number_of_seasons": 1,
                "seasons": [
                    {"season_number": 1, "name": "Temporada 1", "episode_count": 12},
                ],
            },
        )
        return TmdbMetadataResult(available=True, metadata=metadata)


class StaticPlaybackProvider:
    supports_movies = True
    supports_episodes = True
    supports_channels = False

    def __init__(self, provider_id, status=STATUS_AVAILABLE, confirmed=True):
        self.provider_id = provider_id
        self.display_name = provider_id.title()
        self.priority = 0 if provider_id == "superflix" else 1
        self.status = status
        self.confirmed = confirmed

    def get_status_for_media(self, media_type, tmdb_id, season=None, episode=None):
        return ProviderAvailability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            media_type=media_type,
            external_id=str(tmdb_id),
            id_type=TipoIdentificador.TMDB,
            status=self.status,
            reason="status fake",
            source=SOURCE_SUPERFLIX_CATALOG,
            is_selectable=self.status in {STATUS_CONFIRMED, STATUS_UNKNOWN},
            is_confirmed=self.confirmed,
            priority=self.priority,
        )


def _pomfy_fragment(options=None):
    if not options:
        return ""
    parts = []
    if options.get("eplist"):
        parts.append("eplist")
    if options.get("color"):
        parts.append(f"cor:{options['color']}")
    return "#" + "&".join(parts) if parts else ""


def _iframe_fragment(content: str) -> str:
    start = content.index("<iframe")
    end = content.index("</iframe>", start)
    return content[start:end]


def _fragment(options=None):
    if not options:
        return ""
    parts = []
    for key, value in options.items():
        if key == "color":
            parts.append(f"color:{value}")
        elif value:
            parts.append(key)
    return "#" + "&".join(parts) if parts else ""


def test_provider_usa_nolink_only_como_modo_padrao():
    provider = SuperFlixEmbedProvider(client=FakeSuperFlixClient())

    embed = provider.movie("550")

    assert embed.security_mode == NOLINK_ONLY_MODE
    assert embed.sandbox == ""
    assert embed.allow == IFRAME_ALLOW
    assert embed.referrer_policy == "no-referrer"
    assert embed.is_protected is False
    assert embed.is_legacy is True
    assert embed.label == "Modo compativel"


def test_provider_permite_autoplay_sem_parametros_na_url():
    provider = SuperFlixEmbedProvider(client=FakeSuperFlixClient())

    movie_embed = provider.movie("550")
    episode_embed = provider.episode("1399", season=1, episode=2)

    assert movie_embed.allow == (
        "autoplay *; encrypted-media *; picture-in-picture *; fullscreen *"
    )
    assert episode_embed.allow == movie_embed.allow
    assert movie_embed.sandbox == ""
    assert episode_embed.sandbox == ""
    assert "autoplay" not in movie_embed.url
    assert "autoplay" not in episode_embed.url
    assert "?autoplay=1" not in movie_embed.url
    assert "?autoplay=1" not in episode_embed.url
    assert "#autoplay" not in movie_embed.url
    assert "#autoplay" not in episode_embed.url


def test_superflix_disponibilidade_confirmada_sem_montar_iframe():
    provider = SuperFlixPlaybackProvider(
        embed_provider=SuperFlixEmbedProvider(client=InvalidSuperFlixClient())
    )

    status = provider.get_status_for_media(TipoMidia.FILME, "550")

    assert status.status == STATUS_CONFIRMED
    assert status.is_confirmed is True
    assert status.is_selectable is True
    assert status.media_type == TipoMidia.FILME
    assert status.external_id == "550"
    assert status.id_type == TipoIdentificador.TMDB
    assert status.source == SOURCE_SUPERFLIX_CATALOG
    assert not hasattr(status, "iframe_url")


@pytest.mark.django_db
@override_settings(POMFY_PLAYER_COLOR="ff5a4f", POMFY_SHOW_EPISODE_LIST=True)
def test_pomfy_monta_urls_e_disponibilidade_confirmada():
    provider = PomfyPlaybackProvider(
        client=FakePomfyClient(movie_ids={"550"}, series_ids={"1399"}),
    )

    movie_status = provider.get_status_for_media(TipoMidia.FILME, "550")
    episode_status = provider.get_status_for_media(
        TipoMidia.SERIE,
        "1399",
        season=2,
        episode=9,
    )

    assert movie_status.status == STATUS_AVAILABLE
    assert movie_status.is_confirmed is True
    assert movie_status.source == SOURCE_POMFY_CATALOG
    assert provider.build_movie_url("550") == (
        "https://pomfy.test/filme/550#eplist&cor:ff5a4f"
    )
    assert episode_status.status == STATUS_AVAILABLE
    assert provider.build_episode_url("1399", season=2, episode=9) == (
        "https://pomfy.test/serie/1399/2/9#eplist&cor:ff5a4f"
    )


@pytest.mark.django_db
def test_pomfy_anime_disponivel_quando_id_aparece_em_series():
    provider = PomfyPlaybackProvider(client=FakePomfyClient(series_ids={"121787"}))

    status = provider.get_status_for_media(
        TipoMidia.ANIME,
        "121787",
        season=1,
        episode=1,
    )

    assert status.status == STATUS_AVAILABLE
    assert status.is_confirmed is True
    assert "serie" in status.reason.lower()


@pytest.mark.django_db
def test_pomfy_dorama_disponivel_quando_id_aparece_em_series():
    provider = PomfyPlaybackProvider(client=FakePomfyClient(series_ids={"888"}))

    status = provider.get_status_for_media(
        TipoMidia.DORAMA,
        888,
        season=1,
        episode=1,
    )

    assert status.status == STATUS_AVAILABLE
    assert status.is_confirmed is True


@pytest.mark.django_db
def test_pomfy_normaliza_ids_de_cache_com_dict_numero_e_string():
    cache_catalogo("pomfy:series", [{"id": 121787}, "1399"])
    provider = PomfyPlaybackProvider(client=FailingPomfyClient())

    anime_status = provider.get_status_for_media(
        TipoMidia.ANIME,
        "121787",
        season=1,
        episode=1,
    )
    serie_status = provider.get_status_for_media(
        TipoMidia.SERIE,
        1399,
        season=1,
        episode=1,
    )

    assert anime_status.status == STATUS_AVAILABLE
    assert serie_status.status == STATUS_AVAILABLE


@pytest.mark.django_db
def test_pomfy_usa_cache_expirado_como_fallback_quando_api_falha():
    cache = cache_catalogo("pomfy:filmes", ["550"])
    CacheCatalogo.objects.filter(pk=cache.pk).update(
        expiracao=timezone.now() - timedelta(minutes=1)
    )
    provider = PomfyPlaybackProvider(client=FailingPomfyClient())

    status = provider.get_status_for_media(TipoMidia.FILME, "550")

    assert status.status == STATUS_AVAILABLE
    assert status.is_confirmed is True
    assert status.source == SOURCE_CACHE


@pytest.mark.django_db
def test_pomfy_disponibilidade_nao_monta_iframe():
    provider = PomfyPlaybackProvider(
        client=ExplodingPomfyBuildClient(movie_ids={"550"}, series_ids={"1399"}),
    )

    movie_status = provider.get_status_for_media(TipoMidia.FILME, "550")
    episode_status = provider.get_status_for_media(
        TipoMidia.SERIE,
        "1399",
        season=1,
        episode=1,
    )

    assert movie_status.status == STATUS_CONFIRMED
    assert episode_status.status == STATUS_CONFIRMED
    assert not hasattr(movie_status, "iframe_url")


@pytest.mark.django_db
def test_betterflix_monta_urls_e_confirma_por_recents():
    provider = BetterFlixPlaybackProvider(client=FakeBetterFlixClient({"550"}))

    status = provider.get_status_for_media(TipoMidia.FILME, "550")
    episode_url = provider.build_episode_url("1399", season=1, episode=2)

    assert status.status == STATUS_AVAILABLE
    assert status.is_confirmed is True
    assert status.source == SOURCE_BETTERFLIX_RECENTS
    assert provider.build_movie_url("550") == (
        "https://betterflix.test/api/player?id=550&type=movie"
    )
    assert episode_url == (
        "https://betterflix.test/api/player?id=1399&type=tv&season=1&episode=2"
    )


@pytest.mark.django_db
@override_settings(BETTERFLIX_SHOW_UNKNOWN_PROVIDER=True)
def test_betterflix_unknown_quando_sem_confirmacao_e_configurado():
    provider = BetterFlixPlaybackProvider(client=FakeBetterFlixClient(set()))

    status = provider.get_status_for_media(TipoMidia.FILME, "999")

    assert status.status == STATUS_UNKNOWN
    assert status.is_confirmed is False
    assert status.is_selectable is True
    assert status.source == SOURCE_MANUAL_TRY


@pytest.mark.django_db
@override_settings(BETTERFLIX_SHOW_UNKNOWN_PROVIDER=True)
def test_betterflix_disponibilidade_nao_monta_iframe():
    provider = BetterFlixPlaybackProvider(
        client=ExplodingBetterFlixBuildClient({"550"}),
    )

    confirmed = provider.get_status_for_media(TipoMidia.FILME, "550")
    unknown = provider.get_status_for_media(TipoMidia.FILME, "999")

    assert confirmed.status == STATUS_CONFIRMED
    assert unknown.status == STATUS_UNKNOWN
    assert not hasattr(confirmed, "iframe_url")


@pytest.mark.django_db
@override_settings(DEFAULT_PLAYBACK_PROVIDER="superflix")
def test_resolver_um_provider_abre_direto_e_dois_mostram_selecao():
    one = PlaybackResolver(
        registry=ProviderRegistry(providers=[StaticPlaybackProvider("superflix")])
    ).resolve(media_type=TipoMidia.FILME, external_id="550")
    two = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider("pomfy"),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert one.should_open_directly is True
    assert one.should_select_provider is False
    assert two.should_select_provider is True
    assert len(two.confirmed_providers) == 2


@pytest.mark.django_db
def test_resolver_provider_unknown_nao_conta_como_confirmado():
    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider(
                    "betterflix",
                    status=STATUS_UNKNOWN,
                    confirmed=False,
                ),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert len(resolution.confirmed_providers) == 1
    assert resolution.should_select_provider is True


@pytest.mark.django_db
def test_resolver_provider_unknown_sozinho_exige_escolha_manual():
    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider(
                    "betterflix",
                    status=STATUS_UNKNOWN,
                    confirmed=False,
                ),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert resolution.should_open_directly is False
    assert resolution.should_select_provider is True


@pytest.mark.django_db
@override_settings(PREFERRED_PLAYBACK_PROVIDER="pomfy")
def test_resolver_provider_preferido_global_aparece_primeiro_se_disponivel():
    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider("pomfy"),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert [provider.provider_id for provider in resolution.selectable_providers] == [
        "pomfy",
        "superflix",
    ]
    assert resolution.default_provider.provider_id == "pomfy"


@pytest.mark.django_db
@override_settings(PREFERRED_PLAYBACK_PROVIDER="pomfy")
def test_resolver_provider_preferido_indisponivel_e_ignorado():
    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider(
                    "pomfy",
                    status="unavailable",
                    confirmed=False,
                ),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert [provider.provider_id for provider in resolution.selectable_providers] == [
        "superflix",
    ]
    assert resolution.default_provider.provider_id == "superflix"


@pytest.mark.django_db
@override_settings(PREFERRED_PLAYBACK_PROVIDER="betterflix")
def test_resolver_betterflix_unknown_preferido_nao_abre_automaticamente():
    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider(
                    "betterflix",
                    status=STATUS_UNKNOWN,
                    confirmed=False,
                ),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert resolution.default_provider.provider_id == "superflix"
    assert resolution.should_select_provider is True


@pytest.mark.django_db
def test_resolver_preferencia_por_midia_tem_prioridade_sobre_global():
    PreferenciaReproducao.objects.create(
        tipo=TipoMidia.FILME,
        external_id="550",
        provider="pomfy",
    )

    resolution = PlaybackResolver(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider("pomfy"),
            ]
        )
    ).resolve(media_type=TipoMidia.FILME, external_id="550")

    assert resolution.default_provider.provider_id == "pomfy"


@pytest.mark.django_db
def test_badges_usam_provider_availability_sem_gravar_estado():
    midia = criar_midia(TipoMidia.SERIE, "1200")
    service = ProviderBadgeService(
        registry=ProviderRegistry(
            providers=[
                StaticPlaybackProvider("superflix"),
                StaticPlaybackProvider(
                    "betterflix",
                    status=STATUS_UNKNOWN,
                    confirmed=False,
                ),
            ]
        )
    )

    badges = service.badges_for_media(
        media_type=TipoMidia.SERIE,
        external_id=midia.external_id,
        season=1,
        episode=1,
    )

    assert all(isinstance(badge, ProviderAvailability) for badge in badges)
    assert [badge.label for badge in badges] == ["Superflix", "Betterflix"]
    assert [badge.status_label for badge in badges] == [
        "Disponivel",
        "Pode funcionar",
    ]
    assert HistoricoReproducao.objects.count() == 0
    assert ProgressoSerie.objects.count() == 0


@pytest.mark.django_db
@override_settings(POMFY_ENABLED=True, BETTERFLIX_ENABLED=True)
def test_badges_cache_only_nao_chamam_registry_ou_rede():
    class ExplodingRegistry:
        def enabled_providers(self):
            raise AssertionError("Badges cache-only nao devem chamar providers.")

    cache_catalogo("pomfy:filmes", ["550"])
    service = ProviderBadgeService(
        registry=ExplodingRegistry(),
        remote_lookup=False,
    )

    badges = service.badges_for_media(
        media_type=TipoMidia.FILME,
        external_id="550",
    )

    assert [badge.provider_id for badge in badges] == ["superflix", "pomfy"]
    assert HistoricoReproducao.objects.count() == 0
    assert ProgressoSerie.objects.count() == 0


def test_provider_modo_desconhecido_cai_para_protected_minimal():
    provider = SuperFlixEmbedProvider(
        client=FakeSuperFlixClient(),
        security_mode="modo_invalido",
    )

    assert provider.security_mode == PROTECTED_MINIMAL_MODE
    assert provider.sandbox() == PROTECTED_SANDBOX


def test_provider_baseline_original_somente_quando_configurado_explicitamente():
    provider = SuperFlixEmbedProvider(
        client=FakeSuperFlixClient(),
        security_mode=BASELINE_ORIGINAL_MODE,
    )

    embed = provider.movie("550")

    assert embed.security_mode == BASELINE_ORIGINAL_MODE
    assert embed.sandbox == ""
    assert embed.is_legacy is True
    assert embed.label == "Modo original"
    assert embed.url == "https://superflix.test/filme/550"


def test_provider_protected_forms_adiciona_forms_sem_tokens_inseguros():
    provider = SuperFlixEmbedProvider(
        client=FakeSuperFlixClient(),
        security_mode=PROTECTED_FORMS_MODE,
    )

    assert provider.sandbox() == PROTECTED_FORMS_SANDBOX
    assert "allow-forms" in provider.sandbox()
    assert "allow-popups" not in provider.sandbox()
    assert "allow-top-navigation" not in provider.sandbox()


def test_provider_sandboxes_protegidos_nao_tem_tokens_proibidos():
    assert_protected_sandbox_is_safe()


@pytest.mark.django_db
def test_player_filme_monta_url_correta(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )

    assert response.status_code == 200
    content = response.content.decode()
    assert "https://superflix.test/filme/550#noLink" in content
    assert "noEpList" not in content
    assert "data-player-fullscreen-container" in content
    assert "data-player-fullscreen-button" in content
    assert "Tela cheia" in content
    assert f'allow="{IFRAME_ALLOW}"' in _iframe_fragment(content)
    assert "autoplay *" in _iframe_fragment(content)
    assert "?autoplay=1" not in _iframe_fragment(content)
    assert "#autoplay" not in _iframe_fragment(content)
    assert "Modo do player" not in content
    assert "nolink_only" not in content
    assert "postMessage" not in content
    assert "Player protegido" not in content


@pytest.mark.django_db
@override_settings(POMFY_ENABLED=True, BETTERFLIX_ENABLED=False)
def test_rota_antiga_mostra_selecao_quando_superflix_e_pomfy_disponiveis(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    cache_catalogo("pomfy:filmes", ["550"])

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert "Escolha uma opção" in content
    assert "SuperFlix" in content
    assert "Pomfy" in content
    assert "Preferir este player para este titulo" in content
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
@override_settings(POMFY_ENABLED=True, BETTERFLIX_ENABLED=False)
def test_tela_de_selecao_nao_exibe_termos_tecnicos(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    cache_catalogo("pomfy:filmes", ["550"])

    response = client.get(
        reverse("player:escolher_filme", kwargs={"external_id": "550"})
    )
    content = response.content.decode().lower()

    assert response.status_code == 200
    assert "iframe" not in content
    assert "api" not in content
    assert "cache" not in content
    assert "provider" not in content
    assert "cors" not in content
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
@override_settings(
    POMFY_ENABLED=False,
    BETTERFLIX_ENABLED=True,
    BETTERFLIX_SHOW_UNKNOWN_PROVIDER=True,
)
def test_betterflix_unknown_aparece_como_tentativa_manual(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    monkeypatch.setattr(
        "player.providers.betterflix.BetterFlixClient",
        lambda: FakeBetterFlixClient(set()),
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert "Escolha uma op" in content
    assert "BetterFlix" in content
    assert "Pode funcionar" in content
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
@override_settings(
    POMFY_ENABLED=True,
    BETTERFLIX_ENABLED=False,
    POMFY_BASE_URL="https://pomfy.test",
)
def test_provider_escolhido_abre_player_e_registra_historico(client):
    cache_catalogo("pomfy:filmes", ["550"])

    response = client.get(
        reverse(
            "player:assistir_filme_provider",
            kwargs={"provider_id": "pomfy", "external_id": "550"},
        )
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert "https://pomfy.test/filme/550" in content
    assert "Reproduzindo por:" in content
    assert "Pomfy" in content
    historico = HistoricoReproducao.objects.get()
    assert historico.origem_reproducao == "pomfy_iframe"


@pytest.mark.django_db
@override_settings(
    POMFY_ENABLED=True,
    BETTERFLIX_ENABLED=False,
    POMFY_BASE_URL="https://pomfy.test",
)
def test_player_mostra_trocar_player_quando_ha_alternativas(client):
    cache_catalogo("pomfy:filmes", ["550"])

    response = client.get(
        reverse(
            "player:assistir_filme_provider",
            kwargs={"provider_id": "superflix", "external_id": "550"},
        )
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert "Trocar player" in content
    assert "O video nao iniciou? Tente outro player." in content


@pytest.mark.django_db
@override_settings(
    POMFY_ENABLED=True,
    BETTERFLIX_ENABLED=False,
    POMFY_BASE_URL="https://pomfy.test",
)
def test_post_de_escolha_salva_preferencia_e_abre_player_real(client):
    cache_catalogo("pomfy:filmes", ["550"])

    response = client.post(
        reverse(
            "player:assistir_filme_provider",
            kwargs={"provider_id": "pomfy", "external_id": "550"},
        ),
        {"prefer_player": "1"},
    )

    assert response.status_code == 200
    assert PreferenciaReproducao.objects.get(
        tipo=TipoMidia.FILME,
        external_id="550",
    ).provider == "pomfy"
    assert HistoricoReproducao.objects.count() == 1


@pytest.mark.django_db
def test_feedback_player_salva_avaliacao_manual(client):
    response = client.post(
        reverse("player:feedback_player"),
        {
            "tipo": TipoMidia.FILME,
            "external_id": "550",
            "provider": "superflix",
            "funcionou": "0",
            "next": reverse(
                "player:assistir_filme_provider",
                kwargs={"provider_id": "superflix", "external_id": "550"},
            ),
        },
    )

    assert response.status_code == 302
    feedback = PlayerFeedback.objects.get()
    assert feedback.tipo == TipoMidia.FILME
    assert feedback.external_id == "550"
    assert feedback.provider == "superflix"
    assert feedback.funcionou is False
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
def test_provider_invalido_mostra_erro_sem_historico(client):
    response = client.get(
        reverse(
            "player:assistir_filme_provider",
            kwargs={"provider_id": "invalido", "external_id": "550"},
        )
    )

    assert response.status_code == 400
    assert "opcao de reproducao nao esta disponivel" in response.content.decode()
    assert HistoricoReproducao.objects.count() == 0


@override_settings(POMFY_ENABLED=False, BETTERFLIX_ENABLED=False)
def test_provider_registry_respeita_providers_desabilitados():
    providers = ProviderRegistry().enabled_providers()

    assert [provider.provider_id for provider in providers] == ["superflix"]


@pytest.mark.django_db
def test_player_episodico_monta_url_correta(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": TipoMidia.SERIE,
                "external_id": "1399",
                "temporada": 2,
                "episodio": 9,
            },
        )
    )

    assert response.status_code == 200
    content = response.content.decode()
    assert "https://superflix.test/serie/1399/2/9#noEpList&amp;noLink" in content
    iframe = _iframe_fragment(content)
    assert f'allow="{IFRAME_ALLOW}"' in iframe
    assert "autoplay *" in iframe
    assert "?autoplay=1" not in iframe
    assert "#autoplay" not in iframe
    assert "Temporada 2 &middot; Episodio 9" in content
    assert "Lista de episodios" in content
    assert "Detalhes dos episodios indisponiveis no momento." in content


@pytest.mark.django_db
@override_settings(TMDB_API_TOKEN="token")
def test_player_episodico_renderiza_select_de_temporadas(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    monkeypatch.setattr("player.views.TmdbClient", FakeSeasonTmdbClient)
    monkeypatch.setattr("player.season_navigation.TmdbClient", FakeSeasonTmdbClient)

    response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": TipoMidia.SERIE,
                "external_id": "46786",
                "temporada": 2,
                "episodio": 1,
            },
        )
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert 'data-season-select' in content
    assert '<option value="2" selected>' in content
    assert "Temporada 3" in content
    assert "Especiais" not in content
    assert "Episodio 2" in content


@pytest.mark.django_db
@override_settings(TMDB_API_TOKEN="token")
@pytest.mark.parametrize("media_type", [TipoMidia.ANIME, TipoMidia.DORAMA])
def test_player_episodico_anime_e_dorama_renderizam_select_de_temporada_unica(
    client,
    monkeypatch,
    media_type,
):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    monkeypatch.setattr("player.views.TmdbClient", FakeSingleSeasonTmdbClient)
    monkeypatch.setattr(
        "player.season_navigation.TmdbClient",
        FakeSingleSeasonTmdbClient,
    )

    response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": media_type,
                "external_id": "121787",
                "temporada": 1,
                "episodio": 1,
            },
        )
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert 'data-season-select' in content
    assert '<option value="1" selected>' in content
    assert 'name="temporada" type="number"' not in content


@pytest.mark.django_db
def test_player_canal_renderiza_iframe_oficial_sem_progresso(client, monkeypatch):
    monkeypatch.setattr(
        "player.views.SuperFlixChannelsService",
        FakeSuperFlixChannelsService,
    )

    response = client.get(
        reverse("player:assistir_canal", kwargs={"identificador": "abc"})
    )
    content = response.content.decode()

    assert response.status_code == 200
    assert "Canal Teste" in content
    assert "https://superflix.test/canal/abc" in content
    assert f'allow="{IFRAME_ALLOW}"' in content
    assert "Lista de episodios" not in content
    assert ProgressoSerie.objects.count() == 0
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
def test_player_canal_sem_campo_de_reproducao_mostra_erro(client, monkeypatch):
    monkeypatch.setattr(
        "player.views.SuperFlixChannelsService",
        FakeSuperFlixChannelsService,
    )

    response = client.get(
        reverse("player:assistir_canal", kwargs={"identificador": "sem-player"})
    )

    assert response.status_code == 200
    assert "Nao foi possivel abrir este canal agora" in response.content.decode()


@pytest.mark.django_db
def test_player_canal_inexistente_retorna_404(client, monkeypatch):
    monkeypatch.setattr(
        "player.views.SuperFlixChannelsService",
        MissingSuperFlixChannelsService,
    )

    response = client.get(
        reverse("player:assistir_canal", kwargs={"identificador": "x"})
    )

    assert response.status_code == 404
    assert "Nao foi possivel abrir este canal agora" in response.content.decode()


@pytest.mark.django_db
@override_settings(
    CHANNELS_BLOCK_ADULT_CONTENT=True,
    CHANNELS_BLOCKED_CATEGORIES=["adulto"],
    CHANNELS_BLOCKED_KEYWORDS=["adulto"],
)
def test_player_canal_adulto_por_url_direta_nao_abre_iframe(client, monkeypatch):
    monkeypatch.setattr(
        "player.views.SuperFlixChannelsService",
        lambda: SuperFlixChannelsService(client=AdultRouteSuperFlixClient()),
    )

    adult_response = client.get(
        reverse("player:assistir_canal", kwargs={"identificador": "adulto-1"})
    )
    normal_response = client.get(
        reverse("player:assistir_canal", kwargs={"identificador": "noticias"})
    )

    assert adult_response.status_code == 404
    assert (
        "https://superflix.test/canal/adulto-1"
        not in adult_response.content.decode()
    )
    assert normal_response.status_code == 200


def test_player_nao_tem_autoplay_automatico_de_proximo_episodio():
    app_js = Path("static/js/app.js").read_text(encoding="utf-8")
    player_template = Path("templates/player/player.html").read_text(encoding="utf-8")

    combined = f"{app_js}\n{player_template}"

    assert "#autoplay" not in combined
    assert "autoplay=1" not in combined
    assert "data-autoplay" not in combined
    assert "window.open" not in combined
    assert "location.href" not in combined


@pytest.mark.django_db
@override_settings(SUPERFLIX_PLAYER_SECURITY_MODE=PROTECTED_MINIMAL_MODE)
def test_player_protected_renderiza_iframe_com_sandbox_seguro(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )
    content = response.content.decode()
    iframe = _iframe_fragment(content)

    assert response.status_code == 200
    assert 'sandbox="allow-scripts allow-same-origin allow-presentation"' in iframe
    assert "allow-scripts" in iframe
    assert "allow-same-origin" in iframe
    assert "allow-presentation" in iframe
    assert "allow-popups" not in iframe
    assert "allow-popups-to-escape-sandbox" not in iframe
    assert "allow-top-navigation" not in iframe
    assert "allow-top-navigation-by-user-activation" not in iframe
    assert "allow-downloads" not in iframe
    assert "allow-modals" not in iframe
    assert f'allow="{IFRAME_ALLOW}"' in iframe
    assert "allowfullscreen" in iframe
    assert 'referrerpolicy="no-referrer"' in iframe
    assert 'title="Reprodutor externo - Filme 550"' in iframe
    assert "Player protegido" not in content


@pytest.mark.django_db
def test_player_mode_query_permite_tentar_modo_protegido(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"}),
        {"player_mode": PROTECTED_MINIMAL_MODE},
    )
    content = response.content.decode()
    iframe = _iframe_fragment(content)

    assert response.status_code == 200
    assert 'sandbox="allow-scripts allow-same-origin allow-presentation"' in iframe
    assert "Voltar ao modo compativel" not in content
    assert f"player_mode={BASELINE_ORIGINAL_MODE}" not in content
    assert f"player_mode={NOLINK_ONLY_MODE}" not in content


@pytest.mark.django_db
@override_settings(SUPERFLIX_PLAYER_SECURITY_MODE=PROTECTED_FORMS_MODE)
def test_player_protected_forms_renderiza_allow_forms(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )
    iframe = _iframe_fragment(response.content.decode())

    assert response.status_code == 200
    assert (
        'sandbox="allow-scripts allow-same-origin allow-presentation allow-forms"'
        in iframe
    )
    assert "allow-forms" in iframe
    assert "allow-popups" not in iframe
    assert "allow-top-navigation" not in iframe


@pytest.mark.django_db
@override_settings(SUPERFLIX_PLAYER_SECURITY_MODE=BASELINE_ORIGINAL_MODE)
def test_player_baseline_original_renderiza_sem_sandbox_e_com_aviso(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "550"})
    )
    content = response.content.decode()
    iframe = _iframe_fragment(content)

    assert response.status_code == 200
    assert "sandbox=" not in iframe
    assert "https://superflix.test/filme/550" in iframe
    assert "#noLink" not in iframe
    assert "Modo original" not in content
    assert "sem sandbox e sem personalizacoes" not in content


@pytest.mark.django_db
def test_player_ids_invalidos_retornam_400(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        InvalidSuperFlixClient,
    )

    filme_response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "bad"})
    )
    tipo_response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": TipoMidia.FILME,
                "external_id": "1399",
                "temporada": 1,
                "episodio": 1,
            },
        )
    )

    assert filme_response.status_code == 400
    assert tipo_response.status_code == 400
    assert "Nao foi possivel iniciar a reproducao" in filme_response.content.decode()


@pytest.mark.django_db
def test_historico_criado_ao_abrir_filme(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "551"})
    )

    assert response.status_code == 200
    historico = HistoricoReproducao.objects.get()
    assert historico.midia.tipo == TipoMidia.FILME
    assert historico.midia.external_id == "551"
    assert historico.temporada is None
    assert historico.episodio is None


@pytest.mark.django_db
def test_progresso_atualizado_sem_duplicacao(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    kwargs = {"tipo": TipoMidia.ANIME, "external_id": "777"}
    primeira_resposta = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={**kwargs, "temporada": 1, "episodio": 2},
        )
    )
    segunda_resposta = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={**kwargs, "temporada": 1, "episodio": 3},
        )
    )

    assert primeira_resposta.status_code == 200
    assert segunda_resposta.status_code == 200
    progresso = ProgressoSerie.objects.get()
    assert progresso.temporada_atual == 1
    assert progresso.episodio_atual == 3
    assert ProgressoSerie.objects.count() == 1
    assert HistoricoReproducao.objects.count() == 2


@pytest.mark.django_db
def test_episode_navigation_destaca_atual_e_monta_anterior_proximo():
    midia = criar_midia(TipoMidia.SERIE, "1000")
    episodes = (
        TmdbEpisode(episode_number=1, season_number=1, name="Piloto"),
        TmdbEpisode(episode_number=2, season_number=1, name="Segundo"),
        TmdbEpisode(episode_number=3, season_number=1, name="Terceiro"),
    )

    navigation = build_episode_navigation(
        midia=midia,
        current_season=1,
        current_episode=2,
        season_episodes=episodes,
        started_episodes={(1, 1), (1, 2)},
    )

    assert navigation.has_metadata is True
    assert navigation.current_episode.name == "Segundo"
    assert navigation.current_episode.is_current is True
    assert navigation.previous_episode.episode_number == 1
    assert navigation.next_episode.episode_number == 3
    assert navigation.episodes[0].is_started is True
    assert navigation.next_episode.player_url_local == "/assistir/serie/1000/1/3/"


@pytest.mark.django_db
def test_episode_navigation_fallback_sem_tmdb_mantem_proximo_manual():
    midia = criar_midia(TipoMidia.ANIME, "1001")

    navigation = build_episode_navigation(
        midia=midia,
        current_season=2,
        current_episode=4,
    )

    assert navigation.has_metadata is False
    assert navigation.previous_episode.episode_number == 3
    assert navigation.next_episode.episode_number == 5
    assert "indisponiveis" in navigation.fallback_message


@pytest.mark.django_db
@override_settings(TMDB_API_TOKEN="", SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS=True)
def test_player_message_diagnostics_nao_ativa_sem_debug(client, monkeypatch, settings):
    settings.DEBUG = False
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": TipoMidia.ANIME,
                "external_id": "777",
                "temporada": 1,
                "episodio": 2,
            },
        )
    )

    assert response.status_code == 200
    assert "data-superflix-player" in response.content.decode()
    assert "data-message-diagnostics" not in response.content.decode()


@pytest.mark.django_db
@override_settings(TMDB_API_TOKEN="", SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS=True)
def test_player_message_diagnostics_ativa_em_debug(client, monkeypatch, settings):
    settings.DEBUG = True
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )

    response = client.get(
        reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": TipoMidia.ANIME,
                "external_id": "777",
                "temporada": 1,
                "episodio": 2,
            },
        )
    )

    assert response.status_code == 200
    assert 'data-message-diagnostics="true"' in response.content.decode()


@pytest.mark.django_db
def test_falha_de_metadados_nao_impede_player_valido(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    Midia.objects.create(
        tipo=TipoMidia.FILME,
        provider="superflix",
        external_id="552",
        id_type=TipoIdentificador.TMDB,
    )

    response = client.get(
        reverse("player:assistir_filme", kwargs={"external_id": "552"})
    )

    assert response.status_code == 200
    assert "https://superflix.test/filme/552#noLink" in response.content.decode()


@pytest.mark.django_db
def test_historico_consolida_acessos_repetidos(client, monkeypatch):
    monkeypatch.setattr(
        "player.providers.superflix_embed.SuperFlixClient",
        FakeSuperFlixClient,
    )
    url = reverse("player:assistir_filme", kwargs={"external_id": "900"})

    primeira_resposta = client.get(url)
    segunda_resposta = client.get(url)

    assert primeira_resposta.status_code == 200
    assert segunda_resposta.status_code == 200
    assert HistoricoReproducao.objects.count() == 1


@pytest.mark.django_db
def test_historico_ordenado_do_mais_recente(client):
    antigo = criar_midia(TipoMidia.FILME, "901")
    recente = criar_midia(TipoMidia.FILME, "902")
    row_antigo = HistoricoReproducao.objects.create(midia=antigo)
    row_recente = HistoricoReproducao.objects.create(midia=recente)
    HistoricoReproducao.objects.filter(pk=row_antigo.pk).update(
        acessado_em=timezone.now() - timezone.timedelta(days=1)
    )
    HistoricoReproducao.objects.filter(pk=row_recente.pk).update(
        acessado_em=timezone.now()
    )

    response = client.get(reverse("player:historico"))

    content = response.content.decode()
    assert response.status_code == 200
    assert content.index("902") < content.index("901")


@pytest.mark.django_db
def test_continuar_assistindo_exibe_retomada_de_episodio(client):
    midia = criar_midia(TipoMidia.SERIE, "903")
    ProgressoSerie.objects.create(
        midia=midia,
        temporada_atual=4,
        episodio_atual=7,
    )

    response = client.get(reverse("player:continuar_assistindo"))

    content = response.content.decode()
    assert response.status_code == 200
    assert "Retomar T4E7" in content
    assert reverse(
        "player:assistir_episodio",
        kwargs={
            "tipo": TipoMidia.SERIE,
            "external_id": "903",
            "temporada": 4,
            "episodio": 7,
        },
    ) in content


@pytest.mark.django_db
def test_continuar_assistindo_exibe_filme_recente(client):
    midia = criar_midia(TipoMidia.FILME, "904")
    HistoricoReproducao.objects.create(midia=midia)

    response = client.get(reverse("player:continuar_assistindo"))

    content = response.content.decode()
    assert response.status_code == 200
    assert "Retomar filme" in content
    assert reverse("player:assistir_filme", kwargs={"external_id": "904"}) in content


@pytest.mark.django_db
def test_remocao_individual_do_historico(client):
    midia = criar_midia(TipoMidia.FILME, "905")
    row = HistoricoReproducao.objects.create(midia=midia)

    response = client.post(
        reverse("player:remover_historico", kwargs={"historico_id": row.id})
    )

    assert response.status_code == 302
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
def test_remocao_individual_htmx_renderiza_lista(client):
    midia = criar_midia(TipoMidia.FILME, "906")
    row = HistoricoReproducao.objects.create(midia=midia)

    response = client.post(
        reverse("player:remover_historico", kwargs={"historico_id": row.id}),
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "historico-list" in response.content.decode()
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
def test_limpeza_do_historico(client):
    HistoricoReproducao.objects.create(midia=criar_midia(TipoMidia.FILME, "907"))
    HistoricoReproducao.objects.create(midia=criar_midia(TipoMidia.FILME, "908"))

    response = client.post(reverse("player:limpar_historico"))

    assert response.status_code == 302
    assert HistoricoReproducao.objects.count() == 0


@pytest.mark.django_db
def test_reinicio_de_progresso(client):
    midia = criar_midia(TipoMidia.ANIME, "909")
    ProgressoSerie.objects.create(
        midia=midia,
        temporada_atual=1,
        episodio_atual=8,
    )

    response = client.post(
        reverse("player:reiniciar_progresso", kwargs={"midia_id": midia.id})
    )

    assert response.status_code == 302
    assert ProgressoSerie.objects.count() == 0
