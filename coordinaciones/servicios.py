"""Reglas del flujo de coordinación y PIN (secciones 3 y 4 del documento de arquitectura).

Cada operación cambia la coordinación y la publicación dentro de una misma transacción,
con actualizaciones condicionales (`UPDATE ... WHERE estado = ...`). Si dos peticiones
compiten, solo una afecta la fila; la otra recibe `ErrorCoordinacion`.
"""

import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from publicaciones.models import Publicacion
from usuarios.correo import enviar_correo
from usuarios.models import Usuario

from .models import Coordinacion, IntentoPin

log = logging.getLogger(__name__)
P = Publicacion.Estado
C = Coordinacion.Estado


class ErrorCoordinacion(Exception):
    """Una regla de negocio impide la operación. El mensaje se muestra al usuario."""


def _param(nombre):
    return settings.OBJPER[nombre]


def generar_pin():
    return f"{secrets.randbelow(10000):04d}"


# --- Notificaciones ------------------------------------------------------------

def _avisar(destinatarios, asunto, mensaje, coordinacion, pin=None, enlace=None):
    """Envía el aviso por correo cuando la transacción se confirma.

    Un fallo de SMTP no deshace la operación. El PIN solo se incluye en el correo del dueño.
    """
    unicos = {u.pk: u for u in destinatarios if u is not None and u.email}
    enlace = enlace or settings.OBJPER["SITIO_URL"].rstrip("/") + coordinacion.get_absolute_url()
    dueno_id = coordinacion.dueno_id

    def enviar():
        for usuario in unicos.values():
            try:
                enviar_correo(
                    f"{asunto} — Objetos Perdidos", "coordinaciones/correos/aviso",
                    {"usuario": usuario, "asunto": asunto, "mensaje": mensaje, "enlace": enlace,
                     "pin": pin if usuario.pk == dueno_id else None},
                    usuario.email,
                )
            except Exception:  # noqa: BLE001 - el aviso es secundario a la operación
                log.exception("No se pudo enviar el aviso '%s' a %s", asunto, usuario.email)

    transaction.on_commit(enviar)


def _custodios(publicacion):
    punto = publicacion.punto_custodia
    return list(punto.custodios.all()) if punto and punto.activo else []


def _administradores():
    return list(Usuario.objects.filter(Q(rol=Usuario.Rol.ADMIN) | Q(is_superuser=True), is_active=True))


# --- Límites --------------------------------------------------------------------

def usuario_bloqueado(usuario):
    return bool(usuario.bloqueado_hasta and usuario.bloqueado_hasta > timezone.now())


def _exigir_no_bloqueado(usuario):
    if usuario_bloqueado(usuario):
        hora = timezone.localtime(usuario.bloqueado_hasta).strftime("%d/%m %H:%M")
        raise ErrorCoordinacion(
            f"Por seguridad no puedes solicitar coordinaciones ni ingresar PINs hasta el {hora}, "
            "por acumular demasiados intentos fallidos."
        )


def coordinaciones_en_curso(usuario):
    return Coordinacion.objects.filter(solicitante=usuario, estado__in=Coordinacion.ESTADOS_EN_CURSO).count()


# --- Transiciones ------------------------------------------------------------------

def _mover_coordinacion(coordinacion, desde, nuevo, **cambios):
    filas = Coordinacion.objects.filter(pk=coordinacion.pk, estado__in=desde).update(estado=nuevo, **cambios)
    if filas != 1:
        raise ErrorCoordinacion("La coordinación cambió mientras tanto. Recarga la página.")
    coordinacion.refresh_from_db()


def _mover_publicacion(publicacion, desde, nuevo, actor, nota, **cambios):
    if not publicacion.transicionar(nuevo, actor, desde=desde, nota=nota, **cambios):
        raise ErrorCoordinacion("La publicación cambió de estado mientras tanto. Recarga la página.")


def accion_solicitud(publicacion):
    return "Lo encontré" if publicacion.tipo == Publicacion.Tipo.PERDIDO else "Es mío"


def solicitar(publicacion, usuario, mensaje):
    """«Lo encontré» (publicación PERDIDO) o «Es mío» (publicación ENCONTRADO)."""
    if publicacion.autor_id == usuario.pk:
        raise ErrorCoordinacion("No puedes solicitar una coordinación sobre tu propia publicación.")
    _exigir_no_bloqueado(usuario)
    maximo = _param("COORDINACIONES_SIMULTANEAS")
    if coordinaciones_en_curso(usuario) >= maximo:
        raise ErrorCoordinacion(
            f"Ya tienes {maximo} solicitudes en curso. Termina o cancela alguna antes de iniciar otra."
        )

    if publicacion.tipo == Publicacion.Tipo.PERDIDO:
        dueno, hallador = publicacion.autor, usuario
    else:
        dueno, hallador = usuario, publicacion.autor
    accion = accion_solicitud(publicacion)

    try:
        with transaction.atomic():
            # Solo una petición logra pasar la publicación de PUBLICADO a EN_COORDINACION.
            if not publicacion.transicionar(P.EN_COORDINACION, usuario, desde=[P.PUBLICADO],
                                            nota=f"Solicitud «{accion}»"):
                raise ErrorCoordinacion("Otra persona ya está coordinando la entrega de este objeto.")
            coordinacion = Coordinacion.objects.create(
                publicacion=publicacion, solicitante=usuario, dueno=dueno, hallador=hallador, mensaje=mensaje,
            )
            _avisar([publicacion.autor, *_custodios(publicacion)], "Nueva solicitud",
                    f"{usuario.get_full_name()} respondió «{accion}» a la publicación «{publicacion.titulo}». "
                    f"Revisa su mensaje y acepta o rechaza en las próximas {_param('HORAS_VENCE_SOLICITUD')} horas.",
                    coordinacion)
    except IntegrityError:
        raise ErrorCoordinacion("Otra persona ya está coordinando la entrega de este objeto.") from None
    return coordinacion


def aceptar(coordinacion, actor):
    if not coordinacion.puede_responder(actor):
        raise ErrorCoordinacion("Solo quien publicó puede aceptar esta solicitud.")
    publicacion = coordinacion.publicacion
    with transaction.atomic():
        _mover_coordinacion(coordinacion, [C.SOLICITADA], C.ACTIVA, pin=generar_pin(),
                            aceptada=timezone.now(), intentos_pin=0, recordatorio_enviado=False)
        publicacion.registrar(actor, "Solicitud aceptada: contactos compartidos")
        horas = _param("HORAS_VENCE_COORDINACION")
        _avisar([coordinacion.dueno], "Solicitud aceptada · tu PIN de entrega",
                f"Ya puedes coordinar la entrega de «{publicacion.titulo}». Cuando tengas el objeto en tus "
                f"manos y compruebes que es tuyo, dicta tu PIN a quien te lo entrega. Tienen {horas} horas.",
                coordinacion, pin=coordinacion.pin)
        _avisar([coordinacion.hallador, *_custodios(publicacion)], "Solicitud aceptada",
                f"Ya puedes coordinar la entrega de «{publicacion.titulo}». Al entregar el objeto, pide al "
                f"dueño su PIN de 4 dígitos e ingrésalo en la plataforma. Tienen {horas} horas.", coordinacion)
    return coordinacion


def rechazar(coordinacion, actor, motivo=""):
    if not coordinacion.puede_responder(actor):
        raise ErrorCoordinacion("Solo quien publicó puede rechazar esta solicitud.")
    with transaction.atomic():
        _mover_coordinacion(coordinacion, [C.SOLICITADA], C.RECHAZADA, cerrada=timezone.now(),
                            motivo=motivo[:300], finalizada_por=actor)
        _mover_publicacion(coordinacion.publicacion, [P.EN_COORDINACION], P.PUBLICADO, actor,
                           "Solicitud rechazada")
        _avisar([coordinacion.solicitante], "Solicitud rechazada",
                f"Tu solicitud sobre «{coordinacion.publicacion.titulo}» fue rechazada."
                + (f" Motivo: {motivo}" if motivo else ""), coordinacion)
    return coordinacion


def cancelar(coordinacion, actor, motivo=""):
    """«No es el objeto / Cancelar acuerdo»: cualquiera de las partes, antes de la entrega."""
    if not coordinacion.participa(actor):
        raise ErrorCoordinacion("No participas en esta coordinación.")
    with transaction.atomic():
        _mover_coordinacion(coordinacion, list(Coordinacion.ESTADOS_EN_CURSO), C.CANCELADA, pin="",
                            cerrada=timezone.now(), motivo=motivo[:300], finalizada_por=actor)
        _mover_publicacion(coordinacion.publicacion, [P.EN_COORDINACION], P.PUBLICADO, actor,
                           "Coordinación cancelada")
        otros = [u for u in (coordinacion.dueno, coordinacion.hallador, *_custodios(coordinacion.publicacion))
                 if u.pk != actor.pk]
        _avisar(otros, "Coordinación cancelada",
                f"{actor.get_full_name()} canceló la coordinación de «{coordinacion.publicacion.titulo}»."
                + (f" Motivo: {motivo}" if motivo else "") + " La publicación vuelve al tablero.", coordinacion)
    return coordinacion


def validar_pin(coordinacion, actor, pin):
    """El hallador (o custodio) digita el PIN que le dicta el dueño.

    Devuelve (correcto, intentos_restantes). Con el último intento fallido la publicación
    pasa a BLOQUEADO; con demasiados fallos en 24 h el usuario queda bloqueado.
    """
    if not coordinacion.actua_como_hallador(actor):
        raise ErrorCoordinacion("Solo quien entrega el objeto puede ingresar el PIN.")
    _exigir_no_bloqueado(actor)
    pin = (pin or "").strip()
    if not (len(pin) == 4 and pin.isdigit()):
        raise ErrorCoordinacion("El PIN tiene 4 dígitos.")

    maximo = _param("PIN_INTENTOS_POR_COORDINACION")
    publicacion = coordinacion.publicacion
    with transaction.atomic():
        actual = Coordinacion.objects.filter(pk=coordinacion.pk, estado=C.ACTIVA).first()
        if actual is None or not actual.pin:
            raise ErrorCoordinacion("Esta coordinación ya no está activa.")
        correcto = secrets.compare_digest(actual.pin, pin)
        IntentoPin.objects.create(coordinacion=actual, usuario=actor, correcto=correcto)

        if correcto:
            _mover_coordinacion(coordinacion, [C.ACTIVA], C.CERRADA, pin="", cerrada=timezone.now(),
                                finalizada_por=actor)
            _mover_publicacion(publicacion, [P.EN_COORDINACION], P.ENTREGADO, actor, "Entregado con PIN")
            _avisar([coordinacion.dueno, coordinacion.hallador], "Entrega confirmada",
                    f"La entrega de «{publicacion.titulo}» quedó registrada. ¡Gracias!", coordinacion)
            return True, maximo

        Coordinacion.objects.filter(pk=coordinacion.pk).update(intentos_pin=F("intentos_pin") + 1)
        coordinacion.refresh_from_db()
        restantes = max(maximo - coordinacion.intentos_pin, 0)
        if restantes == 0:
            _mover_coordinacion(coordinacion, [C.ACTIVA], C.BLOQUEADA, pin="", finalizada_por=actor,
                                motivo="Límite de intentos de PIN")
            _mover_publicacion(publicacion, [P.EN_COORDINACION], P.BLOQUEADO, actor,
                               f"Bloqueado tras {maximo} PIN incorrectos")
            _avisar([coordinacion.dueno, coordinacion.hallador], "Entrega bloqueada",
                    f"Se ingresaron {maximo} PIN incorrectos en «{publicacion.titulo}». "
                    "La administración revisará el caso.", coordinacion)
            _avisar(_administradores(), "Publicación bloqueada",
                    f"La publicación «{publicacion.titulo}» (#{publicacion.pk}) se bloqueó por {maximo} PIN "
                    "incorrectos. Reactívala o anúlala desde Administración → Coordinaciones.", coordinacion)
        _aplicar_limite_usuario(actor)
    return False, restantes


def _aplicar_limite_usuario(usuario):
    # Tras un bloqueo (vencido o levantado por la administración) se empieza a contar de nuevo.
    desde = timezone.now() - timedelta(hours=24)
    if usuario.bloqueado_hasta and usuario.bloqueado_hasta > desde:
        desde = usuario.bloqueado_hasta
    fallidos = IntentoPin.objects.filter(usuario=usuario, correcto=False, fecha__gte=desde).count()
    if fallidos >= _param("PIN_INTENTOS_USUARIO_24H"):
        hasta = timezone.now() + timedelta(hours=24)
        Usuario.objects.filter(pk=usuario.pk).update(bloqueado_hasta=hasta)
        usuario.bloqueado_hasta = hasta


# --- Administración ---------------------------------------------------------------

def reactivar(coordinacion, admin):
    """BLOQUEADO → EN_COORDINACION con PIN nuevo e intentos en 0."""
    with transaction.atomic():
        _mover_coordinacion(coordinacion, [C.BLOQUEADA], C.ACTIVA, pin=generar_pin(), intentos_pin=0,
                            aceptada=timezone.now(), recordatorio_enviado=False, motivo="", finalizada_por=None)
        _mover_publicacion(coordinacion.publicacion, [P.BLOQUEADO], P.EN_COORDINACION, admin,
                           "Coordinación reactivada por la administración")
        _avisar([coordinacion.dueno], "Coordinación reactivada · nuevo PIN",
                f"La administración reactivó la entrega de «{coordinacion.publicacion.titulo}». "
                "Tu PIN anterior ya no sirve; usa el nuevo.", coordinacion, pin=coordinacion.pin)
        _avisar([coordinacion.hallador], "Coordinación reactivada",
                f"La administración reactivó la entrega de «{coordinacion.publicacion.titulo}».", coordinacion)
    return coordinacion


def anular(coordinacion, admin):
    """BLOQUEADO → PUBLICADO; la coordinación queda como BLOQUEADA en el historial."""
    if coordinacion.estado != C.BLOQUEADA:
        raise ErrorCoordinacion("Solo se pueden anular coordinaciones bloqueadas.")
    with transaction.atomic():
        _mover_publicacion(coordinacion.publicacion, [P.BLOQUEADO], P.PUBLICADO, admin,
                           "Coordinación anulada por la administración")
        Coordinacion.objects.filter(pk=coordinacion.pk).update(
            motivo="Anulada por la administración", cerrada=timezone.now())
    return coordinacion


# --- Tareas programadas -----------------------------------------------------------

def procesar_vencimientos(ahora=None):
    """Vence solicitudes (48 h) y coordinaciones activas (72 h) y envía recordatorios (24 h)."""
    ahora = ahora or timezone.now()
    resultado = {"solicitudes_vencidas": 0, "coordinaciones_vencidas": 0, "recordatorios": 0}

    def vencer(coordinacion, desde, nota):
        try:
            with transaction.atomic():
                _mover_coordinacion(coordinacion, [desde], C.VENCIDA, pin="", cerrada=ahora)
                _mover_publicacion(coordinacion.publicacion, [P.EN_COORDINACION], P.PUBLICADO, None, nota)
                _avisar([coordinacion.dueno, coordinacion.hallador], "Coordinación vencida",
                        f"{nota} en «{coordinacion.publicacion.titulo}». La publicación vuelve al tablero.",
                        coordinacion)
            return 1
        except ErrorCoordinacion:
            return 0

    limite = ahora - timedelta(hours=_param("HORAS_VENCE_SOLICITUD"))
    for c in Coordinacion.objects.filter(estado=C.SOLICITADA, solicitada__lte=limite).select_related("publicacion"):
        resultado["solicitudes_vencidas"] += vencer(c, C.SOLICITADA, "La solicitud venció sin respuesta")

    limite = ahora - timedelta(hours=_param("HORAS_VENCE_COORDINACION"))
    for c in Coordinacion.objects.filter(estado=C.ACTIVA, aceptada__lte=limite).select_related("publicacion"):
        resultado["coordinaciones_vencidas"] += vencer(c, C.ACTIVA, "La coordinación venció sin entrega")

    limite = ahora - timedelta(hours=_param("HORAS_RECORDATORIO"))
    pendientes = Coordinacion.objects.filter(estado=C.ACTIVA, aceptada__lte=limite, recordatorio_enviado=False)
    for c in pendientes.select_related("publicacion", "dueno", "hallador"):
        with transaction.atomic():
            if Coordinacion.objects.filter(pk=c.pk, recordatorio_enviado=False).update(recordatorio_enviado=True):
                vence = timezone.localtime(c.aceptada + timedelta(hours=_param("HORAS_VENCE_COORDINACION")))
                _avisar([c.dueno, c.hallador, *_custodios(c.publicacion)], "Recordatorio de entrega",
                        f"La entrega de «{c.publicacion.titulo}» sigue pendiente. Si no se cierra con el PIN "
                        f"antes del {vence:%d/%m %H:%M}, la coordinación vencerá.", c)
                resultado["recordatorios"] += 1
    return resultado
