import csv
import io

from django.db import transaction

from .models import Postulante


def _decodificar(contenido: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el archivo: guárdalo como CSV UTF-8.")


@transaction.atomic
def importar_postulantes(contenido: bytes, desactivar_ausentes: bool = False) -> dict:
    """Crea o actualiza postulantes desde un CSV (codigo, nombres, ciclo)."""
    texto = _decodificar(contenido)
    try:
        dialecto = csv.Sniffer().sniff(texto[:2048], delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    filas = list(csv.reader(io.StringIO(texto), dialecto))

    if filas and filas[0] and filas[0][0].strip().lower() in ("codigo", "código", "code"):
        filas = filas[1:]

    creados = actualizados = omitidos = 0
    vistos = set()
    for fila in filas:
        if not fila or not fila[0].strip():
            omitidos += 1
            continue
        codigo = fila[0].strip().upper()[:30]
        nombres = fila[1].strip()[:200] if len(fila) > 1 else ""
        ciclo = fila[2].strip()[:40] if len(fila) > 2 else ""
        vistos.add(codigo)
        _, creado = Postulante.objects.update_or_create(
            codigo=codigo, defaults={"nombres": nombres, "ciclo": ciclo, "activo": True}
        )
        if creado:
            creados += 1
        else:
            actualizados += 1

    desactivados = 0
    if desactivar_ausentes:
        desactivados = Postulante.objects.filter(activo=True).exclude(codigo__in=vistos).update(activo=False)

    return {"creados": creados, "actualizados": actualizados,
            "omitidos": omitidos, "desactivados": desactivados}
