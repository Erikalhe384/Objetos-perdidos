"""Catálogo de módulos del portal (estilo SGA).

Para agregar un módulo nuevo basta con sumar una entrada a MODULOS; las opciones
internas de un módulo se listan en su propio catálogo (p. ej. OPCIONES_OBJETOS).
"""
from django.urls import reverse

MODULOS = [
    {
        "clave": "objetos",
        "titulo": "Objetos perdidos",
        "descripcion": "Reportar, buscar y coordinar la devolución de objetos.",
        "icono": "bi-search-heart",
        "url": "publicaciones:modulo",
    },
    {
        "clave": "perfil",
        "titulo": "Mi perfil",
        "descripcion": "Datos personales y de contacto.",
        "icono": "bi-person-vcard",
        "url": "usuarios:perfil",
    },
    {
        "clave": "admin",
        "titulo": "Administración",
        "descripcion": "Usuarios, catálogos y configuración del sistema.",
        "icono": "bi-gear",
        "url": "admin:index",
        "staff": True,
    },
]

OPCIONES_OBJETOS = [
    {"clave": "tablero", "titulo": "Tablero de objetos", "corto": "Tablero",
     "descripcion": "Buscar objetos perdidos y encontrados en el campus.",
     "icono": "bi-grid-3x3-gap", "url": "publicaciones:tablero"},
    {"clave": "perdido", "titulo": "Reportar pérdida", "corto": "Perdí algo",
     "descripcion": "Publicar un objeto que perdiste.",
     "icono": "bi-question-diamond", "url": "publicaciones:crear", "args": ["perdido"]},
    {"clave": "encontrado", "titulo": "Reportar hallazgo", "corto": "Encontré algo",
     "descripcion": "Publicar un objeto que encontraste.",
     "icono": "bi-box-seam", "url": "publicaciones:crear", "args": ["encontrado"]},
    {"clave": "mias", "titulo": "Mis publicaciones", "corto": "Mis publicaciones",
     "descripcion": "Seguimiento, edición y cierre de tus avisos.",
     "icono": "bi-card-checklist", "url": "publicaciones:mias"},
    {"clave": "coordinaciones", "titulo": "Coordinaciones de entrega", "corto": "Coordinaciones",
     "descripcion": "Solicitudes, contactos y PIN de entrega.",
     "icono": "bi-people", "url": "coordinaciones:lista", "insignia": True},
    {"clave": "custodia", "titulo": "Puntos de custodia", "corto": "Puntos de custodia",
     "descripcion": "Dónde dejar y recoger objetos encontrados.",
     "icono": "bi-shield-check", "url": "publicaciones:custodia"},
]

GESTION_OBJETOS = [
    {"titulo": "Gestión de publicaciones", "descripcion": "Revisar, ocultar o corregir avisos.",
     "icono": "bi-journal-text", "url": "admin:publicaciones_publicacion_changelist"},
    {"titulo": "Gestión de coordinaciones", "descripcion": "Reactivar bloqueos o anular acuerdos.",
     "icono": "bi-shield-lock", "url": "admin:coordinaciones_coordinacion_changelist"},
    {"titulo": "Puntos y custodios", "descripcion": "Puntos de custodia y personal asignado.",
     "icono": "bi-building", "url": "admin:publicaciones_puntocustodia_changelist"},
    {"titulo": "Categorías", "descripcion": "Catálogo de tipos de objeto.",
     "icono": "bi-tags", "url": "admin:publicaciones_categoria_changelist"},
]


def armar(lista, usuario):
    """Resuelve las URL y quita lo que el usuario no puede ver."""
    return [dict(m, href=reverse(m["url"], args=m.get("args", [])))
            for m in lista if not m.get("staff") or usuario.is_staff]


def opcion_activa(match):
    """Qué opción del módulo Objetos perdidos corresponde a la vista actual."""
    if match is None:
        return None
    if match.app_name == "coordinaciones":
        return "coordinaciones"
    if match.app_name != "publicaciones":
        return None
    nombre = match.url_name
    if nombre == "crear":
        return match.kwargs.get("tipo", "").lower()
    if nombre in ("tablero", "detalle"):
        return "tablero"
    if nombre in ("mias", "editar"):
        return "mias"
    if nombre == "custodia":
        return "custodia"
    return None
