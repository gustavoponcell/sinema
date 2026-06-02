"""Biblioteca app admin registrations."""

from django.contrib import admin

from .models import Favorito, ItemLista


@admin.register(Favorito)
class FavoritoAdmin(admin.ModelAdmin):
    list_display = ("midia", "criado_em")
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("criado_em",)
    autocomplete_fields = ("midia",)
    date_hierarchy = "criado_em"


@admin.register(ItemLista)
class ItemListaAdmin(admin.ModelAdmin):
    list_display = ("midia", "status", "criado_em", "atualizado_em")
    list_filter = ("status", "midia__tipo")
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("criado_em", "atualizado_em")
    autocomplete_fields = ("midia",)
