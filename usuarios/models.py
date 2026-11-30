from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models


class Facultad(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    sigla = models.CharField(max_length=20, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "facultades"

    def __str__(self):
        return self.nombre


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def _crear(self, email, password, **extra):
        if not email:
            raise ValueError("El correo es obligatorio.")
        usuario = self.model(email=self.normalize_email(email).lower(), **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._crear(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, is_active=True,
                     email_verificado=True, rol=Usuario.Rol.ADMIN)
        return self._crear(email, password, **extra)


telefono_validator = RegexValidator(
    r"^\+?[0-9 ]{7,16}$", "Ingresa un número válido (solo dígitos, opcionalmente con +)."
)


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        ESTUDIANTE = "ESTUDIANTE", "Estudiante"
        CUSTODIO = "CUSTODIO", "Custodio"
        ADMIN = "ADMIN", "Administrador"

    class Tipo(models.TextChoices):
        REGULAR = "REGULAR", "Alumno regular"
        PREUNIVERSITARIO = "PREUNIVERSITARIO", "Preuniversitario"

    class MedioContacto(models.TextChoices):
        WHATSAPP = "WHATSAPP", "WhatsApp"
        TELEFONO = "TELEFONO", "Llamada telefónica"
        CORREO = "CORREO", "Correo electrónico"

    username = None
    email = models.EmailField("correo", unique=True)
    first_name = models.CharField("nombres", max_length=150)
    last_name = models.CharField("apellidos", max_length=150)

    rol = models.CharField(max_length=12, choices=Rol.choices, default=Rol.ESTUDIANTE)
    tipo = models.CharField(max_length=16, choices=Tipo.choices, default=Tipo.REGULAR)
    facultad = models.ForeignKey(Facultad, null=True, blank=True, on_delete=models.SET_NULL)
    codigo_postulante = models.CharField(max_length=30, blank=True)

    telefono = models.CharField(max_length=20, blank=True, validators=[telefono_validator])
    medio_preferido = models.CharField(
        "medio de contacto preferido", max_length=10,
        choices=MedioContacto.choices, default=MedioContacto.WHATSAPP,
    )
    email_verificado = models.BooleanField(default=False)
    acepto_consentimiento = models.DateTimeField(null=True, blank=True)
    # Límite de intentos fallidos de PIN por usuario: impide solicitar e ingresar PINs hasta esa fecha.
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"

    def __str__(self):
        return self.get_full_name() or self.email

    @property
    def es_admin(self):
        return self.rol == self.Rol.ADMIN or self.is_superuser

    @property
    def nombre_corto(self):
        return self.first_name.split(" ")[0] if self.first_name else self.email.split("@")[0]


def dominio_institucional(email: str) -> bool:
    dominio = email.rsplit("@", 1)[-1].lower()
    permitidos = [d.lower().lstrip("@") for d in settings.OBJPER["DOMINIOS_INSTITUCIONALES"]]
    return any(dominio == d or dominio.endswith("." + d) for d in permitidos)


class Postulante(models.Model):
    """Lista de preuniversitarios habilitados, importada por el admin cada ciclo."""

    codigo = models.CharField("código de postulante", max_length=30, unique=True)
    nombres = models.CharField(max_length=200, blank=True)
    ciclo = models.CharField(max_length=40, blank=True)
    activo = models.BooleanField(default=True)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="postulante",
    )
    importado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} {self.nombres}".strip()
