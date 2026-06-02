"""Biblioteca app models."""

from django.db import models


class StatusLista(models.TextChoices):
    QUERO_ASSISTIR = "quero_assistir", "Quero assistir"
    ASSISTINDO = "assistindo", "Assistindo"
    CONCLUIDO = "concluido", "Concluido"
    ABANDONADO = "abandonado", "Abandonado"


class Favorito(models.Model):
    midia = models.OneToOneField(
        "catalogo.Midia",
        on_delete=models.CASCADE,
        related_name="favorito",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "favorito"
        verbose_name_plural = "favoritos"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"Favorito: {self.midia}"


class ItemLista(models.Model):
    midia = models.OneToOneField(
        "catalogo.Midia",
        on_delete=models.CASCADE,
        related_name="item_lista",
    )
    status = models.CharField(
        max_length=20,
        choices=StatusLista.choices,
        default=StatusLista.QUERO_ASSISTIR,
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "item da lista"
        verbose_name_plural = "itens da lista"
        ordering = ["status", "-atualizado_em"]

    def __str__(self):
        return f"{self.midia} - {self.get_status_display()}"
