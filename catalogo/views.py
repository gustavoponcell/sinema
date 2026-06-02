"""Catalog views backed by SuperFlix and optional TMDB metadata."""

import logging
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from biblioteca.selectors import (
    build_media_context,
    build_media_context_from_midia,
    library_state_map_for_references,
)
from catalogo.models import Midia, ProviderCatalogo, TipoIdentificador, TipoMidia
from catalogo.services.channel_categories import slugify_channel_category
from catalogo.services.metadata_enrichment import VisibleMetadataEnricher
from catalogo.services.search_service import CatalogSearchService
from integracoes.dto import SuperFlixMediaItem, TmdbMetadata
from integracoes.exceptions import SuperFlixError, TmdbError
from integracoes.messages import superflix_message, tmdb_message
from integracoes.services.superflix_catalog_service import SuperFlixCatalogService
from integracoes.services.superflix_channels import SuperFlixChannelsService
from integracoes.services.superflix_client import SuperFlixClient
from integracoes.services.tmdb_client import TmdbClient
from player.provider_badges import ProviderBadgeService
from player.services import continuar_assistindo_items

perf_logger = logging.getLogger("catalogo.performance")

HOME_LIMIT = 6
PAGE_LIMIT = settings.SEARCH_PAGE_SIZE
SEARCH_FETCH_LIMIT = settings.SEARCH_PAGE_SIZE * settings.SEARCH_MAX_PROVIDER_PAGES
CHANNEL_PAGE_LIMIT = settings.CHANNELS_PAGE_SIZE
CHANNEL_FETCH_LIMIT = settings.CHANNELS_PAGE_SIZE * settings.CHANNELS_MAX_PROVIDER_PAGES
HOME_FEATURED_HERO = {
    "title": "S de São Paulo",
    "subtitle": (
        "Em uma São Paulo onde o amor virou lenda urbana, um herói improvável "
        "atravessa becos, avenidas e estações vazias enfrentando o crime do "
        "jeito mais estranho possível: usando duas bermudas, um guarda-chuva e "
        "uma coragem que ninguém consegue explicar."
    ),
    "poster_url": "/static/img/hero/s-de-sao-paulo-poster.png",
    "backdrop_url": "/static/img/hero/s-de-sao-paulo-poster.png",
    "badge_label": "Especial do Sínema",
    "primary_label": "Explorar catálogo",
}
VALID_TYPES = {
    TipoMidia.FILME: {
        "title": "Filmes",
        "section_title": "Filmes disponiveis",
        "client_method": "list_movies",
        "url_name": "catalogo:filmes",
    },
    TipoMidia.SERIE: {
        "title": "Series",
        "section_title": "Series disponiveis",
        "client_method": "list_series",
        "url_name": "catalogo:series",
    },
    TipoMidia.ANIME: {
        "title": "Animes",
        "section_title": "Animes disponiveis",
        "client_method": "list_animes",
        "url_name": "catalogo:animes",
    },
    TipoMidia.DORAMA: {
        "title": "Doramas",
        "section_title": "Doramas disponiveis",
        "client_method": "list_doramas",
        "url_name": "catalogo:doramas",
    },
}


@dataclass(frozen=True, slots=True)
class CatalogSection:
    title: str
    subtitle: str
    url: str
    items: list[dict[str, Any]]
    error: str = ""
    cached: bool = False


def home(request):
    started = time.perf_counter()
    service = SuperFlixCatalogService(client=SuperFlixClient())
    tmdb_client = TmdbClient()
    enricher = VisibleMetadataEnricher(tmdb_client=tmdb_client)
    sections = []
    force_refresh = _force_refresh(request)
    for media_type, config in VALID_TYPES.items():
        sections.append(
            _build_home_section(
                request,
                service,
                enricher,
                media_type,
                config,
                force_refresh=force_refresh,
            )
        )
    response = render(
        request,
        "catalogo/home.html",
        {
            "sections": sections,
            "continue_items": continuar_assistindo_items(limit=6),
            "tmdb_available": tmdb_client.is_available,
            "hero": {
                **HOME_FEATURED_HERO,
                "primary_url": reverse("catalogo:filmes"),
            },
        },
    )
    _log_route("catalogo.home", started, items=sum(len(s.items) for s in sections))
    return response


def filmes(request):
    return _catalog_page(request, TipoMidia.FILME)


def series(request):
    return _catalog_page(request, TipoMidia.SERIE)


def animes(request):
    return _catalog_page(request, TipoMidia.ANIME)


def doramas(request):
    return _catalog_page(request, TipoMidia.DORAMA)


def canais(request):
    return _channels_page(request)


def buscar_canais(request):
    query = request.GET.get("q", "").strip()
    url = reverse("catalogo:canais")
    if query:
        return redirect(f"{url}?q={query}")
    return redirect(url)


def canais_categoria(request, slug_ou_nome: str):
    return _channels_page(request, forced_genre=slug_ou_nome)


def buscar(request):
    started = time.perf_counter()
    query = request.GET.get("q", "").strip()
    items = []
    error = ""
    warning = ""
    searched = bool(query)
    tmdb_available = bool(settings.TMDB_API_TOKEN)

    if searched:
        outcome = CatalogSearchService(
            superflix_client=SuperFlixClient(
                timeout=settings.SUPERFLIX_SEARCH_TIMEOUT_SECONDS
            ),
            tmdb_client=TmdbClient(timeout=settings.TMDB_SEARCH_TIMEOUT_SECONDS),
            limit=SEARCH_FETCH_LIMIT,
        ).search(query, force_refresh=_force_refresh(request))
        page_obj = _paginate(request, outcome.items)
        items = _items_to_cards(
            list(page_obj.object_list),
            include_provider_badges=True,
        )
        error = outcome.error
        warning = outcome.warning
        tmdb_available = outcome.tmdb_available
    else:
        page_obj = None

    response = render(
        request,
        "catalogo/busca.html",
        {
            "query": query,
            "items": items,
            "error": error,
            "warning": warning,
            "searched": searched,
            "tmdb_available": tmdb_available,
            "limit": PAGE_LIMIT,
            "min_query_length": settings.SEARCH_MIN_QUERY_LENGTH,
            "page_obj": page_obj,
            "pagination": _pagination_context(request, page_obj),
            "metadata_batches": _metadata_batches(items),
        },
    )
    _log_route("catalogo.search.view", started, query=query, items=len(items))
    return response


def _channels_page(request, forced_genre: str = ""):
    started = time.perf_counter()
    query = request.GET.get("q", "").strip()
    genre = forced_genre or request.GET.get("genre", "").strip()
    force_refresh = _force_refresh(request)
    error = ""
    cached = False
    channels = []
    categories = []
    service = SuperFlixChannelsService()

    try:
        category_result = service.list_channel_categories(force_refresh=force_refresh)
        categories = category_result.items
    except SuperFlixError:
        categories = service.get_stale_channel_categories()

    try:
        result = service.list_channels(
            query=query,
            genre=genre,
            limit=CHANNEL_FETCH_LIMIT,
            force_refresh=force_refresh,
        )
        channels = result.items
        cached = result.from_cache
    except SuperFlixError as exc:
        error = (
            superflix_message(exc)
            .replace("titulos", "canais")
            .replace("Titulos", "Canais")
        )

    page_obj = _paginate_with_limit(request, channels, CHANNEL_PAGE_LIMIT)
    visible_channels = list(page_obj.object_list) if page_obj is not None else []
    response = render(
        request,
        "catalogo/canais.html",
        {
            "channels": _channels_to_cards(visible_channels),
            "categories": categories,
            "selected_genre": genre,
            "selected_genre_slug": slugify_channel_category(genre) if genre else "",
            "query": query,
            "error": error,
            "cached": cached,
            "page_obj": page_obj,
            "pagination": _pagination_context(request, page_obj),
        },
    )
    _log_route("catalogo.canais", started, query=query, tipo=genre, items=len(channels))
    return response


def detalhe_midia(request, tipo: str, external_id: str):
    started = time.perf_counter()
    if tipo not in VALID_TYPES:
        return render(
            request,
            "catalogo/estado_indisponivel.html",
            {"title": "Tipo invalido", "message": "Tipo de midia nao reconhecido."},
            status=404,
        )

    midia, _created = Midia.objects.update_or_create(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        external_id=external_id,
        tipo=tipo,
        defaults={},
    )

    metadata_result = None
    metadata_error = ""
    try:
        metadata_result = TmdbClient().enrich_midia(midia)
        midia.refresh_from_db()
    except TmdbError as exc:
        metadata_error = tmdb_message(exc)

    player_url = _build_player_url(tipo, external_id)
    metadata = metadata_result.metadata if metadata_result else None
    detail = _detail_context(midia, metadata)

    response = render(
        request,
        "catalogo/detalhe.html",
        {
            "detail": detail,
            "midia": midia,
            "media": build_media_context_from_midia(midia),
            "player_url": player_url,
            "metadata_result": metadata_result,
            "metadata_error": metadata_error,
        },
    )
    _log_route("catalogo.detail", started, tipo=tipo, items=1)
    return response


def _catalog_page(request, media_type: str):
    started = time.perf_counter()
    config = VALID_TYPES[media_type]
    items = []
    error = ""
    cached = False
    tmdb_available = TmdbClient().is_available
    try:
        service = SuperFlixCatalogService(client=SuperFlixClient())
        results, cached = getattr(service, config["client_method"])(
            force_refresh=_force_refresh(request)
        )
        page_obj = _paginate(request, results)
        visible_results = list(page_obj.object_list)
        enrichment = VisibleMetadataEnricher(
            tmdb_client=TmdbClient()
        ).enrich(visible_results, fallback_type=media_type)
        items = _items_to_cards(enrichment.items, media_type)
        tmdb_available = enrichment.tmdb_available
    except SuperFlixError as exc:
        service = SuperFlixCatalogService(client=SuperFlixClient())
        stale_results = service.get_stale_catalog(media_type)
        if stale_results:
            page_obj = _paginate(request, stale_results)
            visible_results = list(page_obj.object_list)
            enrichment = VisibleMetadataEnricher(
                tmdb_client=TmdbClient()
            ).enrich(visible_results, fallback_type=media_type)
            items = _items_to_cards(enrichment.items, media_type)
            tmdb_available = enrichment.tmdb_available
            cached = True
            messages.warning(
                request,
                (
                    "Nao foi possivel atualizar os titulos agora. "
                    "Mostrando resultados salvos recentemente."
                ),
            )
        else:
            error = superflix_message(exc)
            page_obj = None

    response = render(
        request,
        "catalogo/lista.html",
        {
            "title": config["title"],
            "section_title": config["section_title"],
            "items": items,
            "error": error,
            "limit": PAGE_LIMIT,
            "cached": cached,
            "tmdb_available": tmdb_available,
            "page_obj": page_obj,
            "pagination": _pagination_context(request, page_obj),
            "metadata_batches": _metadata_batches(items),
        },
    )
    _log_route(f"catalogo.{media_type}", started, items=len(items))
    return response


def _build_home_section(
    request,
    service,
    enricher,
    media_type: str,
    config,
    *,
    force_refresh: bool,
) -> CatalogSection:
    cached = False
    try:
        results, cached = getattr(service, config["client_method"])(
            force_refresh=force_refresh
        )
        visible_results = results[:HOME_LIMIT]
        enrichment = enricher.enrich(visible_results, fallback_type=media_type)
        items = _items_to_cards(enrichment.items, media_type)
        error = ""
    except SuperFlixError as exc:
        stale_results = service.get_stale_catalog(media_type)
        if stale_results:
            visible_results = stale_results[:HOME_LIMIT]
            enrichment = enricher.enrich(visible_results, fallback_type=media_type)
            items = _items_to_cards(enrichment.items, media_type)
            error = ""
            cached = True
        else:
            items = []
            error = superflix_message(exc)

    return CatalogSection(
        title=config["section_title"],
        subtitle=_section_subtitle(cached),
        url=reverse(config["url_name"]),
        items=items,
        error=error,
        cached=cached,
    )


def _items_to_cards(
    items: list[SuperFlixMediaItem],
    fallback_type: str = "",
    *,
    include_provider_badges: bool = False,
) -> list[dict[str, Any]]:
    references = [
        (item.media_type or fallback_type or TipoMidia.FILME, item.external_id)
        for item in items
    ]
    state_map = library_state_map_for_references(references)
    badge_service = (
        ProviderBadgeService(remote_lookup=False) if include_provider_badges else None
    )
    return [
        _media_to_card(
            item,
            fallback_type=fallback_type,
            library_state=state_map.get(references[index]),
            badge_service=badge_service,
        )
        for index, item in enumerate(items)
    ]


def _channels_to_cards(items) -> list[dict[str, Any]]:
    return [
        {
            "external_id": item.external_id,
            "slug": item.slug,
            "title": item.title,
            "logo_url": item.logo_url,
            "categories": item.categories,
            "genre": item.genre,
            "description": item.description,
            "player_url": reverse(
                "player:assistir_canal",
                kwargs={"identificador": item.slug or item.external_id},
            ),
            "can_watch": bool(item.player_url),
        }
        for item in items
    ]


def _media_to_card(
    item: SuperFlixMediaItem,
    fallback_type: str = "",
    library_state: dict[str, object] | None = None,
    badge_service: ProviderBadgeService | None = None,
) -> dict[str, Any]:
    media_type = item.media_type or fallback_type or TipoMidia.FILME
    is_episodic = media_type in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}
    title = item.title or "Titulo indisponivel"
    card = build_media_context(
        tipo=media_type,
        external_id=item.external_id,
        title=title,
        poster_url=item.poster_url,
        year=item.year,
        subtitle="" if item.title else "Informacoes indisponiveis",
        library_state=library_state,
    )
    card["needs_metadata"] = not (item.title and item.poster_url)
    card["card_dom_id"] = _card_dom_id(media_type, item.external_id)
    if badge_service is not None:
        season = 1 if is_episodic else None
        episode = 1 if season else None
        card["provider_badges"] = badge_service.badges_for_media(
            media_type=media_type,
            external_id=item.external_id,
            season=season,
            episode=episode,
        )
    return card


def _detail_context(midia: Midia, metadata: TmdbMetadata | None) -> dict[str, Any]:
    genres = metadata.genres if metadata else ()
    metadata_incomplete = not (midia.titulo and midia.poster_url and midia.sinopse)
    is_episodic = midia.tipo in {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}
    return {
        "title": midia.titulo or f"{_type_label(midia.tipo)} {midia.external_id}",
        "type_label": _type_label(midia.tipo),
        "poster_url": midia.poster_url,
        "backdrop_url": midia.backdrop_url,
        "sinopse": midia.sinopse,
        "year": midia.ano,
        "genres": genres,
        "metadata_incomplete": metadata_incomplete,
        "provider_badges": ProviderBadgeService().badges_for_media(
            media_type=midia.tipo,
            external_id=midia.external_id,
            season=1 if is_episodic else None,
            episode=1 if is_episodic else None,
        ),
    }


def metadata_cards_batch(request):
    media_type = request.GET.get("tipo", "").strip()
    raw_ids = request.GET.get("ids", "")
    if media_type not in VALID_TYPES:
        return HttpResponse("", status=400)

    external_ids = [
        value.strip()
        for value in raw_ids.split(",")
        if value.strip().isdigit()
    ][: settings.CARD_METADATA_ASYNC_BATCH_SIZE]
    if not external_ids:
        return HttpResponse("")

    source_items = [
        SuperFlixMediaItem(external_id=external_id, media_type=media_type)
        for external_id in external_ids
    ]
    enrichment = VisibleMetadataEnricher(
        tmdb_client=TmdbClient(),
        remote_lookup_limit=len(source_items),
    ).enrich(source_items, fallback_type=media_type)
    cards = _items_to_cards(enrichment.items, media_type)
    for card in cards:
        card["oob"] = True
    return render(
        request,
        "catalogo/partials/media_cards_oob.html",
        {"items": cards},
    )


def _build_player_url(tipo: str, external_id: str) -> str:
    if tipo == TipoMidia.FILME:
        return reverse("player:assistir_filme", kwargs={"external_id": external_id})
    return reverse(
        "player:assistir_episodio",
        kwargs={
            "tipo": tipo,
            "external_id": external_id,
            "temporada": 1,
            "episodio": 1,
        },
    )


def _metadata_batches(cards: list[dict[str, Any]]) -> list[dict[str, object]]:
    missing = [card for card in cards if card.get("needs_metadata")]
    if not missing:
        return []

    batches = []
    batch_size = max(1, settings.CARD_METADATA_ASYNC_BATCH_SIZE)
    max_batches = max(0, settings.CARD_METADATA_ASYNC_MAX_BATCHES_PER_PAGE)
    grouped: dict[str, list[str]] = {}
    for card in missing:
        grouped.setdefault(str(card["type"]), []).append(str(card["external_id"]))

    for media_type, external_ids in grouped.items():
        for start in range(0, len(external_ids), batch_size):
            if len(batches) >= max_batches:
                return batches
            batch_ids = external_ids[start : start + batch_size]
            querystring = urlencode({"tipo": media_type, "ids": ",".join(batch_ids)})
            batches.append(
                {
                    "url": f"{reverse('catalogo:metadata_cards_batch')}?{querystring}",
                    "delay_ms": len(batches) * 350,
                }
            )
    return batches


def _card_dom_id(media_type: str, external_id: str) -> str:
    safe_id = "".join(
        char for char in str(external_id) if char.isalnum() or char == "-"
    )
    return f"media-card-{media_type}-{safe_id}"


def _type_label(media_type: str) -> str:
    return dict(TipoMidia.choices).get(media_type, media_type.title())


def _force_refresh(request) -> bool:
    return request.GET.get("refresh") == "1"


def _section_subtitle(cached: bool) -> str:
    if cached:
        return "Mostrando titulos salvos recentemente."
    return f"{HOME_LIMIT} sugestoes para comecar."


def _paginate(request, rows):
    paginator = Paginator(rows, PAGE_LIMIT)
    return paginator.get_page(request.GET.get("page"))


def _paginate_with_limit(request, rows, page_size: int):
    paginator = Paginator(rows, page_size)
    return paginator.get_page(request.GET.get("page"))


def _pagination_context(request, page_obj) -> dict[str, object]:
    if page_obj is None:
        return {}

    query = request.GET.copy()
    query.pop("page", None)
    querystring = query.urlencode()
    current = page_obj.number
    total = page_obj.paginator.num_pages
    start = max(1, current - 2)
    end = min(total, current + 2)
    return {
        "querystring": querystring,
        "page_numbers": range(start, end + 1),
    }


def _log_route(
    route: str,
    started: float,
    *,
    query: str = "",
    tipo: str = "",
    items: int = 0,
) -> None:
    total_ms = int((time.perf_counter() - started) * 1000)
    perf_logger.info(
        'route=%s query="%s" tipo=%s total_ms=%s items=%s',
        route,
        query.strip().lower(),
        tipo,
        total_ms,
        items,
    )
