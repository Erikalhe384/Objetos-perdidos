from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from auditoria import servicios as auditoria
from auditoria.forms import EvidenciaForm
from publicaciones.models import Publicacion

from . import servicios
from .forms import SolicitudForm
from .models import Coordinacion


def _quiere_json(request):
    return request.headers.get("Accept", "").startswith("application/json")


def _coordinacion_de(request, pk):
    coordinacion = get_object_or_404(
        Coordinacion.objects.select_related("publicacion__categoria", "publicacion__punto_custodia",
                                            "publicacion__autor", "dueno", "hallador", "solicitante"), pk=pk)
    if not (coordinacion.participa(request.user) or request.user.es_admin):
        raise Http404
    return coordinacion


def _responder(request, coordinacion, ok, mensaje, **extra):
    if _quiere_json(request):
        return JsonResponse({"ok": ok, "mensaje": mensaje, "estado": coordinacion.estado, **extra},
                            status=200 if ok else 409)
    (messages.success if ok else messages.error)(request, mensaje)
    return redirect(coordinacion)


@login_required
@require_http_methods(["GET", "POST"])
def solicitar(request, pk):
    publicacion = get_object_or_404(Publicacion.objects.select_related("categoria"), pk=pk)
    if not publicacion.puede_ver(request.user):
        raise Http404
    propia = publicacion.coordinaciones.filter(solicitante=request.user,
                                               estado__in=Coordinacion.ESTADOS_EN_CURSO).first()
    if propia:
        return redirect(propia)
    if publicacion.es_autor(request.user) or publicacion.estado != Publicacion.Estado.PUBLICADO:
        messages.info(request, "Esta publicación no acepta solicitudes en este momento.")
        return redirect(publicacion)

    form = SolicitudForm(request.POST or None, publicacion=publicacion)
    if request.method == "POST" and form.is_valid():
        try:
            coordinacion = servicios.solicitar(publicacion, request.user, form.cleaned_data["mensaje"])
        except servicios.ErrorCoordinacion as error:
            messages.error(request, str(error))
            return redirect(publicacion)
        messages.success(request, "Solicitud enviada. Te avisaremos por correo cuando responda.")
        return redirect(coordinacion)
    return render(request, "coordinaciones/solicitar.html", {
        "form": form, "p": publicacion, "accion": servicios.accion_solicitud(publicacion),
        "bloqueado": servicios.usuario_bloqueado(request.user),
    })


@login_required
def lista(request):
    propias = (Coordinacion.objects.de_usuario(request.user)
               .select_related("publicacion__categoria", "dueno", "hallador", "solicitante"))
    en_curso = [c for c in propias if c.en_curso]
    historial = [c for c in propias if not c.en_curso][:30]
    return render(request, "coordinaciones/lista.html", {"en_curso": en_curso, "historial": historial})


@login_required
def detalle(request, pk):
    c = _coordinacion_de(request, pk)
    usuario = request.user
    es_dueno = usuario.pk == c.dueno_id
    hallador = c.actua_como_hallador(usuario)
    activa = c.estado == Coordinacion.Estado.ACTIVA
    participa = c.participa(usuario)
    contexto = {
        "c": c, "p": c.publicacion,
        "es_dueno": es_dueno,
        "actua_hallador": hallador,
        "es_custodio": c.es_custodio(usuario) and usuario.pk != c.hallador_id,
        "puede_responder": c.estado == Coordinacion.Estado.SOLICITADA and c.puede_responder(usuario),
        "puede_cancelar": c.en_curso and participa,
        # Los contactos solo se revelan a las partes mientras la coordinación está activa.
        "contacto": (c.hallador if es_dueno else c.dueno) if activa and participa else None,
        "mostrar_pin": activa and es_dueno,
        "ingresar_pin": activa and hallador,
        "intentos_restantes": servicios._param("PIN_INTENTOS_POR_COORDINACION") - c.intentos_pin,
        "bloqueado": servicios.usuario_bloqueado(usuario),
        "rasgo": c.publicacion.rasgo_verificador if c.puede_responder(usuario) else "",
        "vence_en": c.vence_en(),
    }
    # Evidencia excepcional de entrega (cuando no se ingresó el PIN).
    evidencia = c.evidencias.select_related("subida_por", "respondida_por").first()
    contexto.update({
        "evidencia": evidencia,
        "puede_subir_evidencia": participa and auditoria.motivo_no_subir(c, usuario) is None,
        "form_evidencia": EvidenciaForm(),
        "responder_evidencia": bool(
            evidencia and evidencia.estado == evidencia.Estado.PENDIENTE and not evidencia.respuesta
            and not evidencia.plazo_vencido and auditoria.puede_responder(evidencia, usuario)),
    })
    return render(request, "coordinaciones/detalle.html", contexto)


def _accion(funcion, mensaje_ok, con_motivo=False):
    @login_required
    @require_POST
    def vista(request, pk):
        coordinacion = _coordinacion_de(request, pk)
        argumentos = {"motivo": request.POST.get("motivo", "").strip()} if con_motivo else {}
        try:
            funcion(coordinacion, request.user, **argumentos)
        except servicios.ErrorCoordinacion as error:
            return _responder(request, coordinacion, False, str(error))
        return _responder(request, coordinacion, True, mensaje_ok)

    return vista


aceptar = _accion(servicios.aceptar, "Solicitud aceptada. Ya pueden ver sus contactos.")
rechazar = _accion(servicios.rechazar, "Solicitud rechazada. La publicación vuelve al tablero.", con_motivo=True)
cancelar = _accion(servicios.cancelar, "Coordinación cancelada. La publicación vuelve al tablero.", con_motivo=True)


@login_required
@require_POST
def validar_pin(request, pk):
    coordinacion = _coordinacion_de(request, pk)
    try:
        correcto, restantes = servicios.validar_pin(coordinacion, request.user, request.POST.get("pin"))
    except servicios.ErrorCoordinacion as error:
        return _responder(request, coordinacion, False, str(error))
    if correcto:
        return _responder(request, coordinacion, True, "¡PIN correcto! La entrega quedó registrada.")
    if restantes:
        mensaje = f"PIN incorrecto. Te queda{'n' if restantes > 1 else ''} {restantes} intento{'s' if restantes > 1 else ''}."
    else:
        mensaje = "PIN incorrecto. Se agotaron los intentos: la publicación quedó bloqueada y la revisará la administración."
    return _responder(request, coordinacion, False, mensaje, restantes=restantes)
