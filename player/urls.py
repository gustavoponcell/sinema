from django.urls import path

from . import views

app_name = "player"

urlpatterns = [
    path("historico/", views.historico, name="historico"),
    path(
        "continuar-assistindo/",
        views.continuar_assistindo,
        name="continuar_assistindo",
    ),
    path(
        "historico/<int:historico_id>/remover/",
        views.remover_historico,
        name="remover_historico",
    ),
    path("historico/limpar/", views.limpar_historico, name="limpar_historico"),
    path(
        "continuar-assistindo/<int:midia_id>/reiniciar/",
        views.reiniciar_progresso,
        name="reiniciar_progresso",
    ),
    path(
        "assistir/feedback/",
        views.feedback_player,
        name="feedback_player",
    ),
    path(
        "assistir/escolher/filme/<str:external_id>/",
        views.escolher_filme,
        name="escolher_filme",
    ),
    path(
        "assistir/escolher/<str:tipo>/<str:external_id>/<int:temporada>/<int:episodio>/",
        views.escolher_episodio,
        name="escolher_episodio",
    ),
    path(
        "assistir/<str:provider_id>/filme/<str:external_id>/",
        views.assistir_filme_provider,
        name="assistir_filme_provider",
    ),
    path(
        "assistir/<str:provider_id>/<str:tipo>/<str:external_id>/<int:temporada>/<int:episodio>/",
        views.assistir_episodio_provider,
        name="assistir_episodio_provider",
    ),
    path(
        "assistir/filme/<str:external_id>/",
        views.assistir_filme,
        name="assistir_filme",
    ),
    path(
        "assistir/canal/<str:identificador>/",
        views.assistir_canal,
        name="assistir_canal",
    ),
    path(
        "assistir/<str:tipo>/<str:external_id>/<int:temporada>/<int:episodio>/",
        views.assistir_episodio,
        name="assistir_episodio",
    ),
]
