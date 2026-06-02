"""Embedded player views."""

from dataclasses import dataclass

from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from catalogo.models import Midia, ProviderCatalogo, TipoIdentificador, TipoMidia
from integracoes.exceptions import (
    SuperFlixValidationError,
    TmdbConnectionError,
    TmdbHTTPError,
    TmdbResponseError,
    TmdbTimeoutError,
    TmdbValidationError,
)
from integracoes.messages import tmdb_message
from integracoes.services.superflix_channels import SuperFlixChannelsService
from integracoes.services.tmdb_client import TmdbClient
from player.episode_navigation import EpisodeNavigation, build_episode_navigation
from player.models import (
    HistoricoReproducao,
    PlayerFeedback,
    PreferenciaReproducao,
    ProgressoSerie,
    ProviderReproducao,
)
from player.playback_resolver import PlaybackResolution, PlaybackResolver
from player.provider_registry import ProviderRegistry
from player.providers.superflix_embed import (
    BASELINE_ORIGINAL_MODE,
    IFRAME_ALLOW,
    NOLINK_ONLY_MODE,
    PROTECTED_FORMS_MODE,
    PROTECTED_MINIMAL_MODE,
    SUPPORTED_MODES,
)
from player.season_navigation import SeasonSelection, get_available_seasons
from player.services import (
    atualizar_progresso_episodico,
    continuar_assistindo_items,
    historico_rows,
    registrar_reproducao,
)

EPISODIC_TYPES = {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}


@dataclass(frozen=True, slots=True)
class PlayerContext:
    title: str
    iframe_url: str
    detail_url: str
    iframe_allow: str
    iframe_sandbox: str
    iframe_referrer_policy: str
    security_label: str
    security_message: str
    security_mode: str
    is_legacy_embed: bool
    original_url: str
    compatible_url: str
    protected_url: str
    protected_forms_url: str
    tipo: str
    type_label: str
    external_id: str
    provider_id: str = "superflix"
    provider_name: str = "SuperFlix"
    choose_provider_url: str = ""
    has_provider_alternatives: bool = False
    feedback_url: str = ""
    temporada: int | None = None
    episodio: int | None = None
    episode_navigation: EpisodeNavigation | None = None
    season_selection: SeasonSelection | None = None
    episode_metadata_message: str = ""
    message_diagnostics_enabled: bool = False


def assistir_filme(request, external_id: str):
    resolution = _playback_resolver(request).resolve(
        media_type=TipoMidia.FILME,
        external_id=external_id,
    )
    if resolution.should_select_provider:
        return _render_provider_selection(request, resolution)
    provider_id = (
        resolution.default_provider.provider_id
        if resolution.default_provider
        else "superflix"
    )
    return _render_movie_provider(request, provider_id, external_id, resolution)


def escolher_filme(request, external_id: str):
    resolution = _playback_resolver(request).resolve(
        media_type=TipoMidia.FILME,
        external_id=external_id,
    )
    return _render_provider_selection(request, resolution)


def assistir_filme_provider(request, provider_id: str, external_id: str):
    resolution = _playback_resolver(request).resolve(
        media_type=TipoMidia.FILME,
        external_id=external_id,
    )
    return _render_movie_provider(request, provider_id, external_id, resolution)


def _render_movie_provider(
    request,
    provider_id: str,
    external_id: str,
    resolution: PlaybackResolution | None = None,
):
    provider = _provider_or_none(request, provider_id)
    if provider is None:
        return _provider_error_response(
            request,
            "Esta opcao de reproducao nao esta disponivel.",
        )

    try:
        embed = provider.movie_embed(external_id)
    except (SuperFlixValidationError, ValueError) as exc:
        return _invalid_player_response(request, str(exc))

    _save_provider_preference_if_requested(
        request,
        tipo=TipoMidia.FILME,
        external_id=external_id,
        provider_id=provider_id,
    )
    midia = _get_or_create_midia(TipoMidia.FILME, external_id)
    registrar_reproducao(midia=midia, origem=_origin_for_provider(provider_id))
    resolution = resolution or _playback_resolver(request).resolve(
        media_type=TipoMidia.FILME,
        external_id=external_id,
    )

    context = PlayerContext(
        title=midia.titulo or f"Filme {external_id}",
        iframe_url=embed.url,
        detail_url=reverse(
            "catalogo:detalhe",
            kwargs={"tipo": TipoMidia.FILME, "external_id": external_id},
        ),
        iframe_allow=embed.allow,
        iframe_sandbox=embed.sandbox,
        iframe_referrer_policy=embed.referrer_policy,
        security_label=getattr(embed, "label", ""),
        security_message=getattr(embed, "message", ""),
        security_mode=getattr(embed, "security_mode", ""),
        is_legacy_embed=getattr(embed, "is_legacy", False),
        original_url=_mode_url(request, BASELINE_ORIGINAL_MODE),
        compatible_url=_mode_url(request, NOLINK_ONLY_MODE),
        protected_url=_mode_url(request, PROTECTED_MINIMAL_MODE),
        protected_forms_url=_mode_url(request, PROTECTED_FORMS_MODE),
        tipo=TipoMidia.FILME,
        type_label=_tipo_label(TipoMidia.FILME),
        external_id=external_id,
        provider_id=embed.provider_id,
        provider_name=embed.display_name,
        choose_provider_url=reverse(
            "player:escolher_filme",
            kwargs={"external_id": external_id},
        ),
        has_provider_alternatives=resolution.has_alternatives,
        feedback_url=reverse("player:feedback_player"),
    )
    return render(request, "player/player.html", {"player": context})


def assistir_episodio(
    request,
    tipo: str,
    external_id: str,
    temporada: int,
    episodio: int,
):
    if tipo not in EPISODIC_TYPES:
        return _invalid_player_response(request, "Tipo episodico invalido.")

    resolution = _playback_resolver(request).resolve(
        media_type=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
    )
    if resolution.should_select_provider:
        return _render_provider_selection(request, resolution)
    provider_id = (
        resolution.default_provider.provider_id
        if resolution.default_provider
        else "superflix"
    )
    return _render_episode_provider(
        request,
        provider_id,
        tipo,
        external_id,
        temporada,
        episodio,
        resolution,
    )


def escolher_episodio(
    request,
    tipo: str,
    external_id: str,
    temporada: int,
    episodio: int,
):
    if tipo not in EPISODIC_TYPES:
        return _invalid_player_response(request, "Tipo episodico invalido.")
    resolution = _playback_resolver(request).resolve(
        media_type=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
    )
    return _render_provider_selection(request, resolution)


def assistir_episodio_provider(
    request,
    provider_id: str,
    tipo: str,
    external_id: str,
    temporada: int,
    episodio: int,
):
    if tipo not in EPISODIC_TYPES:
        return _invalid_player_response(request, "Tipo episodico invalido.")
    resolution = _playback_resolver(request).resolve(
        media_type=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
    )
    return _render_episode_provider(
        request,
        provider_id,
        tipo,
        external_id,
        temporada,
        episodio,
        resolution,
    )


def _render_episode_provider(
    request,
    provider_id: str,
    tipo: str,
    external_id: str,
    temporada: int,
    episodio: int,
    resolution: PlaybackResolution | None = None,
):
    provider = _provider_or_none(request, provider_id)
    if provider is None:
        return _provider_error_response(
            request,
            "Esta opcao de reproducao nao esta disponivel.",
        )

    try:
        embed = provider.episode_embed(
            external_id,
            season=temporada,
            episode=episodio,
        )
    except (SuperFlixValidationError, ValueError) as exc:
        return _invalid_player_response(request, str(exc))

    _save_provider_preference_if_requested(
        request,
        tipo=tipo,
        external_id=external_id,
        provider_id=provider_id,
    )
    midia = _get_or_create_midia(tipo, external_id)
    registrar_reproducao(
        midia=midia,
        temporada=temporada,
        episodio=episodio,
        origem=_origin_for_provider(provider_id),
    )
    atualizar_progresso_episodico(
        midia=midia,
        temporada=temporada,
        episodio=episodio,
    )
    episode_navigation, episode_metadata_message = _build_episode_player_navigation(
        midia=midia,
        temporada=temporada,
        episodio=episodio,
    )
    season_selection = get_available_seasons(
        midia=midia,
        current_season=temporada,
    )
    if season_selection.message and not episode_metadata_message:
        episode_metadata_message = season_selection.message
    resolution = resolution or _playback_resolver(request).resolve(
        media_type=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
    )

    context = PlayerContext(
        title=midia.titulo or f"{_tipo_label(tipo)} {external_id}",
        iframe_url=embed.url,
        detail_url=reverse(
            "catalogo:detalhe",
            kwargs={"tipo": tipo, "external_id": external_id},
        ),
        iframe_allow=embed.allow,
        iframe_sandbox=embed.sandbox,
        iframe_referrer_policy=embed.referrer_policy,
        security_label=getattr(embed, "label", ""),
        security_message=getattr(embed, "message", ""),
        security_mode=getattr(embed, "security_mode", ""),
        is_legacy_embed=getattr(embed, "is_legacy", False),
        original_url=_mode_url(request, BASELINE_ORIGINAL_MODE),
        compatible_url=_mode_url(request, NOLINK_ONLY_MODE),
        protected_url=_mode_url(request, PROTECTED_MINIMAL_MODE),
        protected_forms_url=_mode_url(request, PROTECTED_FORMS_MODE),
        tipo=tipo,
        type_label=_tipo_label(tipo),
        external_id=external_id,
        provider_id=embed.provider_id,
        provider_name=embed.display_name,
        choose_provider_url=reverse(
            "player:escolher_episodio",
            kwargs={
                "tipo": tipo,
                "external_id": external_id,
                "temporada": temporada,
                "episodio": episodio,
            },
        ),
        has_provider_alternatives=resolution.has_alternatives,
        feedback_url=reverse("player:feedback_player"),
        temporada=temporada,
        episodio=episodio,
        episode_navigation=episode_navigation,
        season_selection=season_selection,
        episode_metadata_message=episode_metadata_message,
        message_diagnostics_enabled=settings.SUPERFLIX_ENABLE_MESSAGE_DIAGNOSTICS
        and settings.DEBUG,
    )
    return render(request, "player/player.html", {"player": context})


def assistir_canal(request, identificador: str):
    channel = SuperFlixChannelsService().find_channel(
        identificador,
        force_refresh=_force_refresh(request),
    )
    if channel is None:
        return render(
            request,
            "player/erro_player.html",
            {"message": "Nao foi possivel abrir este canal agora."},
            status=404,
        )
    if not channel.player_url:
        return render(
            request,
            "player/erro_player.html",
            {"message": "Nao foi possivel abrir este canal agora."},
            status=200,
        )

    return render(
        request,
        "player/canal.html",
        {
            "channel": channel,
            "iframe_allow": IFRAME_ALLOW,
            "iframe_referrer_policy": settings.SUPERFLIX_IFRAME_REFERRER_POLICY,
        },
    )


def historico(request):
    rows = historico_rows()
    return render(request, "player/historico.html", {"historico": rows})


def continuar_assistindo(request):
    items = continuar_assistindo_items()
    return render(request, "player/continuar_assistindo.html", {"items": items})


@require_POST
def feedback_player(request):
    tipo = request.POST.get("tipo", "")
    external_id = request.POST.get("external_id", "")
    provider = request.POST.get("provider", "")
    funcionou = request.POST.get("funcionou") == "1"
    temporada = _optional_positive_int(request.POST.get("temporada"))
    episodio = _optional_positive_int(request.POST.get("episodio"))

    if tipo not in TipoMidia.values or provider not in ProviderReproducao.values:
        return _invalid_player_response(request, "Feedback invalido.")

    PlayerFeedback.objects.create(
        tipo=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
        provider=provider,
        funcionou=funcionou,
    )
    messages.success(request, "Obrigado pelo feedback.")
    return redirect(_safe_next_url(request))


@require_POST
def remover_historico(request, historico_id: int):
    row = get_object_or_404(HistoricoReproducao, pk=historico_id)
    row.delete()
    if _is_htmx(request):
        return render(
            request,
            "player/partials/history_list.html",
            {"historico": historico_rows()},
        )

    messages.success(request, "Item removido do historico.")
    return redirect("player:historico")


@require_POST
def limpar_historico(request):
    HistoricoReproducao.objects.all().delete()
    if _is_htmx(request):
        return render(
            request,
            "player/partials/history_list.html",
            {"historico": historico_rows()},
        )

    messages.success(request, "Historico limpo.")
    return redirect("player:historico")


@require_POST
def reiniciar_progresso(request, midia_id: int):
    progresso = get_object_or_404(ProgressoSerie, midia_id=midia_id)
    progresso.delete()
    if _is_htmx(request):
        return render(request, "player/partials/empty.html")

    messages.success(request, "Progresso reiniciado.")
    return redirect("player:continuar_assistindo")


def _get_or_create_midia(tipo: str, external_id: str) -> Midia:
    midia, _created = Midia.objects.get_or_create(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        external_id=external_id,
        tipo=tipo,
    )
    return midia


def _invalid_player_response(request, message: str):
    return render(
        request,
        "player/erro_player.html",
        {"message": message},
        status=400,
    )


def _provider_error_response(request, message: str):
    return render(
        request,
        "player/erro_player.html",
        {"message": message},
        status=400,
    )


def _render_provider_selection(request, resolution: PlaybackResolution):
    midia = Midia.objects.filter(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        external_id=resolution.external_id,
        tipo=resolution.media_type,
    ).first()
    title = (
        midia.titulo
        if midia and midia.titulo
        else f"{_tipo_label(resolution.media_type)} {resolution.external_id}"
    )
    return render(
        request,
        "player/escolher_provider.html",
        {
            "title": title,
            "resolution": resolution,
            "providers": [
                _provider_option_context(resolution, provider)
                for provider in resolution.selectable_providers
            ],
            "detail_url": reverse(
                "catalogo:detalhe",
                kwargs={
                    "tipo": resolution.media_type,
                    "external_id": resolution.external_id,
                },
            ),
        },
    )


def _provider_option_context(
    resolution: PlaybackResolution,
    provider,
) -> dict[str, object]:
    if resolution.media_type == TipoMidia.FILME:
        url = reverse(
            "player:assistir_filme_provider",
            kwargs={
                "provider_id": provider.provider_id,
                "external_id": resolution.external_id,
            },
        )
    else:
        url = reverse(
            "player:assistir_episodio_provider",
            kwargs={
                "provider_id": provider.provider_id,
                "tipo": resolution.media_type,
                "external_id": resolution.external_id,
                "temporada": resolution.temporada or 1,
                "episodio": resolution.episodio or 1,
            },
        )
    return {
        "provider": provider,
        "url": url,
        "is_default": bool(
            resolution.default_provider
            and provider.provider_id == resolution.default_provider.provider_id
        ),
    }


def _save_provider_preference_if_requested(
    request,
    *,
    tipo: str,
    external_id: str,
    provider_id: str,
) -> None:
    if request.method != "POST" or request.POST.get("prefer_player") != "1":
        return
    if tipo not in TipoMidia.values or provider_id not in ProviderReproducao.values:
        return
    PreferenciaReproducao.objects.update_or_create(
        tipo=tipo,
        external_id=str(external_id),
        defaults={"provider": provider_id},
    )


def _optional_positive_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _safe_next_url(request) -> str:
    next_url = (
        request.POST.get("next")
        or request.META.get("HTTP_REFERER")
        or request.path
    )
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return request.path


def _playback_resolver(request) -> PlaybackResolver:
    return PlaybackResolver(
        registry=ProviderRegistry(superflix_security_mode=_requested_player_mode(request))
    )


def _provider_or_none(request, provider_id: str):
    return ProviderRegistry(
        superflix_security_mode=_requested_player_mode(request)
    ).get(provider_id)


def _origin_for_provider(provider_id: str) -> str:
    mapping = {
        "pomfy": "pomfy_iframe",
        "betterflix": "betterflix_iframe",
        "superflix": "superflix_iframe",
    }
    return mapping.get(provider_id, "superflix_iframe")


def _tipo_label(tipo: str) -> str:
    return dict(TipoMidia.choices).get(tipo, tipo.title())


def _build_episode_player_navigation(
    *,
    midia: Midia,
    temporada: int,
    episodio: int,
) -> tuple[EpisodeNavigation, str]:
    season_episodes = ()
    next_season_episodes = ()
    message = ""
    started_episodes = set(
        HistoricoReproducao.objects.filter(
            midia=midia,
            temporada=temporada,
            episodio__isnull=False,
        ).values_list("temporada", "episodio")
    )

    tmdb_client = TmdbClient()
    if tmdb_client.is_available:
        try:
            season_result = tmdb_client.get_cached_season_details(midia, temporada)
            if season_result.available:
                season_episodes = season_result.episodes
                if _is_last_known_episode(season_episodes, episodio):
                    next_season_result = tmdb_client.get_cached_season_details(
                        midia,
                        temporada + 1,
                    )
                    if next_season_result.available:
                        next_season_episodes = next_season_result.episodes
            else:
                message = season_result.reason
        except (
            TmdbConnectionError,
            TmdbHTTPError,
            TmdbResponseError,
            TmdbTimeoutError,
            TmdbValidationError,
        ) as exc:
            message = tmdb_message(exc)
    else:
        message = "Detalhes dos episodios indisponiveis no momento."

    navigation = build_episode_navigation(
        midia=midia,
        current_season=temporada,
        current_episode=episodio,
        season_episodes=season_episodes,
        next_season_episodes=next_season_episodes,
        started_episodes=started_episodes,
    )
    return navigation, message or navigation.fallback_message


def _is_last_known_episode(season_episodes, episode_number: int) -> bool:
    if not season_episodes:
        return False
    return episode_number >= max(episode.episode_number for episode in season_episodes)


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _force_refresh(request) -> bool:
    return request.GET.get("refresh") == "1"


def _requested_player_mode(request) -> str | None:
    mode = request.GET.get("player_mode", "").strip().lower()
    if mode in SUPPORTED_MODES:
        return mode
    return None


def _mode_url(request, mode: str) -> str:
    query = request.GET.copy()
    query["player_mode"] = mode
    return f"{request.path}?{query.urlencode()}"
