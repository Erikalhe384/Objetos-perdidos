import uuid
from datetime import timedelta

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone


class Categoria(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    icono = models.CharField(
        max_length=40, default="bi-box", help_text="Clase de Bootstrap Icons, p. ej. bi-phone",
        validators=[RegexValidator(r"^bi-[a-z0-9]+(-[a-z0-9]+)*$", "Usa una clase de Bootstrap Icons, p. ej. bi-phone.")],
    )
    es_documento = models.BooleanField(
        default=False, help_text="Muestra el aviso de no publicar fotos legibles de documentos."
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "categoría"

    def __str__(self):
        return self.nombre


class PuntoCustodia(models.Model):
    nombre = models.CharField(max_length=120)
    bloque = models.CharField(max_length=60, blank=True)
    horario = models.CharField(max_length=120, blank=True)
    activo = models.BooleanField(default=True)
    custodios = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="puntos_custodia")

    class Meta:
        ordering = ["nombre"]
        verbose_name = "punto de custodia"
        verbose_name_plural = "puntos de custodia"

    def __str__(self):
        return f"{self.nombre} ({self.bloque})" if self.bloque else self.nombre


def ruta_imagen(instancia, nombre):
    hoy = timezone.now()
    return f"publicaciones/{hoy:%Y/%m}/{uuid.uuid4().hex}.webp"


class Publicacion(models.Model):
    class Tipo(models.TextChoices):
        PERDIDO = "PERDIDO", "Perdido"
        ENCONTRADO = "ENCONTRADO", "Encontrado"

    class Estado(models.TextChoices):
        PUBLICADO = "PUBLICADO", "Publicado"
        EN_COORDINACION = "EN_COORDINACION", "En coordinación"
        BLOQUEADO = "BLOQUEADO", "Bloqueado"
        EN_REVISION = "EN_REVISION", "En revisión"
        ENTREGADO = "ENTREGADO", "Entregado"
        ENTREGADO_VERIFICADO = "ENTREGADO_VERIFICADO", "Entregado (verificado)"
        SIN_RECLAMAR = "SIN_RECLAMAR", "Sin reclamar"
        CERRADO_POR_AUTOR = "CERRADO_POR_AUTOR", "Cerrado por el autor"

    # Estados que se muestran en el tablero público.
    ESTADOS_VISIBLES = (Estado.PUBLICADO, Estado.EN_COORDINACION)
    ESTADOS_FINALES = (Estado.ENTREGADO, Estado.ENTREGADO_VERIFICADO, Estado.CERRADO_POR_AUTOR)

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PUBLICADO, db_index=True)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="publicaciones")
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT)

    titulo = models.CharField("título", max_length=100)
    descripcion = models.TextField("descripción pública", max_length=1000)
    rasgo_verificador = models.CharField(
        "rasgo verificador (oculto)", max_length=300, blank=True,
        help_text="Un detalle que solo el dueño conocería. Nunca se publica.",
    )
    imagen = models.ImageField(upload_to=ruta_imagen, blank=True)

    facultad = models.ForeignKey("usuarios.Facultad", null=True, blank=True, on_delete=models.SET_NULL)
    bloque = models.CharField(max_length=60, blank=True)
    aula = models.CharField(max_length=40, blank=True)
    lugar_referencia = models.CharField("referencia del lugar", max_length=200, blank=True)
    fecha_suceso = models.DateField("fecha en que se perdió / encontró")
    punto_custodia = models.ForeignKey(
        PuntoCustodia, null=True, blank=True, on_delete=models.SET_NULL,
        help_text="Si dejaste el objeto en vigilancia o secretaría, indícalo aquí.",
    )

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)
    expira_en = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "publicación"
        verbose_name_plural = "publicaciones"
        indexes = [models.Index(fields=["estado", "tipo", "-creado"])]

    def __str__(self):
        return f"[{self.get_tipo_display()}] {self.titulo}"

    def get_absolute_url(self):
        return reverse("publicaciones:detalle", args=[self.pk])

    @property
    def foto(self):
        """La imagen solo si el archivo existe; si se borró del disco, el aviso se muestra como sin foto."""
        if not self.imagen:
            return None
        if not hasattr(self, "_foto"):
            self._foto = self.imagen if self.imagen.storage.exists(self.imagen.name) else None
        return self._foto

    @staticmethod
    def calcular_expiracion(desde=None):
        return (desde or timezone.now()) + timedelta(days=settings.OBJPER["DIAS_SIN_RECLAMAR"])

    def save(self, *args, **kwargs):
        if not self.expira_en:
            self.expira_en = self.calcular_expiracion()
        super().save(*args, **kwargs)

    # --- Permisos ----------------------------------------------------------

    def es_autor(self, usuario):
        return usuario.is_authenticated and usuario.pk == self.autor_id

    def puede_ver(self, usuario):
        return self.estado in self.ESTADOS_VISIBLES or self.es_autor(usuario) or getattr(usuario, "es_admin", False)

    def puede_editar(self, usuario):
        return self.es_autor(usuario) and self.estado == self.Estado.PUBLICADO

    # --- Transiciones ------------------------------------------------------

    def transicionar(self, nuevo, actor=None, desde=None, nota="", **cambios):
        """Cambia de estado solo si el estado actual está en `desde`.

        Usa una actualización condicional (`UPDATE ... WHERE estado IN (...)`), que es
        atómica tanto en SQLite como en PostgreSQL: si dos peticiones compiten, solo
        una afecta la fila. Devuelve True si la transición se aplicó.
        """
        desde = tuple(desde or (self.estado,))
        with transaction.atomic():
            filas = Publicacion.objects.filter(pk=self.pk, estado__in=desde).update(
                estado=nuevo, actualizado=timezone.now(), **cambios
            )
            if filas != 1:
                self.refresh_from_db()
                return False
            anterior = self.estado
            self.refresh_from_db()
            RegistroEstado.objects.create(
                publicacion=self, anterior=anterior, nuevo=nuevo, actor=actor, nota=nota
            )
        return True

    def registrar(self, actor, nota):
        """Anota en la bitácora un evento que no cambia el estado de la publicación."""
        RegistroEstado.objects.create(publicacion=self, anterior=self.estado, nuevo=self.estado,
                                      actor=actor, nota=nota)

    def coordinacion_en_curso(self):
        return self.coordinaciones.filter(estado__in=["SOLICITADA", "ACTIVA", "REVISION"]).first()

    def cerrar_por_autor(self, actor):
        return self.transicionar(
            self.Estado.CERRADO_POR_AUTOR, actor, desde=[self.Estado.PUBLICADO, self.Estado.SIN_RECLAMAR],
            nota="Cerrado por el autor",
        )

    def republicar(self, actor):
        return self.transicionar(
            self.Estado.PUBLICADO, actor, desde=[self.Estado.SIN_RECLAMAR],
            nota="Republicado por el autor", expira_en=self.calcular_expiracion(),
        )


class RegistroEstado(models.Model):
    """Bitácora de auditoría de cada cambio de estado."""

    publicacion = models.ForeignKey(Publicacion, on_delete=models.CASCADE, related_name="historial")
    anterior = models.CharField(max_length=20, blank=True)
    nuevo = models.CharField(max_length=20)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    nota = models.CharField(max_length=200, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de estado"
        verbose_name_plural = "registros de estado"

    def __str__(self):
        return f"{self.publicacion_id}: {self.anterior or '—'} → {self.nuevo}"
