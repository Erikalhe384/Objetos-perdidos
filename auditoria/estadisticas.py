"""Métricas del panel administrativo: por facultad, categoría y periodo académico."""

from datetime import date, timedelta
from statistics import median

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth, TruncWeek
from django.utils import timezone

from coordinaciones.models import Coordinacion
from publicaciones.models import Publicacion

from .models import Evidencia

T = Publicacion.Tipo
DEVUELTOS = [Publicacion.Estado.ENTREGADO, Publicacion.Estado.ENTREGADO_VERIFICADO]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _rango(periodo):
    if periodo:
        return periodo.inicio, periodo.fin
    hoy = timezone.localdate()
    return hoy - timedelta(days=364), hoy


def _cubetas(inicio, fin, semanal):
    """Todas las semanas (lunes) o meses (día 1) del rango, para no saltar los vacíos."""
    actual = inicio - timedelta(days=inicio.weekday()) if semanal else inicio.replace(day=1)
    while actual <= fin:
        yield actual
        if semanal:
            actual += timedelta(days=7)
        else:
            actual = date(actual.year + actual.month // 12, actual.month % 12 + 1, 1)


def _etiqueta(dia, semanal):
    return f"{dia.day:02d} {MESES[dia.month - 1]}" if semanal else f"{MESES[dia.month - 1]} {dia.year % 100:02d}"


def calcular(periodo=None):
    inicio, fin = _rango(periodo)
    qs = Publicacion.objects.filter(creado__date__gte=inicio, creado__date__lte=fin)
    por_tipo = Q(tipo=T.PERDIDO), Q(tipo=T.ENCONTRADO)

    total = qs.count()
    devueltos = qs.filter(estado__in=DEVUELTOS).count()

    cerradas = (Coordinacion.objects.filter(estado=Coordinacion.Estado.CERRADA, publicacion__in=qs)
                .values_list("cerrada", "publicacion__creado"))
    dias = [(c - p).total_seconds() / 86400 for c, p in cerradas if c and p]

    facultades = (qs.values("facultad__sigla", "facultad__nombre")
                  .annotate(perdidos=Count("pk", filter=por_tipo[0]), encontrados=Count("pk", filter=por_tipo[1]),
                            total=Count("pk"))
                  .order_by("-total"))
    categorias = (qs.values("categoria__nombre")
                  .annotate(total=Count("pk"), devueltos=Count("pk", filter=Q(estado__in=DEVUELTOS)))
                  .order_by("-total"))

    semanal = (fin - inicio).days <= 200
    trunc = TruncWeek("creado") if semanal else TruncMonth("creado")
    conteos = {}
    for fila in (qs.annotate(cubeta=trunc).values("cubeta", "tipo").annotate(n=Count("pk"))):
        dia = timezone.localtime(fila["cubeta"]).date() if timezone.is_aware(fila["cubeta"]) else fila["cubeta"].date()
        conteos[(dia, fila["tipo"])] = fila["n"]
    cubetas = list(_cubetas(inicio, fin, semanal))

    return {
        "inicio": inicio, "fin": fin,
        "total": total,
        "perdidos": qs.filter(tipo=T.PERDIDO).count(),
        "encontrados": qs.filter(tipo=T.ENCONTRADO).count(),
        "devueltos": devueltos,
        "tasa": round(100 * devueltos / total) if total else None,
        "mediana_dias": round(median(dias), 1) if dias else None,
        "bloqueos": Coordinacion.objects.filter(estado=Coordinacion.Estado.BLOQUEADA, publicacion__in=qs).count(),
        "evidencias_pendientes": Evidencia.objects.filter(estado=Evidencia.Estado.PENDIENTE).count(),
        "facultades": [
            {"etiqueta": f["facultad__sigla"] or "Sin facultad", "nombre": f["facultad__nombre"] or "Sin facultad",
             "perdidos": f["perdidos"], "encontrados": f["encontrados"], "total": f["total"]}
            for f in facultades
        ],
        "categorias": [
            {"etiqueta": c["categoria__nombre"], "total": c["total"], "devueltos": c["devueltos"],
             "tasa": round(100 * c["devueltos"] / c["total"]) if c["total"] else 0}
            for c in categorias
        ],
        "serie": {
            "semanal": semanal,
            "etiquetas": [_etiqueta(d, semanal) for d in cubetas],
            "perdidos": [conteos.get((d, T.PERDIDO), 0) for d in cubetas],
            "encontrados": [conteos.get((d, T.ENCONTRADO), 0) for d in cubetas],
        },
    }
