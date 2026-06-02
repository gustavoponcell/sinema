"""Local DEBUG-only diagnostic views for Sinema."""

from __future__ import annotations

import time
from dataclasses import asdict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalogo.models import (
    CacheCatalogo,
    CacheMetadata,
    CachePesquisa,
    CacheTemporada,
    Midia,
    ProviderCatalogo,
    TipoIdentificador,
    TipoMidia,
)
from catalogo.services.search_index import (
    SearchIndexService,
    normalize_query_text,
    normalize_search_text,
)
from catalogo.services.search_service import CatalogSearchService
from integracoes.exceptions import TmdbError
from integracoes.services.superflix_channels import SuperFlixChannelsService
from integracoes.services.tmdb_client import TmdbClient
from player.models import HistoricoReproducao, ProgressoSerie
from player.playback_resolver import PlaybackResolver
from player.provider_badges import ProviderBadgeService
from player.provider_registry import ProviderRegistry

SENSITIVE_QUERY_KEYS = {"key", "app_id", "token", "api_key", "authorization"}


def dashboard(request):
    _debug_only()
    return render(
        request,
        "core/debug/dashboard.html",
        {
            "tmdb_configured": bool(settings.TMDB_API_TOKEN),
            "log_path": settings.LOG_DIR / "cinelocal.log",
            "cache_groups": _cache_groups(),
            "config_rows": _safe_config_rows(),
            "counts": {
                "midias": Midia.objects.count(),
                "catalogo": CacheCatalogo.objects.count(),
                "pesquisa": CachePesquisa.objects.count(),
                "metadata": CacheMetadata.objects.count(),
                "temporadas": CacheTemporada.objects.count(),
            },
        },
    )


def providers(request, tipo: str, external_id: str, temporada=None, episodio=None):
    _debug_only()
    resolution = PlaybackResolver().resolve(
        media_type=tipo,
        external_id=external_id,
        temporada=temporada,
        episodio=episodio,
    )
    registry = ProviderRegistry()
    provider_rows = []
    for availability in resolution.providers:
        provider = registry.get(availability.provider_id)
        provider_rows.append(
            {
                "availability": availability,
                "availability_dict": asdict(availability),
                "iframe": _provider_iframe_debug(
                    provider,
                    tipo=tipo,
                    external_id=external_id,
                    temporada=temporada,
                    episodio=episodio,
                ),
            }
        )

    return render(
        request,
        "core/debug/providers.html",
        {
            "tipo": tipo,
            "external_id": external_id,
            "temporada": temporada,
            "episodio": episodio,
            "resolution": resolution,
            "provider_rows": provider_rows,
            "history_count": HistoricoReproducao.objects.count(),
            "progress_count": ProgressoSerie.objects.count(),
        },
    )


def search(request):
    _debug_only()
    query = request.GET.get("q", "").strip()
    context = {
        "query": query,
        "normalized_query": normalize_query_text(query),
        "normalized_cache_query": normalize_search_text(query),
        "local_results": [],
        "cache_hit": False,
        "cache_key": "",
        "outcome": None,
        "timings": {},
        "provider_badges": [],
        "pagination": {
            "page": request.GET.get("page", "1"),
            "page_size": settings.SEARCH_PAGE_SIZE,
        },
    }
    if not query:
        return render(request, "core/debug/search.html", context)

    service = CatalogSearchService(limit=settings.SEARCH_RESULT_LIMIT)
    started = time.perf_counter()
    local_started = time.perf_counter()
    local_results = SearchIndexService(limit=settings.SEARCH_RESULT_LIMIT).search(query)
    context["local_results"] = local_results
    context["timings"]["local_ms"] = _elapsed_ms(local_started)

    cache_started = time.perf_counter()
    cache_key = service._cache_key(context["normalized_cache_query"])
    valid_cache = CachePesquisa.objects.filter(
        cache_key=cache_key,
        expiracao__gt=timezone.now(),
    ).first()
    context["cache_key"] = cache_key
    context["cache_hit"] = valid_cache is not None
    context["timings"]["cache_ms"] = _elapsed_ms(cache_started)

    outcome_started = time.perf_counter()
    outcome = service.search(query, force_refresh=request.GET.get("refresh") == "1")
    context["outcome"] = outcome
    context["timings"]["service_ms"] = _elapsed_ms(outcome_started)
    context["timings"]["total_ms"] = _elapsed_ms(started)
    context["tmdb_used"] = outcome.source == "tmdb_intersection"
    context["superflix_fallback_used"] = outcome.source == "remote_superflix"
    context["provider_badges"] = _badges_for_items(
        outcome.items[: settings.SEARCH_PAGE_SIZE]
    )
    return render(request, "core/debug/search.html", context)


def cache(request):
    _debug_only()
    now = timezone.now()
    return render(
        request,
        "core/debug/cache.html",
        {
            "groups": _cache_groups(),
            "valid_catalog": CacheCatalogo.objects.filter(expiracao__gt=now).count(),
            "expired_catalog": CacheCatalogo.objects.filter(expiracao__lte=now).count(),
            "valid_search": CachePesquisa.objects.filter(expiracao__gt=now).count(),
            "expired_search": CachePesquisa.objects.filter(expiracao__lte=now).count(),
            "valid_metadata": CacheMetadata.objects.filter(expiracao__gt=now).count(),
            "expired_metadata": CacheMetadata.objects.filter(
                expiracao__lte=now
            ).count(),
            "valid_seasons": CacheTemporada.objects.filter(expiracao__gt=now).count(),
            "expired_seasons": CacheTemporada.objects.filter(
                expiracao__lte=now
            ).count(),
        },
    )


@require_POST
def clear_cache(request):
    _debug_only()
    target = request.POST.get("target", "")
    deleted = 0
    if target == "busca":
        deleted = CachePesquisa.objects.all().delete()[0]
    elif target == "metadados":
        deleted = CacheMetadata.objects.all().delete()[0]
        deleted += CacheTemporada.objects.all().delete()[0]
    elif target == "catalogo":
        deleted = CacheCatalogo.objects.filter(
            cache_key__startswith="superflix:catalog:"
        ).delete()[0]
    elif target == "providers":
        deleted = CacheCatalogo.objects.filter(
            cache_key__startswith="pomfy:"
        ).delete()[0]
        deleted += CacheCatalogo.objects.filter(
            cache_key__startswith="betterflix:"
        ).delete()[0]
    elif target == "canais":
        deleted = CacheCatalogo.objects.filter(
            cache_key__startswith="superflix:channels:"
        ).delete()[0]
    return redirect(f"{reverse('sinema_debug:cache')}?cleared={deleted}")


def channels(request):
    _debug_only()
    service = SuperFlixChannelsService()
    channel_cache = (
        CacheCatalogo.objects.filter(cache_key__startswith="superflix:channels:list:")
        .order_by("-atualizado_em")
        .first()
    )
    category_cache = CacheCatalogo.objects.filter(
        cache_key="superflix:channels:categories"
    ).first()
    channel_stats = _channel_cache_stats(service, channel_cache)
    category_stats = _category_cache_stats(service, category_cache)
    return render(
        request,
        "core/debug/channels.html",
        {
            "channel_cache": channel_cache,
            "category_cache": category_cache,
            "channel_stats": channel_stats,
            "category_stats": category_stats,
            "adult_filter_enabled": settings.CHANNELS_BLOCK_ADULT_CONTENT,
            "api_status": "nao consultada automaticamente",
        },
    )


def tmdb(request, tipo: str, external_id: str):
    _debug_only()
    midia = Midia.objects.filter(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        tipo=tipo,
        external_id=external_id,
    ).first()
    cache_row = None
    if midia is not None:
        cache_row = (
            CacheMetadata.objects.filter(midia=midia)
            .order_by("-atualizado_em")
            .first()
        )

    result = None
    error = ""
    if not settings.TMDB_API_TOKEN:
        error = "TMDB_API_TOKEN nao configurado."
    elif tipo not in TipoMidia.values:
        error = "Tipo invalido."
    else:
        try:
            result = TmdbClient().get_details(external_id, tipo)
        except TmdbError as exc:
            error = type(exc).__name__

    return render(
        request,
        "core/debug/tmdb.html",
        {
            "tipo": tipo,
            "external_id": external_id,
            "midia": midia,
            "cache_row": cache_row,
            "result": result,
            "error": error,
            "tmdb_configured": bool(settings.TMDB_API_TOKEN),
        },
    )


def _debug_only() -> None:
    if not settings.DEBUG:
        raise Http404


def _safe_config_rows() -> list[tuple[str, object]]:
    keys = (
        "DEBUG",
        "SUPERFLIX_BASE_URL",
        "SUPERFLIX_CATALOG_CACHE_MINUTES",
        "SUPERFLIX_SEARCH_TIMEOUT_SECONDS",
        "SUPERFLIX_CHANNELS_CACHE_MINUTES",
        "TMDB_LANGUAGE",
        "TMDB_REGION",
        "TMDB_CACHE_TTL_HOURS",
        "SEARCH_PAGE_SIZE",
        "SEARCH_MIN_QUERY_LENGTH",
        "CHANNELS_BLOCK_ADULT_CONTENT",
        "POMFY_ENABLED",
        "BETTERFLIX_ENABLED",
        "BETTERFLIX_SHOW_UNKNOWN_PROVIDER",
        "DEFAULT_PLAYBACK_PROVIDER",
        "PROVIDER_PRIORITY",
        "SUPERFLIX_PLAYER_SECURITY_MODE",
        "SUPERFLIX_IFRAME_REFERRER_POLICY",
    )
    return [(key, getattr(settings, key, "")) for key in keys]


def _cache_groups() -> list[dict[str, object]]:
    now = timezone.now()
    groups = [
        (
            "SuperFlix catalogo",
            CacheCatalogo.objects.filter(cache_key__startswith="superflix:catalog:"),
        ),
        ("Pomfy listas", CacheCatalogo.objects.filter(cache_key__startswith="pomfy:")),
        (
            "BetterFlix recentes",
            CacheCatalogo.objects.filter(cache_key__startswith="betterflix:"),
        ),
        (
            "Canais",
            CacheCatalogo.objects.filter(cache_key__startswith="superflix:channels:"),
        ),
        ("Busca", CachePesquisa.objects.all()),
        ("Metadados", CacheMetadata.objects.all()),
        ("Temporadas", CacheTemporada.objects.all()),
    ]
    rows = []
    for label, queryset in groups:
        latest = queryset.order_by("-atualizado_em").first()
        valid = queryset.filter(expiracao__gt=now).count()
        expired = queryset.filter(expiracao__lte=now).count()
        rows.append(
            {
                "label": label,
                "total": queryset.count(),
                "valid": valid,
                "expired": expired,
                "latest": latest,
                "status": "valido" if valid else ("expirado" if expired else "vazio"),
            }
        )
    return rows


def _provider_iframe_debug(provider, *, tipo, external_id, temporada, episodio):
    if provider is None:
        return {"error": "Provider desabilitado."}
    try:
        if tipo == TipoMidia.FILME:
            embed = provider.movie_embed(external_id)
        elif temporada is not None and episodio is not None:
            embed = provider.episode_embed(
                external_id,
                season=temporada,
                episode=episodio,
            )
        else:
            return {
                "allow": provider.get_iframe_allow(),
                "referrer_policy": provider.get_referrer_policy(),
                "sandbox": provider.get_sandbox(),
                "error": "Informe temporada e episodio para montar iframe.",
            }
    except Exception as exc:
        return {
            "allow": provider.get_iframe_allow(),
            "referrer_policy": provider.get_referrer_policy(),
            "sandbox": provider.get_sandbox(),
            "error": type(exc).__name__,
        }
    return {
        "url": _mask_url(embed.url),
        "allow": embed.allow,
        "referrer_policy": embed.referrer_policy,
        "sandbox": embed.sandbox,
        "has_key": (
            bool(settings.BETTERFLIX_B2B_KEY)
            if provider.provider_id == "betterflix"
            else False
        ),
        "has_app_id": (
            bool(settings.BETTERFLIX_APP_ID)
            if provider.provider_id == "betterflix"
            else False
        ),
    }


def _mask_url(url: str) -> str:
    parsed = urlsplit(url)
    params = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        params.append((key, "***" if key.lower() in SENSITIVE_QUERY_KEYS else value))
    return urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urlencode(params),
            parsed.fragment,
        )
    )


def _badges_for_items(items):
    service = ProviderBadgeService(remote_lookup=False)
    rows = []
    for item in items:
        rows.append(
            {
                "item": item,
                "badges": service.badges_for_media(
                    media_type=item.media_type,
                    external_id=item.external_id,
                    season=1 if item.media_type != TipoMidia.FILME else None,
                    episode=1 if item.media_type != TipoMidia.FILME else None,
                ),
            }
        )
    return rows


def _channel_cache_stats(service, cache):
    if cache is None:
        return {"before": 0, "after": 0, "blocked": 0, "valid": False}
    try:
        before_items = service._channels_from_payload(cache.payload_json)
        after_items = service._filter_channels(before_items)
    except Exception as exc:
        return {
            "before": 0,
            "after": 0,
            "blocked": 0,
            "valid": False,
            "error": type(exc).__name__,
        }
    return {
        "before": len(before_items),
        "after": len(after_items),
        "blocked": len(before_items) - len(after_items),
        "valid": True,
    }


def _category_cache_stats(service, cache):
    if cache is None:
        return {"before": 0, "after": 0, "blocked": 0, "valid": False}
    try:
        before_items = service._categories_from_payload(cache.payload_json)
        after_items = service._filter_categories(before_items)
    except Exception as exc:
        return {
            "before": 0,
            "after": 0,
            "blocked": 0,
            "valid": False,
            "error": type(exc).__name__,
        }
    return {
        "before": len(before_items),
        "after": len(after_items),
        "blocked": len(before_items) - len(after_items),
        "valid": True,
    }


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
