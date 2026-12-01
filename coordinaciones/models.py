from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone


class CoordinacionQuerySet(models.QuerySet):
    def de_usuario(self, usuario):
        """Coordinaciones en las que participa: como solicitante, dueño, hallador o custodio del punto."""
        return self.filter(
            Q(solicitante=usuario) | Q(dueno=usuario) | Q(hallador=usuario)
            | Q(publicacion__tipo="ENCONTRADO", publicacion__punto_custodia__activo=True,
                publicacion__punto_custodia__custodios=usuario)
        ).distinct()

    def por_atender(self, usuario):
        """Solicitudes que debe responder, entregas activas y evidencias de la otra parte por revisar."""
        evidencia_ajena = Q(
            estado="REVISION", evidencias__estado="PENDIENTE", evidencias__respuesta="",
            evidencias__plazo_objecion__gt=timezone.now(),
        ) & ~Q(evidencias__subida_por=usuario)
        return self.de_usuario(usuario).filter(
            Q(estado="ACTIVA") | (Q(estado="SOLICITADA") & ~Q(solicitante=usuario)) | evidencia_ajena
        ).distinct()


class Coordinacion(models.Model):
    """Una solicitud «Lo encontré» / «Es mío» y, si se acepta, el acuerdo de entrega con PIN."""

    objects = CoordinacionQuerySet.as_manager()

    class Estado(models.TextChoices):
        SOLICITADA = "SOLICITADA", "Solicitada"
        ACTIVA = "ACTIVA", "Activa"
        CERRADA = "CERRADA", "Entregada"
        RECHAZADA = "RECHAZADA", "Rechazada"
        CANCELADA = "CANCELADA", "Cancelada"
        VENCIDA = "VENCIDA", "Vencida"
        BLOQUEADA = "BLOQUEADA", "Bloqueada"
        REVISION = "REVISION", "En revisión"

    ESTADOS_EN_CURSO = (Estado.SOLICITADA, Estado.ACTIVA)

    publicacion = models.ForeignKey("publicaciones.Publicacion", on_delete=models.CASCADE,
                                    related_name="coordinaciones")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="solicitudes")
    # Papeles fijos: el dueño siempre tiene el PIN y el hallador siempre lo digita.
    dueno = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="coordinaciones_como_dueno", verbose_name="dueño")
    hallador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="coordinaciones_como_hallador")
    mensaje = models.TextField(max_length=600)

    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.SOLICITADA, db_index=True)
    pin = models.CharField(max_length=4, blank=True)
    intentos_pin = models.PositiveSmallIntegerField(default=0)
    recordatorio_enviado = models.BooleanField(default=False)

    solicitada = models.DateTimeField(auto_now_add=True)
    aceptada = models.DateTimeField(null=True, blank=True)
    cerrada = models.DateTimeField(null=True, blank=True)
    motivo = models.CharField("motivo de rechazo o cancelación", max_length=300, blank=True)
    finalizada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-solicitada"]
        verbose_name = "coordinación"
        verbose_name_plural = "coordinaciones"
        constraints = [
            # Respaldo en la base de datos: una sola coordinación en curso por publicación.
            models.UniqueConstraint(
                fields=["publicacion"], condition=Q(estado__in=["SOLICITADA", "ACTIVA"]),
                name="una_coordinacion_en_curso",
            ),
        ]

    def __str__(self):
        return f"Coordinación #{self.pk} · {self.publicacion.titulo}"

    def get_absolute_url(self):
        return reverse("coordinaciones:detalle", args=[self.pk])

    @property
    def en_curso(self):
        return self.estado in self.ESTADOS_EN_CURSO

    def vence_en(self):
        """Momento en que la tarea programada vencerá la solicitud o la coordinación activa."""
        if self.estado == self.Estado.SOLICITADA:
            return self.solicitada + timedelta(hours=settings.OBJPER["HORAS_VENCE_SOLICITUD"])
        if self.estado == self.Estado.ACTIVA and self.aceptada:
            return self.aceptada + timedelta(hours=settings.OBJPER["HORAS_VENCE_COORDINACION"])
        return None

    # --- Papeles -----------------------------------------------------------

    def es_custodio(self, usuario):
        punto = self.publicacion.punto_custodia
        return bool(
            usuario.is_authenticated and punto and punto.activo
            and self.hallador_id == self.publicacion.autor_id
            and punto.custodios.filter(pk=usuario.pk).exists()
        )

    def actua_como_hallador(self, usuario):
        """El hallador, o un custodio del punto donde quedó el objeto."""
        return usuario.pk == self.hallador_id or self.es_custodio(usuario)

    def puede_responder(self, usuario):
        """Quien publicó (o el custodio del punto) acepta o rechaza la solicitud."""
        return usuario.pk == self.publicacion.autor_id or self.es_custodio(usuario)

    def participa(self, usuario):
        return usuario.pk in (self.dueno_id, self.hallador_id, self.solicitante_id) or self.es_custodio(usuario)


class IntentoPin(models.Model):
    """Cada intento de ingresar un PIN: alimenta el límite por usuario y la auditoría."""

    coordinacion = models.ForeignKey(Coordinacion, on_delete=models.CASCADE, related_name="intentos")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="intentos_pin")
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    correcto = models.BooleanField()

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "intento de PIN"
        verbose_name_plural = "intentos de PIN"
