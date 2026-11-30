from django.core.management.base import BaseCommand
from django.utils import timezone

from publicaciones.models import Publicacion


class Command(BaseCommand):
    help = (
        "Tarea programada (cada 15 min): pasa a SIN_RECLAMAR las publicaciones vencidas. "
        "En el Incremento 2 también vencerá solicitudes y coordinaciones."
    )

    def handle(self, *args, **opciones):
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
