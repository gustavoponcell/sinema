"""Player app models."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from catalogo.models import TipoMidia


class OrigemReproducao(models.TextChoices):
    SUPERFLIX_IFRAME = "superflix_iframe", "SuperFlix iframe"
    POMFY_IFRAME = "pomfy_iframe", "Pomfy iframe"
    BETTERFLIX_IFRAME = "betterflix_iframe", "BetterFlix iframe"


class ProviderReproducao(models.TextChoices):
    SUPERFLIX = "superflix", "SuperFlix"
    POMFY = "pomfy", "Pomfy"
    BETTERFLIX = "betterflix", "BetterFlix"


class HistoricoReproducao(models.Model):
    midia = models.ForeignKey(
        "catalogo.Midia",
        on_delete=models.CASCADE,
        related_name="historico_reproducao",
    )
    temporada = models.PositiveIntegerField(null=True, blank=True)
    episodio = models.PositiveIntegerField(null=True, blank=True)
    acessado_em = models.DateTimeField(auto_now_add=True)
    origem_reproducao = models.CharField(
        max_length=40,
        choices=OrigemReproducao.choices,
        default=OrigemReproducao.SUPERFLIX_IFRAME,
    )

    class Meta:
        verbose_name = "historico de reproducao"
        verbose_name_plural = "historicos de reproducao"
        ordering = ["-acessado_em"]
        constraints = [
            models.CheckConstraint(
                condition=Q(episodio__isnull=True) | Q(temporada__isnull=False),
                name="player_historico_episodio_exige_temporada",
            ),
        ]

    def clean(self):
        super().clean()
        if self.episodio is not None and self.temporada is None:
            raise ValidationError({"temporada": "Informe a temporada do episodio."})
        if (self.temporada is not None or self.episodio is not None) and (
            self.midia.tipo == TipoMidia.FILME
        ):
            raise ValidationError("Filmes nao devem ter temporada ou episodio.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        if self.temporada and self.episodio:
            return f"{self.midia} - T{self.temporada}E{self.episodio}"
        return f"{self.midia} - acesso"


class ProgressoSerie(models.Model):
    midia = models.OneToOneField(
        "catalogo.Midia",
        on_delete=models.CASCADE,
        related_name="progresso_serie",
    )
    temporada_atual = models.PositiveIntegerField()
    episodio_atual = models.PositiveIntegerField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "progresso de serie"
        verbose_name_plural = "progressos de series"
        ordering = ["-atualizado_em"]

    def clean(self):
        super().clean()
        tipos_validos = {TipoMidia.SERIE, TipoMidia.ANIME, TipoMidia.DORAMA}
        if self.midia.tipo not in tipos_validos:
            raise ValidationError(
                {"midia": "Progresso so e valido para serie, anime ou dorama."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.midia} - T{self.temporada_atual}E{self.episodio_atual}"


class PreferenciaReproducao(models.Model):
    tipo = models.CharField(max_length=20, choices=TipoMidia.choices)
    external_id = models.CharField(max_length=120)
    provider = models.CharField(max_length=30, choices=ProviderReproducao.choices)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "preferencia de reproducao"
        verbose_name_plural = "preferencias de reproducao"
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "external_id"],
                name="player_preferencia_tipo_external_unica",
            ),
        ]

    def __str__(self):
        return f"{self.tipo}:{self.external_id} -> {self.provider}"


class PlayerFeedback(models.Model):
    tipo = models.CharField(max_length=20, choices=TipoMidia.choices)
    external_id = models.CharField(max_length=120)
    temporada = models.PositiveIntegerField(null=True, blank=True)
    episodio = models.PositiveIntegerField(null=True, blank=True)
    provider = models.CharField(max_length=30, choices=ProviderReproducao.choices)
    funcionou = models.BooleanField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "feedback de player"
        verbose_name_plural = "feedbacks de player"
        ordering = ["-criado_em"]
        constraints = [
            models.CheckConstraint(
                condition=Q(episodio__isnull=True) | Q(temporada__isnull=False),
                name="player_feedback_episodio_exige_temporada",
            ),
        ]

    def clean(self):
        super().clean()
        if self.episodio is not None and self.temporada is None:
            raise ValidationError({"temporada": "Informe a temporada do episodio."})
        if (self.temporada is not None or self.episodio is not None) and (
            self.tipo == TipoMidia.FILME
        ):
            raise ValidationError("Filmes nao devem ter temporada ou episodio.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        status = "funcionou" if self.funcionou else "nao funcionou"
        return f"{self.tipo}:{self.external_id} {self.provider} {status}"
