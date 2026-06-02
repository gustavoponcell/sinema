"""Player app admin registrations."""

from django.contrib import admin

from .models import HistoricoReproducao, ProgressoSerie


@admin.register(HistoricoReproducao)
class HistoricoReproducaoAdmin(admin.ModelAdmin):
    list_display = (
        "midia",
        "temporada",
        "episodio",
        "origem_reproducao",
        "acessado_em",
    )
    list_filter = ("origem_reproducao", "midia__tipo", "acessado_em")
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("acessado_em",)
    autocomplete_fields = ("midia",)
    date_hierarchy = "acessado_em"


@admin.register(ProgressoSerie)
class ProgressoSerieAdmin(admin.ModelAdmin):
    list_display = ("midia", "temporada_atual", "episodio_atual", "atualizado_em")
    list_filter = ("midia__tipo",)
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("atualizado_em",)
    autocomplete_fields = ("midia",)
