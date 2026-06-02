from django.urls import path

from . import views

app_name = "biblioteca"

urlpatterns = [
    path("favoritos/", views.favoritos, name="favoritos"),
    path("minha-lista/", views.minha_lista, name="minha_lista"),
    path(
        "biblioteca/favorito/<str:tipo>/<str:external_id>/",
        views.alternar_favorito,
        name="alternar_favorito",
    ),
    path(
        "biblioteca/lista/<str:tipo>/<str:external_id>/",
        views.alternar_item_lista,
        name="alternar_item_lista",
    ),
    path(
        "biblioteca/lista/<str:tipo>/<str:external_id>/status/",
        views.alterar_status_lista,
        name="alterar_status_lista",
    ),
]
