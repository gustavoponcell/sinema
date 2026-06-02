"""Catalogo app admin registrations."""

from django.contrib import admin

from .models import CacheCatalogo, CacheMetadata, CachePesquisa, CacheTemporada, Midia


@admin.register(Midia)
class MidiaAdmin(admin.ModelAdmin):
    list_display = (
        "titulo_ou_id",
        "tipo",
        "provider",
        "id_type",
        "external_id",
        "ano",
        "metadata_atualizada_em",
        "atualizado_em",
    )
    list_filter = ("tipo", "provider", "id_type", "ano")
    search_fields = ("titulo", "external_id", "sinopse")
    readonly_fields = ("criado_em", "atualizado_em")
    date_hierarchy = "criado_em"
    ordering = ("tipo", "titulo", "external_id")

    @admin.display(description="Titulo")
    def titulo_ou_id(self, obj):
        return obj.titulo or obj.external_id


@admin.register(CacheMetadata)
class CacheMetadataAdmin(admin.ModelAdmin):
    list_display = ("midia", "provider_metadata", "expiracao", "atualizado_em")
    list_filter = ("provider_metadata", "expiracao")
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("atualizado_em",)
    autocomplete_fields = ("midia",)


@admin.register(CacheCatalogo)
class CacheCatalogoAdmin(admin.ModelAdmin):
    list_display = ("cache_key", "expiracao", "atualizado_em")
    search_fields = ("cache_key",)
    readonly_fields = ("atualizado_em",)


@admin.register(CachePesquisa)
class CachePesquisaAdmin(admin.ModelAdmin):
    list_display = ("termo", "estrategia", "expiracao", "atualizado_em")
    list_filter = ("estrategia", "expiracao")
    search_fields = ("termo", "cache_key")
    readonly_fields = ("atualizado_em",)


@admin.register(CacheTemporada)
class CacheTemporadaAdmin(admin.ModelAdmin):
    list_display = (
        "midia",
        "provider_metadata",
        "temporada",
        "idioma",
        "expiracao",
        "atualizado_em",
    )
    list_filter = ("provider_metadata", "temporada", "idioma", "expiracao")
    search_fields = ("midia__titulo", "midia__external_id")
    readonly_fields = ("atualizado_em",)
    autocomplete_fields = ("midia",)
