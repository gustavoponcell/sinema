"""Playback history and progress rules."""

from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Midia, TipoMidia
from player.models import HistoricoReproducao, OrigemReproducao, ProgressoSerie


def registrar_reproducao(
    *,
    midia: Midia,
    temporada: int | None = None,
    episodio: int | None = None,
    origem: str = OrigemReproducao.SUPERFLIX_IFRAME,
) -> HistoricoReproducao:
    """Record playback, consolidating immediate repeated opens."""
    now = timezone.now()
    window_start = now - timedelta(minutes=settings.HISTORY_CONSOLIDATION_MINUTES)
    existing = (
        HistoricoReproducao.objects.filter(
            midia=midia,
            temporada=temporada,
            episodio=episodio,
            acessado_em__gte=window_start,
        )
        .order_by("-acessado_em")
        .first()
    )

    if existing:
        existing.acessado_em = now
        existing.save(update_fields=["acessado_em"])
        return existing

    return HistoricoReproducao.objects.create(
        midia=midia,
        temporada=temporada,
        episodio=episodio,
        origem_reproducao=origem,
    )


def atualizar_progresso_episodico(
    *,
    midia: Midia,
    temporada: int,
    episodio: int,
) -> ProgressoSerie:
    progresso, _created = ProgressoSerie.objects.update_or_create(
        midia=midia,
        defaults={
            "temporada_atual": temporada,
            "episodio_atual": episodio,
        },
    )
    return progresso


def historico_rows(limit: int | None = None):
    rows = HistoricoReproducao.objects.select_related("midia").order_by("-acessado_em")
    if limit is not None:
        rows = rows[:limit]
    return rows


def continuar_assistindo_items(limit: int = 12) -> list[dict[str, object]]:
    episodicos = [
        _progress_to_item(progresso)
        for progresso in ProgressoSerie.objects.select_related("midia").order_by(
            "-atualizado_em"
        )
    ]
    filmes = _recent_movie_items()
    return sorted(
        [*episodicos, *filmes],
        key=lambda item: item["sort_date"],
        reverse=True,
    )[:limit]


def _recent_movie_items() -> list[dict[str, object]]:
    rows = (
        HistoricoReproducao.objects.filter(midia__tipo=TipoMidia.FILME)
        .select_related("midia")
        .order_by("-acessado_em")
    )
    seen: set[int] = set()
    items = []
    for row in rows:
        if row.midia_id in seen:
            continue
        seen.add(row.midia_id)
        items.append(_history_to_item(row))
    return items


def _history_to_item(row: HistoricoReproducao) -> dict[str, object]:
    midia = row.midia
    return {
        "midia": midia,
        "title": midia.titulo or f"{midia.get_tipo_display()} {midia.external_id}",
        "poster_url": midia.poster_url,
        "type_label": midia.get_tipo_display(),
        "resume_label": "Retomar filme",
        "resume_url": reverse(
            "player:assistir_filme",
            kwargs={"external_id": midia.external_id},
        ),
        "detail_url": reverse(
            "catalogo:detalhe",
            kwargs={"tipo": midia.tipo, "external_id": midia.external_id},
        ),
        "sort_date": row.acessado_em,
        "accessed_at": row.acessado_em,
        "progress": None,
    }


def _progress_to_item(progresso: ProgressoSerie) -> dict[str, object]:
    midia = progresso.midia
    return {
        "midia": midia,
        "title": midia.titulo or f"{midia.get_tipo_display()} {midia.external_id}",
        "poster_url": midia.poster_url,
        "type_label": midia.get_tipo_display(),
        "resume_label": (
            f"Retomar T{progresso.temporada_atual}E{progresso.episodio_atual}"
        ),
        "resume_url": reverse(
            "player:assistir_episodio",
            kwargs={
                "tipo": midia.tipo,
                "external_id": midia.external_id,
                "temporada": progresso.temporada_atual,
                "episodio": progresso.episodio_atual,
            },
        ),
        "detail_url": reverse(
            "catalogo:detalhe",
            kwargs={"tipo": midia.tipo, "external_id": midia.external_id},
        ),
        "sort_date": progresso.atualizado_em,
        "accessed_at": progresso.atualizado_em,
        "progress": progresso,
    }
