"""Helpers for rendering local library state."""

from django.urls import reverse
from django.utils.text import slugify

from biblioteca.models import Favorito, ItemLista, StatusLista
from catalogo.models import Midia, ProviderCatalogo, TipoIdentificador, TipoMidia


def build_media_context(
    *,
    tipo: str,
    external_id: str,
    title: str = "",
    poster_url: str = "",
    year: int | None = None,
    subtitle: str = "",
    library_state: dict[str, object] | None = None,
) -> dict[str, object]:
    title = title or f"{_type_label(tipo)} {external_id}"
    context: dict[str, object] = {
        "external_id": external_id,
        "type": tipo,
        "type_label": _type_label(tipo),
        "title": title,
        "subtitle": subtitle,
        "poster_url": poster_url,
        "year": year,
        "detail_url": reverse(
            "catalogo:detalhe",
            kwargs={"tipo": tipo, "external_id": external_id},
        ),
        "action_key": _action_key(tipo, external_id),
        "status_choices": StatusLista.choices,
    }
    context.update(library_state or library_state_for_reference(tipo, external_id))
    return context


def build_media_context_from_midia(
    midia: Midia,
    *,
    subtitle: str = "",
) -> dict[str, object]:
    return build_media_context(
        tipo=midia.tipo,
        external_id=midia.external_id,
        title=midia.titulo,
        poster_url=midia.poster_url,
        year=midia.ano,
        subtitle=subtitle,
    )


def library_state_for_reference(tipo: str, external_id: str) -> dict[str, object]:
    midia = Midia.objects.filter(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        tipo=tipo,
        external_id=external_id,
    ).first()
    if not midia:
        return _empty_state()

    favorito = Favorito.objects.filter(midia=midia).exists()
    item_lista = ItemLista.objects.filter(midia=midia).first()
    status = item_lista.status if item_lista else ""
    return {
        "is_favorite": favorito,
        "is_in_list": item_lista is not None,
        "list_status": status,
        "list_status_label": _status_label(status),
    }


def library_state_map_for_references(
    references: list[tuple[str, str]],
) -> dict[tuple[str, str], dict[str, object]]:
    if not references:
        return {}

    normalized = [(tipo, str(external_id)) for tipo, external_id in references]
    midias = Midia.objects.filter(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        tipo__in={tipo for tipo, _external_id in normalized},
        external_id__in={external_id for _tipo, external_id in normalized},
    )
    midia_by_key = {(midia.tipo, midia.external_id): midia for midia in midias}
    midia_ids = [midia.id for midia in midia_by_key.values()]
    favoritos = set(
        Favorito.objects.filter(midia_id__in=midia_ids).values_list(
            "midia_id",
            flat=True,
        )
    )
    itens_lista = {
        item.midia_id: item
        for item in ItemLista.objects.filter(midia_id__in=midia_ids)
    }

    state_map = {}
    for key in normalized:
        midia = midia_by_key.get(key)
        if not midia:
            state_map[key] = _empty_state()
            continue
        item_lista = itens_lista.get(midia.id)
        status = item_lista.status if item_lista else ""
        state_map[key] = {
            "is_favorite": midia.id in favoritos,
            "is_in_list": item_lista is not None,
            "list_status": status,
            "list_status_label": _status_label(status),
        }
    return state_map


def _empty_state() -> dict[str, object]:
    return {
        "is_favorite": False,
        "is_in_list": False,
        "list_status": "",
        "list_status_label": "",
    }


def _type_label(media_type: str) -> str:
    return dict(TipoMidia.choices).get(media_type, media_type.title())


def _status_label(status: str) -> str:
    return dict(StatusLista.choices).get(status, "")


def _action_key(tipo: str, external_id: str) -> str:
    return slugify(f"{tipo}-{external_id}") or "midia"
