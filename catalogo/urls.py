from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("", views.home, name="home"),
    path("filmes/", views.filmes, name="filmes"),
    path("series/", views.series, name="series"),
    path("animes/", views.animes, name="animes"),
    path("doramas/", views.doramas, name="doramas"),
    path("canais/", views.canais, name="canais"),
    path("canais/buscar/", views.buscar_canais, name="buscar_canais"),
    path(
        "canais/categoria/<str:slug_ou_nome>/",
        views.canais_categoria,
        name="canais_categoria",
    ),
    path("buscar/", views.buscar, name="buscar"),
    path("metadata/cards/", views.metadata_cards_batch, name="metadata_cards_batch"),
    path("midia/<str:tipo>/<str:external_id>/", views.detalhe_midia, name="detalhe"),
]
