from django.conf import settings

from .modulos import OPCIONES_OBJETOS, armar, opcion_activa


def portal(request):
    datos = {
        "sistema_nombre": settings.OBJPER["NOMBRE_SISTEMA"],
        "institucion": settings.OBJPER["NOMBRE_INSTITUCION"],
    }
    usuario = getattr(request, "user", None)
    match = getattr(request, "resolver_match", None)
    if usuario and usuario.is_authenticated and match and match.app_name in ("publicaciones", "coordinaciones", "auditoria"):
        # Barra del módulo: migas de pan y pestañas con sus opciones.
        datos["modulo_actual"] = {"titulo": "Objetos perdidos", "icono": "bi-search-heart"}
        datos["modulo_opciones"] = armar(OPCIONES_OBJETOS, usuario)
        datos["modulo_activa"] = opcion_activa(match)
    return datos
