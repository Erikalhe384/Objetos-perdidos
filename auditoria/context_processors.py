from coordinaciones.models import Coordinacion

from .models import Evidencia


def pendientes(request):
    """Contadores de lo que espera a la administración (insignias del módulo)."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated or not usuario.es_admin:
        return {}
    evidencias = Evidencia.objects.filter(estado=Evidencia.Estado.PENDIENTE).count()
    bloqueos = Coordinacion.objects.filter(estado=Coordinacion.Estado.BLOQUEADA,
                                           publicacion__estado="BLOQUEADO").count()
    return {"evidencias_pendientes": evidencias, "bloqueos_pendientes": bloqueos,
            "auditoria_pendientes": evidencias + bloqueos}
