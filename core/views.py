from django.shortcuts import render

FEATURED_MEDIA = [
    {
        "title": "Aurora Vermelha",
        "subtitle": "Drama espacial",
        "type": "filme",
        "type_label": "Filme",
        "year": "2026",
        "meta": "2h 08m",
        "poster_url": "/static/img/posters/aurora-vermelha.svg",
    },
    {
        "title": "Cidade Orbital",
        "subtitle": "Suspense futurista",
        "type": "serie",
        "type_label": "Serie",
        "year": "2025",
        "meta": "T1",
        "poster_url": "/static/img/posters/cidade-orbital.svg",
    },
    {
        "title": "Noite de Neon",
        "subtitle": "Investigacao urbana",
        "type": "filme",
        "type_label": "Filme",
        "year": "2024",
        "meta": "1h 52m",
        "poster_url": "/static/img/posters/noite-de-neon.svg",
    },
    {
        "title": "Sakura Norte",
        "subtitle": "Aventura animada",
        "type": "anime",
        "type_label": "Anime",
        "year": "2026",
        "meta": "T2",
        "poster_url": "/static/img/posters/sakura-norte.svg",
    },
    {
        "title": "Mar de Vidro",
        "subtitle": "Romance dramatico",
        "type": "dorama",
        "type_label": "Dorama",
        "year": "2025",
        "meta": "16 eps",
        "poster_url": "/static/img/posters/mar-de-vidro.svg",
    },
    {
        "title": "Estacao Dourada",
        "subtitle": "Misterio historico",
        "type": "serie",
        "type_label": "Serie",
        "year": "2023",
        "meta": "T3",
        "poster_url": "/static/img/posters/estacao-dourada.svg",
    },
]


def home(request):
    return render(request, "core/home.html", {"featured_media": FEATURED_MEDIA})
