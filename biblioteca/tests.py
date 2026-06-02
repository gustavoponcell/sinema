"""Biblioteca app tests."""

import pytest
from django.db import IntegrityError
from django.urls import reverse

from biblioteca.models import Favorito, ItemLista, StatusLista
from catalogo.models import Midia, TipoIdentificador, TipoMidia


def criar_midia(external_id="300"):
    return Midia.objects.create(
        tipo="filme",
        provider="superflix",
        external_id=external_id,
        id_type=TipoIdentificador.TMDB,
        titulo="Midia de teste",
    )


@pytest.mark.django_db
def test_favorito_impede_duplicidade_por_midia():
    midia = criar_midia()
    Favorito.objects.create(midia=midia)

    with pytest.raises(IntegrityError):
        Favorito.objects.create(midia=midia)


@pytest.mark.django_db
def test_item_lista_impede_duplicidade_por_midia():
    midia = criar_midia("301")
    ItemLista.objects.create(midia=midia, status=StatusLista.QUERO_ASSISTIR)

    with pytest.raises(IntegrityError):
        ItemLista.objects.create(midia=midia, status=StatusLista.ASSISTINDO)


@pytest.mark.django_db
def test_item_lista_str_mostra_status():
    midia = criar_midia("302")
    item = ItemLista.objects.create(midia=midia, status=StatusLista.CONCLUIDO)

    assert "Concluido" in str(item)


@pytest.mark.django_db
def test_favoritar_cria_registro(client):
    response = client.post(
        reverse(
            "biblioteca:alternar_favorito",
            kwargs={"tipo": TipoMidia.FILME, "external_id": "500"},
        ),
        {
            "titulo": "Filme favoritado",
            "next": "/filmes/",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == "/filmes/"
    assert Favorito.objects.filter(midia__external_id="500").exists()


@pytest.mark.django_db
def test_remover_favorito(client):
    midia = criar_midia("501")
    Favorito.objects.create(midia=midia)

    response = client.post(
        reverse(
            "biblioteca:alternar_favorito",
            kwargs={"tipo": TipoMidia.FILME, "external_id": "501"},
        ),
        {"next": "/favoritos/"},
    )

    assert response.status_code == 302
    assert not Favorito.objects.filter(midia=midia).exists()


@pytest.mark.django_db
def test_adicionar_a_lista(client):
    response = client.post(
        reverse(
            "biblioteca:alternar_item_lista",
            kwargs={"tipo": TipoMidia.SERIE, "external_id": "502"},
        ),
        {
            "titulo": "Serie em lista",
            "next": "/series/",
        },
    )

    assert response.status_code == 302
    item = ItemLista.objects.get(midia__external_id="502")
    assert item.status == StatusLista.QUERO_ASSISTIR


@pytest.mark.django_db
def test_alterar_status_lista(client):
    midia = criar_midia("503")
    ItemLista.objects.create(midia=midia)

    response = client.post(
        reverse(
            "biblioteca:alterar_status_lista",
            kwargs={"tipo": TipoMidia.FILME, "external_id": "503"},
        ),
        {
            "status": StatusLista.CONCLUIDO,
            "next": "/minha-lista/",
        },
    )

    assert response.status_code == 302
    item = ItemLista.objects.get(midia=midia)
    assert item.status == StatusLista.CONCLUIDO


@pytest.mark.django_db
def test_status_lista_nao_duplica_registro(client):
    midia = criar_midia("504")
    ItemLista.objects.create(midia=midia)

    for status in (StatusLista.ASSISTINDO, StatusLista.ABANDONADO):
        client.post(
            reverse(
                "biblioteca:alterar_status_lista",
                kwargs={"tipo": TipoMidia.FILME, "external_id": "504"},
            ),
            {"status": status, "next": "/minha-lista/"},
        )

    assert ItemLista.objects.filter(midia=midia).count() == 1
    assert ItemLista.objects.get(midia=midia).status == StatusLista.ABANDONADO


@pytest.mark.django_db
def test_resposta_htmx_renderiza_partial_favorito(client):
    response = client.post(
        reverse(
            "biblioteca:alternar_favorito",
            kwargs={"tipo": TipoMidia.ANIME, "external_id": "505"},
        ),
        {"titulo": "Anime parcial"},
        HTTP_HX_REQUEST="true",
    )

    content = response.content.decode()
    assert response.status_code == 200
    assert "favorite-control-anime-505" in content
    assert "Adicionado aos favoritos." in content
    assert "<html" not in content


@pytest.mark.django_db
def test_resposta_htmx_renderiza_partial_lista(client):
    response = client.post(
        reverse(
            "biblioteca:alternar_item_lista",
            kwargs={"tipo": TipoMidia.DORAMA, "external_id": "506"},
        ),
        {"titulo": "Dorama parcial"},
        HTTP_HX_REQUEST="true",
    )

    content = response.content.decode()
    assert response.status_code == 200
    assert "list-control-dorama-506" in content
    assert "Adicionado a Minha Lista." in content
    assert "Salvar status" in content


@pytest.mark.django_db
def test_requisicao_tradicional_redireciona_para_next(client):
    response = client.post(
        reverse(
            "biblioteca:alternar_item_lista",
            kwargs={"tipo": TipoMidia.FILME, "external_id": "507"},
        ),
        {"next": "/midia/filme/507/"},
    )

    assert response.status_code == 302
    assert response["Location"] == "/midia/filme/507/"


@pytest.mark.django_db
def test_paginas_biblioteca_renderizam_itens_salvos(client):
    midia_favorita = criar_midia("508")
    midia_lista = criar_midia("509")
    Favorito.objects.create(midia=midia_favorita)
    ItemLista.objects.create(midia=midia_lista, status=StatusLista.ASSISTINDO)

    favoritos_response = client.get(reverse("biblioteca:favoritos"))
    lista_response = client.get(reverse("biblioteca:minha_lista"))

    assert favoritos_response.status_code == 200
    assert lista_response.status_code == 200
    assert "Favoritos" in favoritos_response.content.decode()
    assert "Assistindo" in lista_response.content.decode()
