from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


def favicon(_request):
    return HttpResponse(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<rect width="32" height="32" rx="7" fill="#141414"/>'
            '<rect x="3" y="5" width="26" height="22" rx="3" '
            'fill="none" stroke="#ffd700" stroke-width="1.5"/>'
            '<text x="16" y="22" text-anchor="middle" font-family="Arial" '
            'font-size="17" font-weight="700" fill="#ffd700">S</text></svg>'
        ),
        content_type="image/svg+xml",
    )


urlpatterns = [
    path("favicon.ico", favicon),
    path("admin/", admin.site.urls),
    path("debug/sinema/", include("core.debug_urls")),
    path("", include("player.urls")),
    path("", include("biblioteca.urls")),
    path("", include("catalogo.urls")),
]
