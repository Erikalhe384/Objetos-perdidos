from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from coordinaciones import servicios as coord
from coordinaciones.models import Coordinacion, IntentoPin
from publicaciones.models import Publicacion, RegistroEstado
from usuarios.models import Usuario

from . import estadisticas, servicios
from .forms import EvidenciaForm, FiltroBitacoraForm
from .models import Evidencia, PeriodoAcademico


def solo_admin(vista):
    @login_required
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not request.user.es_admin:
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return envoltura


def _responder(request, ok, mensaje, destino):
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"ok": ok, "mensaje": mensaje}, status=200 if ok else 409)
    (messages.success if ok else messages.error)(request, mensaje)
    return redirect(destino)


# --- Partes de la entrega -----------------------------------------------------------

@login_required
@require_POST
def subir(request, pk):
    coordinacion = get_object_or_404(Coordinacion.objects.select_related("publicacion"), pk=pk)
    if not coordinacion.participa(request.user):
        raise Http404
    form = EvidenciaForm(request.POST, request.FILES)
    if not form.is_valid():
        errores = " ".join(e for lista in form.errors.values() for e in lista)
        messages.error(request, errores or "Revisa los datos de la evidencia.")
        return redirect(coordinacion)
    try:
        servicios.subir(coordinacion, request.user, form.cleaned_data["archivo"], form.cleaned_data["comentario"])
    except coord.ErrorCoordinacion as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Evidencia enviada. La otra parte puede confirmarla u objetarla y luego decidirá la administración.")
    return redirect(coordinacion)


@login_required
@require_POST
def responder(request, pk):
    evidencia = get_object_or_404(Evidencia.objects.select_related("coordinacion__publicacion"), pk=pk)
    coordinacion = evidencia.coordinacion
    if not coordinacion.participa(request.user):
        raise Http404
    confirma = request.POST.get("respuesta") == "confirmar"
    try:
        servicios.responder(evidencia, request.user, confirma, request.POST.get("motivo", ""))
    except coord.ErrorCoordinacion as error:
        return _responder(request, False, str(error), coordinacion)
    return _responder(request, True, "Gracias: confirmaste la entrega." if confirma
                      else "Tu objeción quedó registrada; la administración revisará el caso.", coordinacion)


@login_required
def archivo(request, pk):
    """Sirve la imagen de la evidencia solo a las partes y a la administración."""
    evidencia = get_object_or_404(Evidencia.objects.select_related("coordinacion__publicacion"), pk=pk)
    if not (evidencia.coordinacion.participa(request.user) or request.user.es_admin) or not evidencia.archivo:
        raise Http404
    respuesta = FileResponse(evidencia.archivo.open("rb"), content_type="image/webp")
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


# --- Administración: evidencias ------------------------------------------------------

@solo_admin
def evidencias(request):
    base = Evidencia.objects.select_related("coordinacion__publicacion", "subida_por")
    return render(request, "auditoria/evidencias.html", {
        "pendientes": base.filter(estado=Evidencia.Estado.PENDIENTE).order_by("plazo_objecion"),
        "decididas": base.exclude(estado=Evidencia.Estado.PENDIENTE).order_by("-decidida_en")[:20],
        "seccion": "evidencias",
    })


@solo_admin
def evidencia(request, pk):
    e = get_object_or_404(
        Evidencia.objects.select_related("coordinacion__publicacion__categoria", "coordinacion__dueno",
                                         "coordinacion__hallador", "subida_por", "respondida_por", "decidida_por"),
        pk=pk)
    return render(request, "auditoria/evidencia.html", {
        "e": e, "c": e.coordinacion, "p": e.coordinacion.publicacion,
        "historial": e.coordinacion.publicacion.historial.select_related("actor")[:15],
        "seccion": "evidencias",
    })


def _decision(funcion, mensaje_ok):
    @solo_admin
    @require_POST
    def vista(request, pk):
        e = get_object_or_404(Evidencia.objects.select_related("coordinacion__publicacion"), pk=pk)
        try:
            funcion(e, request.user, request.POST.get("motivo", "").strip())
        except coord.ErrorCoordinacion as error:
            return _responder(request, False, str(error), "auditoria:evidencias")
        return _responder(request, True, mensaje_ok, "auditoria:evidencias")
    return vista


aprobar = _decision(servicios.aprobar, "Evidencia aprobada: la entrega quedó verificada.")
rechazar = _decision(servicios.rechazar, "Evidencia rechazada: la publicación vuelve al tablero.")


# --- Administración: desbloqueos ------------------------------------------------------

@solo_admin
def desbloqueos(request):
    ahora = timezone.now()
    usuarios = list(Usuario.objects.filter(bloqueado_hasta__gt=ahora).order_by("bloqueado_hasta"))
    for u in usuarios:
        u.fallidos = IntentoPin.objects.filter(usuario=u, correcto=False,
                                               fecha__gte=ahora - timedelta(hours=24)).count()
    return render(request, "auditoria/desbloqueos.html", {
        "coordinaciones": (Coordinacion.objects.filter(estado=Coordinacion.Estado.BLOQUEADA,
                                                       publicacion__estado=Publicacion.Estado.BLOQUEADO)
                           .select_related("publicacion", "dueno", "hallador")
                           .prefetch_related("intentos__usuario")),
        "usuarios": usuarios,
        "seccion": "desbloqueos",
    })


def _accion_bloqueo(funcion, mensaje_ok):
    @solo_admin
    @require_POST
    def vista(request, pk):
        c = get_object_or_404(Coordinacion.objects.select_related("publicacion"), pk=pk)
        try:
            funcion(c, request.user)
        except coord.ErrorCoordinacion as error:
            return _responder(request, False, str(error), "auditoria:desbloqueos")
        return _responder(request, True, mensaje_ok, "auditoria:desbloqueos")
    return vista


reactivar = _accion_bloqueo(coord.reactivar, "Coordinación reactivada: el dueño recibió un PIN nuevo.")
anular = _accion_bloqueo(coord.anular, "Coordinación anulada: la publicación volvió al tablero.")


@solo_admin
@require_POST
def desbloquear_usuario(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    servicios.desbloquear_usuario(usuario, request.user)
    return _responder(request, True, f"{usuario.get_full_name() or usuario.email} ya puede volver a usar el PIN.",
                      "auditoria:desbloqueos")


# --- Administración: bitácora y estadísticas ------------------------------------------

@solo_admin
def bitacora(request):
    filtro = FiltroBitacoraForm(request.GET or None)
    qs = RegistroEstado.objects.select_related("publicacion", "actor")
    if filtro.is_valid():
        d = filtro.cleaned_data
        if d["q"]:
            condicion = Q(publicacion__titulo__icontains=d["q"]) | Q(nota__icontains=d["q"])
            if d["q"].lstrip("#").isdigit():
                condicion |= Q(publicacion_id=int(d["q"].lstrip("#")))
            qs = qs.filter(condicion)
        if d["estado"]:
            qs = qs.filter(nuevo=d["estado"])
        if d["desde"]:
            qs = qs.filter(fecha__date__gte=d["desde"])
        if d["hasta"]:
            qs = qs.filter(fecha__date__lte=d["hasta"])
    parametros = request.GET.copy()
    parametros.pop("pagina", None)
    return render(request, "auditoria/bitacora.html", {
        "filtro": filtro, "pagina": Paginator(qs, 30).get_page(request.GET.get("pagina")),
        "parametros": parametros.urlencode(),
        "seccion": "bitacora",
    })


@solo_admin
def panel(request):
    periodos = PeriodoAcademico.objects.all()
    periodo = periodos.filter(pk=request.GET.get("periodo")).first() if request.GET.get("periodo", "").isdigit() else None
    datos = estadisticas.calcular(periodo)
    serie, facultades, categorias = datos["serie"], datos["facultades"], datos["categorias"]
    return render(request, "auditoria/estadisticas.html", {
        "periodos": periodos, "periodo": periodo, "datos": datos,
        "tabla_tiempo": list(zip(serie["etiquetas"], serie["perdidos"], serie["encontrados"])),
        # Altura según el número de barras, para que no queden comprimidas ni infladas.
        "alto_facultades": max(160, 44 * len(facultades) + 60),
        "alto_categorias": max(160, 44 * len(categorias) + 60),
        "grafico": {
            "tiempo": serie,
            "facultad": {"etiquetas": [f["etiqueta"] for f in facultades], "nombres": [f["nombre"] for f in facultades],
                         "perdidos": [f["perdidos"] for f in facultades],
                         "encontrados": [f["encontrados"] for f in facultades]},
            "categoria": {"etiquetas": [c["etiqueta"] for c in categorias], "total": [c["total"] for c in categorias],
                          "devueltos": [c["devueltos"] for c in categorias], "tasas": [c["tasa"] for c in categorias]},
        },
        "seccion": "estadisticas",
    })
