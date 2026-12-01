from django.core.management.base import BaseCommand
from django.utils import timezone

from auditoria.servicios import limpiar_evidencias
from coordinaciones.servicios import procesar_vencimientos as vencer_coordinaciones
from publicaciones.models import Publicacion


class Command(BaseCommand):
    help = (
        "Tarea programada (cada 15 min): vence solicitudes (48 h) y coordinaciones (72 h), "
        "envía recordatorios (24 h), pasa a SIN_RECLAMAR las publicaciones vencidas y borra "
        "los archivos de evidencias decididas hace más de 180 días."
    )

    def handle(self, *args, **opciones):
        r = vencer_coordinaciones()
        self.stdout.write(
            f"{r['solicitudes_vencidas']} solicitudes y {r['coordinaciones_vencidas']} coordinaciones vencidas; "
            f"{r['recordatorios']} recordatorios enviados."
        )

        vencidas = Publicacion.objects.filter(
            estado=Publicacion.Estado.PUBLICADO, expira_en__lte=timezone.now()
        )
        total = 0
        for publicacion in vencidas.iterator():
            if publicacion.transicionar(
                Publicacion.Estado.SIN_RECLAMAR, desde=[Publicacion.Estado.PUBLICADO],
                nota="Venció el plazo de publicación",
            ):
                total += 1
        self.stdout.write(self.style.SUCCESS(f"{total} publicaciones pasaron a SIN_RECLAMAR."))
        borradas = limpiar_evidencias()
        self.stdout.write(f"{borradas} archivos de evidencia eliminados por retención.")
