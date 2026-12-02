from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from coordinaciones.models import Coordinacion
from portal.modulos import GESTION_OBJETOS, armar

from .coincidencias import posibles_coincidencias
from .forms import FiltroForm, PublicacionForm
from .models import Publicacion, PuntoCustodia, RegistroEstado


@login_required
def modulo(request):
    """Entrada del módulo: lo que requiere atención, tus publicaciones y las dos acciones principales.

    Las opciones del módulo ya están en las pestañas; aquí no se repiten.
    """
    usuario = request.user
    visibles = Publicacion.objects.filter(estado__in=Publicacion.ESTADOS_VISIBLES)
    activas = (usuario.publicaciones.exclude(estado__in=Publicacion.ESTADOS_FINALES)
               .select_related("categoria").order_by("-creado"))
    gestion = armar(GESTION_OBJETOS, usuario) if usuario.es_admin else []
    return render(request, "publicaciones/modulo.html", {
        "por_atender": (Coordinacion.objects.por_atender(usuario)
                        .select_related("publicacion", "solicitante").order_by("-solicitada")[:6]),
        "activas": activas[:5],
        "total_activas": activas.count(),
        "total_perdidos": visibles.filter(tipo=Publicacion.Tipo.PERDIDO).count(),
        "total_encontrados": visibles.filter(tipo=Publicacion.Tipo.ENCONTRADO).count(),
        # Gestión: las secciones propias primero; los catálogos abren el admin de Django.
        "gestion_propia": [g for g in gestion if g["url"].startswith("auditoria:")],
        "gestion_catalogos": [g for g in gestion if g["url"].startswith("admin:")],
    })


@login_required
def custodia(request):
    puntos = (PuntoCustodia.objects.filter(activo=True)
              .annotate(en_custodia=Count("publicacion", filter=Q(
                  publicacion__estado__in=Publicacion.ESTADOS_VISIBLES,
                  publicacion__tipo=Publicacion.Tipo.ENCONTRADO))))
    return render(request, "publicaciones/custodia.html", {"puntos": puntos})


@login_required
def tablero(request):
    filtro = FiltroForm(request.GET or None)
    qs = (Publicacion.objects.filter(estado__in=Publicacion.ESTADOS_VISIBLES)
          .select_related("categoria", "facultad", "punto_custodia"))
    qs = filtro.filtrar(qs)
    pagina = Paginator(qs, 12).get_page(request.GET.get("pagina"))
    parametros = request.GET.copy()
    parametros.pop("pagina", None)
    return render(request, "publicaciones/tablero.html", {
        "filtro": filtro, "pagina": pagina, "parametros": parametros.urlencode(),
    })


@login_required
def detalle(request, pk):
    publicacion = get_object_or_404(
        Publicacion.objects.select_related("categoria", "facultad", "punto_custodia", "autor"), pk=pk
    )
    if not publicacion.puede_ver(request.user):
        raise Http404
    es_autor = publicacion.es_autor(request.user)
    en_curso = publicacion.coordinacion_en_curso()
    return render(request, "publicaciones/detalle.html", {
        "p": publicacion,
        "es_autor": es_autor,
        "historial": publicacion.historial.select_related("actor")[:10] if es_autor else None,
        # Solo quien participa ve el enlace a la coordinación en curso.
        "coordinacion": en_curso if en_curso and en_curso.participa(request.user) else None,
        # Al autor se le sugieren avisos del tipo opuesto que podrían ser el mismo objeto.
        "coincidencias": posibles_coincidencias(publicacion)
        if es_autor and publicacion.estado == Publicacion.Estado.PUBLICADO else None,
    })


@login_required
@require_http_methods(["GET", "POST"])
def crear(request, tipo):
    tipo = tipo.upper()
    if tipo not in Publicacion.Tipo.values:
        raise Http404
    form = PublicacionForm(request.POST or None, request.FILES or None, tipo=tipo,
                           initial={"facultad": request.user.facultad})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            publicacion = form.save(commit=False)
            publicacion.autor = request.user
            publicacion.save()
            RegistroEstado.objects.create(publicacion=publicacion, nuevo=publicacion.estado,
                                          actor=request.user, nota="Publicación creada")
        sugeridas = len(posibles_coincidencias(publicacion))
        mensaje = "¡Publicado! Ya aparece en el tablero."
        if sugeridas == 1:
            mensaje += " Encontramos 1 posible coincidencia: revísala abajo."
        elif sugeridas:
            mensaje += f" Encontramos {sugeridas} posibles coincidencias: revísalas abajo."
        messages.success(request, mensaje)
        return redirect(publicacion)
    return render(request, "publicaciones/form.html", {"form": form, "tipo": tipo, "editando": False})


@login_required
@require_http_methods(["GET", "POST"])
def editar(request, pk):
    publicacion = get_object_or_404(Publicacion, pk=pk)
    if not publicacion.puede_editar(request.user):
        messages.error(request, "Solo puedes editar tus publicaciones mientras estén publicadas.")
        return redirect(publicacion) if publicacion.puede_ver(request.user) else redirect("publicaciones:mias")

    imagen_anterior = publicacion.imagen.name if publicacion.imagen else None
    form = PublicacionForm(request.POST or None, request.FILES or None, instance=publicacion, tipo=publicacion.tipo)
    if request.method == "POST" and form.is_valid():
        publicacion = form.save()
        if imagen_anterior and publicacion.imagen.name != imagen_anterior:
            publicacion.imagen.storage.delete(imagen_anterior)
        messages.success(request, "Cambios guardados.")
        return redirect(publicacion)
    return render(request, "publicaciones/form.html",
                  {"form": form, "tipo": publicacion.tipo, "editando": True, "p": publicacion})


def _responder_transicion(request, publicacion, ok, mensaje_ok, mensaje_error):
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"ok": ok, "mensaje": mensaje_ok if ok else mensaje_error,
                             "estado": publicacion.estado}, status=200 if ok else 409)
    (messages.success if ok else messages.error)(request, mensaje_ok if ok else mensaje_error)
    return redirect("publicaciones:mias")


@login_required
@require_POST
def cerrar(request, pk):
    publicacion = get_object_or_404(Publicacion, pk=pk, autor=request.user)
    ok = publicacion.cerrar_por_autor(request.user)
    return _responder_transicion(
        request, publicacion, ok, "Publicación cerrada.",
        "No se puede cerrar: la publicación tiene una coordinación en curso o ya está cerrada.",
    )


@login_required
@require_POST
def republicar(request, pk):
    publicacion = get_object_or_404(Publicacion, pk=pk, autor=request.user)
    ok = publicacion.republicar(request.user)
    return _responder_transicion(
        request, publicacion, ok, "Publicación activa nuevamente.",
        "Solo se pueden republicar publicaciones sin reclamar.",
    )


@login_required
def mis_publicaciones(request):
    propias = request.user.publicaciones.select_related("categoria")
    activas = [p for p in propias if p.estado not in Publicacion.ESTADOS_FINALES]
    cerradas = [p for p in propias if p.estado in Publicacion.ESTADOS_FINALES]
    return render(request, "publicaciones/mias.html", {"activas": activas, "cerradas": cerradas})
