import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models import Q
from django.utils import timezone


def almacen_evidencias():
    """Las evidencias se guardan fuera de MEDIA: solo se sirven a través de una vista con permisos."""
    return FileSystemStorage(location=settings.EVIDENCIAS_ROOT)


def ruta_evidencia(instancia, nombre):
    hoy = timezone.now()
    return f"{hoy:%Y/%m}/{uuid.uuid4().hex}.webp"


class Evidencia(models.Model):
    """Captura del acuerdo o foto de la entrega cuando no se ingresó el PIN.

    La otra parte tiene un plazo para confirmar u objetar; luego decide el administrador.
    """

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        APROBADA = "APROBADA", "Aprobada"
        RECHAZADA = "RECHAZADA", "Rechazada"

    class Respuesta(models.TextChoices):
        SIN_RESPUESTA = "", "Sin respuesta"
        CONFIRMA = "CONFIRMA", "Confirma la entrega"
        OBJETA = "OBJETA", "Objeta"

    coordinacion = models.ForeignKey("coordinaciones.Coordinacion", on_delete=models.CASCADE,
                                     related_name="evidencias")
    subida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    archivo = models.ImageField(upload_to=ruta_evidencia, storage=almacen_evidencias, blank=True)
    comentario = models.TextField(max_length=600)
    fecha = models.DateTimeField(auto_now_add=True)
    plazo_objecion = models.DateTimeField()
    # Estado de la coordinación antes de pasar a revisión, para devolverla si se rechaza.
    estado_previo = models.CharField(max_length=10)

    respuesta = models.CharField(max_length=8, choices=Respuesta.choices, blank=True, default="")
    texto_respuesta = models.CharField("comentario de la otra parte", max_length=600, blank=True)
    respondida_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="+")
    respondida_en = models.DateTimeField(null=True, blank=True)

    estado = models.CharField(max_length=9, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    decidida_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")
    decidida_en = models.DateTimeField(null=True, blank=True)
    nota_decision = models.CharField("nota del administrador", max_length=300, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "evidencia"
        verbose_name_plural = "evidencias"
        constraints = [
            models.UniqueConstraint(fields=["coordinacion"], condition=Q(estado="PENDIENTE"),
                                    name="una_evidencia_pendiente"),
        ]

    def __str__(self):
        return f"Evidencia #{self.pk} · {self.coordinacion.publicacion.titulo}"

    @property
    def plazo_vencido(self):
        return timezone.now() >= self.plazo_objecion

    @property
    def lista_para_decidir(self):
        """El administrador aprueba cuando la otra parte confirmó o pasó el plazo de objeción."""
        return self.estado == self.Estado.PENDIENTE and (
            self.respuesta == self.Respuesta.CONFIRMA or self.plazo_vencido)

    def contraparte_de(self, usuario_id):
        c = self.coordinacion
        return c.hallador_id if usuario_id == c.dueno_id else c.dueno_id


class PeriodoAcademico(models.Model):
    """Ciclos para filtrar las estadísticas (p. ej. 2026-I, 2026-II)."""

    nombre = models.CharField(max_length=20, unique=True)
    inicio = models.DateField()
    fin = models.DateField()

    class Meta:
        ordering = ["-inicio"]
        verbose_name = "periodo académico"
        verbose_name_plural = "periodos académicos"

    def __str__(self):
        return self.nombre
