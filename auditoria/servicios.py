"""Evidencias excepcionales de entrega (sección 3 del documento de arquitectura).

Si no se ingresó el PIN, cualquiera de las partes sube una captura o foto mientras la
coordinación está ACTIVA o hasta N días después de VENCIDA. La publicación pasa a
EN_REVISION, la otra parte puede confirmar u objetar durante el plazo y luego decide
el administrador.
"""

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from coordinaciones.models import Coordinacion
from coordinaciones.servicios import (ErrorCoordinacion, _administradores, _avisar, _custodios,
                                      _mover_coordinacion, _mover_publicacion)
from publicaciones.models import Publicacion
from usuarios.models import Usuario

from .models import Evidencia

P = Publicacion.Estado
C = Coordinacion.Estado
E = Evidencia.Estado


def _param(nombre):
    return settings.OBJPER[nombre]


def _enlace_admin(evidencia):
    return settings.OBJPER["SITIO_URL"].rstrip("/") + reverse("auditoria:evidencia", args=[evidencia.pk])


def evidencia_pendiente(coordinacion):
    return coordinacion.evidencias.filter(estado=E.PENDIENTE).first()


def motivo_no_subir(coordinacion, usuario):
    """Devuelve None si el usuario puede subir una evidencia, o el motivo por el que no."""
    if not (usuario.pk in (coordinacion.dueno_id, coordinacion.hallador_id) or coordinacion.es_custodio(usuario)):
        return "Solo las partes de la entrega pueden subir una evidencia."
    publicacion = coordinacion.publicacion
    if coordinacion.estado == C.ACTIVA:
        return None if publicacion.estado == P.EN_COORDINACION else "La publicación cambió de estado."
    if coordinacion.estado == C.VENCIDA:
        dias = _param("DIAS_EVIDENCIA_TRAS_VENCER")
        if not coordinacion.cerrada or coordinacion.cerrada < timezone.now() - timedelta(days=dias):
            return f"Solo se aceptan evidencias hasta {dias} días después de que vence la coordinación."
        if publicacion.estado != P.PUBLICADO:
            return "La publicación ya no está disponible para registrar esta entrega."
        if publicacion.coordinaciones.filter(solicitada__gt=coordinacion.solicitada).exists():
            return "Después de esta coordinación hubo otra solicitud sobre la publicación."
        return None
    return "Esta coordinación no admite evidencias."


def subir(coordinacion, usuario, archivo, comentario):
    motivo = motivo_no_subir(coordinacion, usuario)
    if motivo:
        raise ErrorCoordinacion(motivo)
    previo = coordinacion.estado
    publicacion = coordinacion.publicacion
    horas = _param("HORAS_OBJECION_EVIDENCIA")
    try:
        with transaction.atomic():
            if previo == C.ACTIVA:
                _mover_coordinacion(coordinacion, [C.ACTIVA], C.REVISION, pin="")
                desde = [P.EN_COORDINACION]
            else:
                _mover_coordinacion(coordinacion, [C.VENCIDA], C.REVISION)
                desde = [P.PUBLICADO]
            _mover_publicacion(publicacion, desde, P.EN_REVISION, usuario, "Evidencia de entrega enviada a revisión")
            evidencia = Evidencia(
                coordinacion=coordinacion, subida_por=usuario, comentario=comentario, estado_previo=previo,
                plazo_objecion=timezone.now() + timedelta(hours=horas),
            )
            evidencia.archivo.save("evidencia.webp", archivo, save=False)
            evidencia.save()

            contraparte = Usuario.objects.get(pk=evidencia.contraparte_de(usuario.pk))
            otros = [contraparte]
            if usuario.pk == coordinacion.dueno_id:
                otros += _custodios(publicacion)
            _avisar([u for u in otros if u.pk != usuario.pk], "Evidencia de entrega por revisar",
                    f"{usuario.get_full_name()} indica que la entrega de «{publicacion.titulo}» se realizó sin "
                    f"ingresar el PIN y subió una evidencia. Tienes {horas} horas para confirmarla u objetarla; "
                    "después la revisará la administración.", coordinacion)
            _avisar(_administradores(), "Nueva evidencia de entrega",
                    f"Hay una evidencia de entrega de «{publicacion.titulo}» (#{publicacion.pk}) por auditar. "
                    f"El plazo de objeción termina en {horas} horas.", coordinacion, enlace=_enlace_admin(evidencia))
    except IntegrityError:
        raise ErrorCoordinacion("Ya hay una evidencia pendiente para esta coordinación.") from None
    return evidencia


def puede_responder(evidencia, usuario):
    """La otra parte: si subió el dueño, responde quien entrega (o el custodio); si no, el dueño."""
    c = evidencia.coordinacion
    if evidencia.subida_por_id == c.dueno_id:
        return c.actua_como_hallador(usuario) and usuario.pk != evidencia.subida_por_id
    return usuario.pk == c.dueno_id


def responder(evidencia, usuario, confirma, texto=""):
    if not puede_responder(evidencia, usuario):
        raise ErrorCoordinacion("Solo la otra parte de la entrega puede responder esta evidencia.")
    if evidencia.plazo_vencido:
        raise ErrorCoordinacion("El plazo para responder ya terminó; la administración decidirá.")
    respuesta = Evidencia.Respuesta.CONFIRMA if confirma else Evidencia.Respuesta.OBJETA
    if not confirma and len(texto.strip()) < 10:
        raise ErrorCoordinacion("Explica brevemente por qué objetas la evidencia.")
    with transaction.atomic():
        filas = Evidencia.objects.filter(pk=evidencia.pk, estado=E.PENDIENTE, respuesta="").update(
            respuesta=respuesta, texto_respuesta=texto.strip()[:600], respondida_por=usuario,
            respondida_en=timezone.now())
        if filas != 1:
            raise ErrorCoordinacion("Esta evidencia ya fue respondida o decidida.")
        evidencia.refresh_from_db()
        publicacion = evidencia.coordinacion.publicacion
        publicacion.registrar(usuario, "Evidencia confirmada por la otra parte" if confirma
                              else "Evidencia objetada por la otra parte")
        if confirma:
            aviso = f"{usuario.get_full_name()} confirmó la entrega de «{publicacion.titulo}»."
        else:
            aviso = f"{usuario.get_full_name()} objetó la evidencia de «{publicacion.titulo}»: {evidencia.texto_respuesta}"
        _avisar(_administradores(), "Respuesta a una evidencia", aviso, evidencia.coordinacion,
                enlace=_enlace_admin(evidencia))
        if not confirma:
            _avisar([evidencia.subida_por], "Tu evidencia fue objetada",
                    aviso + " La administración revisará el caso.", evidencia.coordinacion)
    return evidencia


def _decidir(evidencia, admin, nuevo, nota):
    filas = Evidencia.objects.filter(pk=evidencia.pk, estado=E.PENDIENTE).update(
        estado=nuevo, decidida_por=admin, decidida_en=timezone.now(), nota_decision=nota[:300])
    if filas != 1:
        raise ErrorCoordinacion("Esta evidencia ya fue decidida.")
    evidencia.refresh_from_db()


def aprobar(evidencia, admin, nota=""):
    if not evidencia.lista_para_decidir:
        raise ErrorCoordinacion("Aún corre el plazo de objeción: espera a que termine o a que la otra parte confirme.")
    c = evidencia.coordinacion
    with transaction.atomic():
        _decidir(evidencia, admin, E.APROBADA, nota)
        _mover_coordinacion(c, [C.REVISION], C.CERRADA, cerrada=timezone.now(), finalizada_por=admin)
        _mover_publicacion(c.publicacion, [P.EN_REVISION], P.ENTREGADO_VERIFICADO, admin,
                           "Entrega verificada con evidencia")
        _avisar([c.dueno, c.hallador], "Entrega verificada",
                f"La administración verificó la entrega de «{c.publicacion.titulo}». El caso quedó cerrado."
                + (f" Nota: {nota}" if nota else ""), c)
    return evidencia


def rechazar(evidencia, admin, nota=""):
    c = evidencia.coordinacion
    with transaction.atomic():
        _decidir(evidencia, admin, E.RECHAZADA, nota)
        if evidencia.estado_previo == C.VENCIDA:
            _mover_coordinacion(c, [C.REVISION], C.VENCIDA)
        else:
            _mover_coordinacion(c, [C.REVISION], C.CANCELADA, cerrada=timezone.now(), finalizada_por=admin,
                                motivo="Evidencia rechazada por la administración")
        _mover_publicacion(c.publicacion, [P.EN_REVISION], P.PUBLICADO, admin,
                           "Evidencia rechazada: la publicación vuelve al tablero")
        _avisar([c.dueno, c.hallador], "Evidencia rechazada",
                f"La administración rechazó la evidencia de entrega de «{c.publicacion.titulo}». "
                "La publicación vuelve al tablero." + (f" Nota: {nota}" if nota else ""), c)
    return evidencia


def desbloquear_usuario(usuario, admin):
    """Levanta el bloqueo por intentos de PIN; los fallos anteriores dejan de contar."""
    Usuario.objects.filter(pk=usuario.pk).update(bloqueado_hasta=timezone.now())


def limpiar_evidencias(ahora=None):
    """Borra los archivos de evidencias decididas hace más de N días (retención de datos)."""
    ahora = ahora or timezone.now()
    limite = ahora - timedelta(days=_param("DIAS_RETENCION_EVIDENCIA"))
    total = 0
    for evidencia in Evidencia.objects.exclude(estado=E.PENDIENTE).filter(decidida_en__lte=limite).exclude(archivo=""):
        evidencia.archivo.delete(save=False)
        Evidencia.objects.filter(pk=evidencia.pk).update(archivo="")
        total += 1
    return total
