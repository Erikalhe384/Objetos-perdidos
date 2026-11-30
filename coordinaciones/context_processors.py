from .models import Coordinacion


def pendientes(request):
    """Número de coordinaciones que esperan algo del usuario (insignia del menú)."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated:
        return {}
    return {"coordinaciones_pendientes": Coordinacion.objects.por_atender(usuario).count()}
