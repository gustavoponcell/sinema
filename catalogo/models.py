"""Catalogo app models."""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class TipoMidia(models.TextChoices):
    FILME = "filme", "Filme"
    SERIE = "serie", "Serie"
    ANIME = "anime", "Anime"
    DORAMA = "dorama", "Dorama"


class ProviderCatalogo(models.TextChoices):
    SUPERFLIX = "superflix", "SuperFlix"


class TipoIdentificador(models.TextChoices):
    TMDB = "tmdb", "TMDB"
    IMDB = "imdb", "IMDb"


class ProviderMetadata(models.TextChoices):
    TMDB = "tmdb", "TMDB"
    SUPERFLIX = "superflix", "SuperFlix"


class Midia(models.Model):
    tipo = models.CharField(max_length=20, choices=TipoMidia.choices)
    provider = models.CharField(
        max_length=30,
        choices=ProviderCatalogo.choices,
        default=ProviderCatalogo.SUPERFLIX,
    )
    external_id = models.CharField(max_length=120)
    id_type = models.CharField(max_length=10, choices=TipoIdentificador.choices)
    titulo = models.CharField(max_length=255, blank=True)
    poster_url = models.URLField(blank=True)
    backdrop_url = models.URLField(blank=True)
    sinopse = models.TextField(blank=True)
    ano = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1800), MaxValueValidator(2200)],
    )
    metadata_atualizada_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "midia"
        verbose_name_plural = "midias"
        ordering = ["tipo", "titulo", "external_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "id_type", "external_id", "tipo"],
                name="catalogo_midia_provider_id_tipo_unico",
            ),
            models.CheckConstraint(
                condition=Q(ano__isnull=True) | (Q(ano__gte=1800) & Q(ano__lte=2200)),
                name="catalogo_midia_ano_valido",
            ),
        ]

    def __str__(self):
        nome = self.titulo or self.external_id
        return f"{nome} ({self.get_tipo_display()})"


class CacheMetadata(models.Model):
    midia = models.ForeignKey(
        Midia,
        on_delete=models.CASCADE,
        related_name="caches_metadata",
    )
    provider_metadata = models.CharField(
        max_length=30,
        choices=ProviderMetadata.choices,
    )
    payload_json = models.JSONField(default=dict, blank=True)
    expiracao = models.DateTimeField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "cache de metadata"
        verbose_name_plural = "caches de metadata"
        ordering = ["-atualizado_em"]
        constraints = [
            models.UniqueConstraint(
                fields=["midia", "provider_metadata"],
                name="catalogo_cache_metadata_midia_provider_unico",
            ),
        ]

    def clean(self):
        super().clean()
        if self.payload_json is None:
            raise ValidationError(
                {"payload_json": "Use um objeto JSON vazio, nao null."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.midia} - {self.get_provider_metadata_display()}"


class CacheCatalogo(models.Model):
    cache_key = models.CharField(max_length=120, unique=True)
    payload_json = models.JSONField(default=list, blank=True)
    expiracao = models.DateTimeField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "cache de catalogo"
        verbose_name_plural = "caches de catalogo"
        ordering = ["cache_key"]

    def clean(self):
        super().clean()
        if self.payload_json is None:
            raise ValidationError(
                {"payload_json": "Use uma lista JSON vazia, nao null."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.cache_key} ate {self.expiracao:%Y-%m-%d %H:%M}"


class CachePesquisa(models.Model):
    cache_key = models.CharField(max_length=180, unique=True)
    termo = models.CharField(max_length=180)
    estrategia = models.CharField(max_length=60)
    payload_json = models.JSONField(default=list, blank=True)
    expiracao = models.DateTimeField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "cache de pesquisa"
        verbose_name_plural = "caches de pesquisa"
        ordering = ["termo", "-atualizado_em"]

    def clean(self):
        super().clean()
        if self.payload_json is None:
            raise ValidationError(
                {"payload_json": "Use uma lista JSON vazia, nao null."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.termo} ({self.estrategia}) ate {self.expiracao:%Y-%m-%d %H:%M}"


class CacheTemporada(models.Model):
    midia = models.ForeignKey(
        Midia,
        on_delete=models.CASCADE,
        related_name="caches_temporada",
    )
    provider_metadata = models.CharField(
        max_length=30,
        choices=ProviderMetadata.choices,
    )
    temporada = models.PositiveIntegerField()
    idioma = models.CharField(max_length=20, default="pt-BR")
    payload_json = models.JSONField(default=dict, blank=True)
    expiracao = models.DateTimeField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "cache de temporada"
        verbose_name_plural = "caches de temporada"
        ordering = ["midia", "temporada"]
        constraints = [
            models.UniqueConstraint(
                fields=["midia", "provider_metadata", "temporada", "idioma"],
                name="catalogo_cache_temporada_midia_provider_temporada_idioma",
            ),
        ]

    def clean(self):
        super().clean()
        if self.payload_json is None:
            raise ValidationError(
                {"payload_json": "Use um objeto JSON vazio, nao null."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.midia} - T{self.temporada} "
            f"({self.get_provider_metadata_display()} {self.idioma})"
        )
