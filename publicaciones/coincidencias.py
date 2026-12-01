"""Posibles coincidencias: cruza perdidos con encontrados por categoría, fechas y lugar."""

import re
import unicodedata
from datetime import timedelta

from django.conf import settings

from .models import Publicacion

# Palabras demasiado comunes para indicar que dos avisos hablan del mismo objeto.
VACIAS = {"para", "como", "con", "del", "los", "las", "una", "uno", "que", "por", "este", "esta",
          "cerca", "color", "tiene", "perdi", "encontre", "encontrado", "encontrada", "perdido", "perdida"}


def _palabras(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return {p for p in re.findall(r"[a-z0-9]+", sin_tildes) if len(p) >= 4 and p not in VACIAS}


def posibles_coincidencias(publicacion, limite=6):
    """Publicaciones del tipo opuesto que podrían ser el mismo objeto, de la más a la menos probable."""
    margen = timedelta(days=settings.OBJPER["DIAS_COINCIDENCIA"])
    opuesto = Publicacion.Tipo.ENCONTRADO if publicacion.tipo == Publicacion.Tipo.PERDIDO else Publicacion.Tipo.PERDIDO
    candidatas = (Publicacion.objects
                  .filter(tipo=opuesto, categoria_id=publicacion.categoria_id,
                          estado__in=Publicacion.ESTADOS_VISIBLES,
                          fecha_suceso__gte=publicacion.fecha_suceso - margen,
                          fecha_suceso__lte=publicacion.fecha_suceso + margen)
                  .exclude(autor_id=publicacion.autor_id)
                  .select_related("categoria", "facultad", "punto_custodia")[:60])

    # Un objeto se encuentra después de perderse: se penaliza el orden inverso.
    perdido_antes = publicacion.tipo == Publicacion.Tipo.PERDIDO
    propias = _palabras(f"{publicacion.titulo} {publicacion.descripcion}")
    bloque = publicacion.bloque.strip().lower()
    resultado = []
    for c in candidatas:
        puntos, motivos = 0, ["misma categoría"]
        if bloque and c.bloque.strip().lower() == bloque:
            puntos += 3
            motivos.append(f"bloque {c.bloque}")
        if publicacion.facultad_id and c.facultad_id == publicacion.facultad_id:
            puntos += 2
            motivos.append("misma facultad")
        comunes = propias & _palabras(f"{c.titulo} {c.descripcion}")
        if comunes:
            puntos += min(len(comunes), 3)
            motivos.append("palabras en común: " + ", ".join(sorted(comunes)[:3]))
        distancia = (c.fecha_suceso - publicacion.fecha_suceso).days
        if not perdido_antes:
            distancia = -distancia
        if distancia < -1:
            puntos -= 2
        elif distancia <= 3:
            puntos += 1
            motivos.append("fechas cercanas")
        c.puntaje, c.motivos = puntos, motivos
        resultado.append(c)
    resultado.sort(key=lambda c: (-c.puntaje, abs((c.fecha_suceso - publicacion.fecha_suceso).days)))
    return resultado[:limite]
