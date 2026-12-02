"""Interruptor de datos de prueba, solo para desarrollo (DEBUG con SQLite).

Cambia la base de datos de cada petición entre los datos de demostración y conjuntos
pensados para romper la interfaz: el peor caso realista, la lista vacía y un solo elemento.
Se elige con ?datos=peor|vacio|uno (queda en una cookie) y se vuelve con ?datos=demo.
Las bases se llenan con `python manage.py cargar_datos_prueba`.

Las sesiones siempre quedan en la base normal, para no perder el inicio de sesión;
los usuarios se copian con el mismo id en cada base de prueba.
"""
from contextvars import ContextVar

from django.conf import settings

CONJUNTOS = {
    "demo": "Demo",
    "peor": "Peor caso",
    "vacio": "Vacío",
    "uno": "Uno",
}
COOKIE = "datos_prueba"
_alias = ContextVar("datos_prueba", default="default")


def activo():
    return getattr(settings, "DATOS_PRUEBA", False) and settings.DEBUG


class Router:
    """Envía las consultas a la base del conjunto elegido (las sesiones, siempre a la normal)."""

    def db_for_read(self, model, **hints):
        return "default" if model._meta.app_label == "sessions" else _alias.get()

    db_for_write = db_for_read

    def allow_relation(self, obj1, obj2, **hints):
        return True


class Middleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not activo():
            return self.get_response(request)
        pedido = request.GET.get("datos")
        conjunto = pedido if pedido in CONJUNTOS else request.COOKIES.get(COOKIE, "demo")
        if conjunto not in CONJUNTOS:
            conjunto = "demo"
        request.datos_prueba = conjunto
        token = _alias.set("default" if conjunto == "demo" else conjunto)
        try:
            respuesta = self.get_response(request)
        finally:
            _alias.reset(token)
        if pedido in CONJUNTOS:
            respuesta.set_cookie(COOKIE, pedido, samesite="Lax")
        return respuesta


def contexto(request):
    if not activo() or not hasattr(request, "datos_prueba"):
        return {}
    return {"datos_prueba": {"actual": request.datos_prueba, "opciones": CONJUNTOS}}
