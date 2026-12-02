"""
Configuración del Sistema de Objetos Perdidos.

Todos los valores sensibles o dependientes del entorno se leen de variables
de entorno (o del archivo `.env` en la raíz). Ver `.env.example`.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env(ruta: Path) -> None:
    """Carga un archivo .env sencillo (CLAVE=valor) sin sobrescribir el entorno."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env(BASE_DIR / ".env")


def env(clave, defecto=None):
    """Lee una variable de entorno; si está vacía, usa el valor por defecto."""
    return os.environ.get(clave) or defecto


def env_bool(clave, defecto=False):
    return env(clave, str(defecto)).lower() in ("1", "true", "si", "sí", "yes")


def env_lista(clave, defecto=""):
    return [x.strip() for x in env(clave, defecto).split(",") if x.strip()]


# --- Seguridad -------------------------------------------------------------

DEBUG = env_bool("DEBUG", True)
SECRET_KEY = env("SECRET_KEY", "dev-inseguro-cambiar-en-produccion" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("Define SECRET_KEY en el entorno para producción.")

ALLOWED_HOSTS = env_lista("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_lista("CSRF_TRUSTED_ORIGINS", "")

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# --- Aplicaciones ----------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "usuarios",
    "publicaciones",
    "coordinaciones",
    "portal",
    "auditoria",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "portal.datos_prueba.Middleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "coordinaciones.context_processors.pendientes",
                "portal.context_processors.portal",
                "auditoria.context_processors.pendientes",
                "portal.datos_prueba.contexto",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Base de datos ---------------------------------------------------------
# SQLite por defecto; DB_ENGINE=postgresql para producción.

if env("DB_ENGINE", "sqlite") == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME", "objper"),
            "USER": env("DB_USER", "objper"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
    # Interruptor de datos de prueba (solo desarrollo): ver portal/datos_prueba.py.
    DATOS_PRUEBA = DEBUG
    if DATOS_PRUEBA:
        for _alias in ("peor", "vacio", "uno"):
            DATABASES[_alias] = {"ENGINE": "django.db.backends.sqlite3",
                                 "NAME": BASE_DIR / "privado" / "datos_prueba" / f"{_alias}.sqlite3"}
        DATABASE_ROUTERS = ["portal.datos_prueba.Router"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Autenticación ---------------------------------------------------------

AUTH_USER_MODEL = "usuarios.Usuario"
# Permite que el formulario de login distinga "cuenta sin verificar".
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.AllowAllUsersModelBackend"]
LOGIN_URL = "usuarios:login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "inicio"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Validez de los enlaces de verificación y de restablecer contraseña (segundos).
PASSWORD_RESET_TIMEOUT = 60 * 60 * 72

# --- Internacionalización --------------------------------------------------

LANGUAGE_CODE = "es"
TIME_ZONE = env("TIME_ZONE", "America/Lima")
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos y media --------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", BASE_DIR / "media"))
# Evidencias de entrega: fuera de MEDIA, solo accesibles mediante una vista con permisos.
EVIDENCIAS_ROOT = Path(env("EVIDENCIAS_ROOT", BASE_DIR / "privado" / "evidencias"))

# Tamaño máximo aceptado en la subida, antes de comprimir.
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# --- Correo ----------------------------------------------------------------
# Sin EMAIL_HOST, los correos se imprimen en la consola (desarrollo).

if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Objetos Perdidos <no-responder@localhost>")

# --- Parámetros del negocio (sección 10 del documento de arquitectura) -----

OBJPER = {
    "NOMBRE_INSTITUCION": env("NOMBRE_INSTITUCION", "Universidad"),
    # Nombre del portal que agrupa los módulos (saludo y barra superior).
    "NOMBRE_SISTEMA": env("NOMBRE_SISTEMA", "Sistema de Gestión Académica"),
    # Dirección pública del sitio, para los enlaces de los correos que envían las tareas programadas.
    "SITIO_URL": env("SITIO_URL", "http://127.0.0.1:8000"),
    # Código de país que se antepone a los números locales en los enlaces de WhatsApp.
    "PREFIJO_TELEFONO": env("PREFIJO_TELEFONO", "51"),
    # Dominios permitidos para alumnos regulares, separados por coma.
    "DOMINIOS_INSTITUCIONALES": env_lista("DOMINIOS_INSTITUCIONALES", "universidad.edu"),
    "PIN_INTENTOS_POR_COORDINACION": 3,
    "PIN_INTENTOS_USUARIO_24H": 5,
    "COORDINACIONES_SIMULTANEAS": 3,
    "HORAS_VENCE_SOLICITUD": 48,
    "HORAS_RECORDATORIO": 24,
    "HORAS_VENCE_COORDINACION": 72,
    "DIAS_EVIDENCIA_TRAS_VENCER": 7,
    "HORAS_OBJECION_EVIDENCIA": 48,
    "DIAS_RETENCION_EVIDENCIA": 180,
    # Margen de días entre la fecha de pérdida y la de hallazgo para sugerir coincidencias.
    "DIAS_COINCIDENCIA": 15,
    "DIAS_SIN_RECLAMAR": 30,
    "IMAGEN_MAX_BYTES": 2 * 1024 * 1024,
    "IMAGEN_SUBIDA_MAX_BYTES": 10 * 1024 * 1024,
    "IMAGEN_LADO_MAX_PX": 1600,
}
