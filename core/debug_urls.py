from django.urls import path

from . import debug_views

app_name = "sinema_debug"

urlpatterns = [
    path("", debug_views.dashboard, name="dashboard"),
    path(
        "providers/<str:tipo>/<str:external_id>/",
        debug_views.providers,
        name="providers",
    ),
    path(
        "providers/<str:tipo>/<str:external_id>/<int:temporada>/<int:episodio>/",
        debug_views.providers,
        name="providers_episodio",
    ),
    path("search/", debug_views.search, name="search"),
    path("cache/", debug_views.cache, name="cache"),
    path("cache/limpar/", debug_views.clear_cache, name="clear_cache"),
    path("channels/", debug_views.channels, name="channels"),
    path("tmdb/<str:tipo>/<str:external_id>/", debug_views.tmdb, name="tmdb"),
]
