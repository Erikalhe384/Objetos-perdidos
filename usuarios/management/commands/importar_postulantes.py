from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from usuarios.servicios import importar_postulantes


class Command(BaseCommand):
    help = "Importa la lista de preuniversitarios habilitados desde un CSV (codigo, nombres, ciclo)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", type=Path)
        parser.add_argument("--desactivar-ausentes", action="store_true",
                            help="Desactiva los códigos que no estén en el archivo.")

    def handle(self, archivo, desactivar_ausentes, **opciones):
        if not archivo.exists():
            raise CommandError(f"No existe el archivo {archivo}")
        try:
            r = importar_postulantes(archivo.read_bytes(), desactivar_ausentes)
        except ValueError as error:
            raise CommandError(str(error))
        self.stdout.write(self.style.SUCCESS(
            f"{r['creados']} nuevos, {r['actualizados']} actualizados, "
            f"{r['desactivados']} desactivados, {r['omitidos']} filas vacías."
        ))
