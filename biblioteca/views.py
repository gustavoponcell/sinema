"""Views for the local personal library."""

from django.contrib import messages
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from biblioteca.models import Favorito, ItemLista, StatusLista
from biblioteca.selectors import build_media_context_from_midia
from catalogo.models import Midia, ProviderCatalogo, TipoIdentificador, TipoMidia


def favoritos(request):
    favoritos_salvos = Favorito.objects.select_related("midia")
    items = [
        build_media_context_from_midia(favorito.midia, subtitle="Favorito")
        for favorito in favoritos_salvos
    ]
    return render(request, "biblioteca/favoritos.html", {"items": items})


def minha_lista(request):
    itens_salvos = ItemLista.objects.select_related("midia")
    items = [
        build_media_context_from_midia(
            item.midia,
            subtitle=item.get_status_display(),
        )
        for item in itens_salvos
    ]
    return render(request, "biblioteca/minha_lista.html", {"items": items})


@require_POST
def alternar_favorito(request, tipo: str, external_id: str):
    midia = _midia_from_post(request, tipo, external_id)
    if not midia:
        return _bad_request("Midia invalida para favorito.")

    favorito = Favorito.objects.filter(midia=midia).first()
    if favorito:
        favorito.delete()
        feedback = "Removido dos favoritos."
    else:
        Favorito.objects.get_or_create(midia=midia)
        feedback = "Adicionado aos favoritos."

    return _action_response(
        request,
        midia,
        feedback,
        "biblioteca/partials/favorite_button.html",
    )


@require_POST
def alternar_item_lista(request, tipo: str, external_id: str):
    midia = _midia_from_post(request, tipo, external_id)
    if not midia:
        return _bad_request("Midia invalida para Minha Lista.")

    item = ItemLista.objects.filter(midia=midia).first()
    if item:
        item.delete()
        feedback = "Removido da Minha Lista."
    else:
        ItemLista.objects.get_or_create(midia=midia)
        feedback = "Adicionado a Minha Lista."

    return _action_response(
        request,
        midia,
        feedback,
        "biblioteca/partials/list_control.html",
    )


@require_POST
def alterar_status_lista(request, tipo: str, external_id: str):
    status = request.POST.get("status", "")
    if status not in StatusLista.values:
        return _bad_request("Status invalido para Minha Lista.")

    midia = _midia_from_post(request, tipo, external_id)
    if not midia:
        return _bad_request("Midia invalida para Minha Lista.")

    item, _created = ItemLista.objects.get_or_create(midia=midia)
    item.status = status
    item.save(update_fields=["status", "atualizado_em"])
    feedback = f"Status atualizado para {item.get_status_display()}."

    return _action_response(
        request,
        midia,
        feedback,
        "biblioteca/partials/list_control.html",
    )


def _midia_from_post(request, tipo: str, external_id: str) -> Midia | None:
    if tipo not in TipoMidia.values or not _valid_external_id(external_id):
        return None

    midia, _created = Midia.objects.get_or_create(
        provider=ProviderCatalogo.SUPERFLIX,
        id_type=TipoIdentificador.TMDB,
        tipo=tipo,
        external_id=external_id,
    )
    _update_midia_from_post(request, midia)
    return midia


def _update_midia_from_post(request, midia: Midia) -> None:
    changed_fields = []
    field_map = {
        "titulo": request.POST.get("titulo", "").strip(),
        "poster_url": request.POST.get("poster_url", "").strip(),
    }
    for field_name, value in field_map.items():
        if value and not getattr(midia, field_name):
            setattr(midia, field_name, value)
            changed_fields.append(field_name)

    year = _parse_year(request.POST.get("ano", ""))
    if year and midia.ano is None:
        midia.ano = year
        changed_fields.append("ano")

    if changed_fields:
        midia.save(update_fields=[*changed_fields, "atualizado_em"])


def _action_response(request, midia: Midia, feedback: str, partial: str):
    media = build_media_context_from_midia(midia)
    if _is_htmx(request):
        return render(
            request,
            partial,
            {"media": media, "feedback": feedback},
        )

    messages.success(request, feedback)
    return redirect(_next_url(request, media))


def _next_url(request, media: dict[str, object]) -> str:
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if next_url:
        return next_url
    return str(media["detail_url"])


def _bad_request(message: str):
    return HttpResponseBadRequest(message)


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _valid_external_id(value: str) -> bool:
    return bool(value.strip()) and not any(char in value for char in "/?#")


def _parse_year(value: str) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None
