from django.shortcuts import render

from publicaciones.models import Publicacion

from .modulos import MODULOS, armar


def inicio(request):
    if request.user.is_authenticated:
        return render(request, "portal/inicio.html", {"modulos": armar(MODULOS, request.user)})
    # Sin sesión solo se muestran totales: las publicaciones son visibles para la comunidad registrada.
    activas = Publicacion.objects.filter(estado__in=Publicacion.ESTADOS_VISIBLES)
    return render(request, "inicio.html", {
        "total_perdidos": activas.filter(tipo=Publicacion.Tipo.PERDIDO).count(),
        "total_encontrados": activas.filter(tipo=Publicacion.Tipo.ENCONTRADO).count(),
        "total_entregados": Publicacion.objects.filter(
            estado__in=[Publicacion.Estado.ENTREGADO, Publicacion.Estado.ENTREGADO_VERIFICADO]).count(),
    })
