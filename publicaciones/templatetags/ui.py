from django import forms, template
from django.urls import reverse
from django.utils.html import format_html
from django.utils.timesince import timesince

from publicaciones.models import Publicacion

register = template.Library()


@register.filter
def bs(campo):
    """Renderiza el widget de un campo con las clases de Bootstrap 5."""
    widget = campo.field.widget
    if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
        clase = "form-check-input"
    elif isinstance(widget, forms.Select):
        clase = "form-select"
    else:
        clase = "form-control"
    if campo.errors:
        clase += " is-invalid"
    attrs = {"class": f"{widget.attrs.get('class', '')} {clase}".strip()}
    if campo.errors:
        attrs["aria-invalid"] = "true"
    return campo.as_widget(attrs=attrs)


@register.filter
def es_checkbox(campo):
    return isinstance(campo.field.widget, forms.CheckboxInput)


# Cada estado se muestra como un chip con tono e ícono; el texto siempre acompaña al color.
# Tonos: abierto, espera, revision, alerta, logrado, inactivo (ver static/css/app.css).
CHIPS_PUBLICACION = {
    Publicacion.Estado.PUBLICADO: ("abierto", "bi-broadcast"),
    Publicacion.Estado.EN_COORDINACION: ("espera", "bi-people"),
    Publicacion.Estado.BLOQUEADO: ("alerta", "bi-lock"),
    Publicacion.Estado.EN_REVISION: ("revision", "bi-hourglass-split"),
    Publicacion.Estado.ENTREGADO: ("logrado", "bi-patch-check"),
    Publicacion.Estado.ENTREGADO_VERIFICADO: ("logrado", "bi-patch-check-fill"),
    Publicacion.Estado.SIN_RECLAMAR: ("inactivo", "bi-clock"),
    Publicacion.Estado.CERRADO_POR_AUTOR: ("inactivo", "bi-archive"),
}

CHIPS_COORDINACION = {
    "SOLICITADA": ("espera", "bi-envelope"),
    "ACTIVA": ("abierto", "bi-arrow-left-right"),
    "CERRADA": ("logrado", "bi-patch-check-fill"),
    "RECHAZADA": ("inactivo", "bi-x-circle"),
    "CANCELADA": ("inactivo", "bi-dash-circle"),
    "VENCIDA": ("inactivo", "bi-clock"),
    "BLOQUEADA": ("alerta", "bi-lock"),
    "REVISION": ("revision", "bi-hourglass-split"),
}

CHIPS_EVIDENCIA = {
    "PENDIENTE": ("revision", "bi-hourglass-split"),
    "APROBADA": ("logrado", "bi-check-circle"),
    "RECHAZADA": ("inactivo", "bi-x-circle"),
}

ICONOS_TIPO = {Publicacion.Tipo.PERDIDO: "bi-search", Publicacion.Tipo.ENCONTRADO: "bi-hand-index-thumb"}


def _chip(tabla, estado, etiqueta):
    tono, icono = tabla.get(estado, ("inactivo", "bi-circle"))
    return format_html('<span class="chip chip-{}"><i class="bi {}" aria-hidden="true"></i>{}</span>',
                       tono, icono, etiqueta)


@register.filter
def chip_estado(publicacion):
    """Chip del estado de una publicación."""
    return _chip(CHIPS_PUBLICACION, publicacion.estado, publicacion.get_estado_display())


@register.filter
def chip_estado_texto(estado):
    """Chip de un estado de publicación guardado como texto (bitácora)."""
    return _chip(CHIPS_PUBLICACION, estado, etiqueta_estado(estado))


@register.filter
def chip_coordinacion(coordinacion):
    return _chip(CHIPS_COORDINACION, coordinacion.estado, coordinacion.get_estado_display())


@register.filter
def chip_evidencia(evidencia):
    return _chip(CHIPS_EVIDENCIA, evidencia.estado, evidencia.get_estado_display())


@register.filter
def tipo(publicacion):
    """Etiqueta sólida del tipo de aviso: coral = perdido, verde azulado = encontrado."""
    return format_html('<span class="tipo tipo-{}"><i class="bi {}" aria-hidden="true"></i>{}</span>',
                       publicacion.tipo.lower(), ICONOS_TIPO.get(publicacion.tipo, "bi-tag"),
                       publicacion.get_tipo_display())


@register.filter
def solo_digitos(telefono):
    """Número para enlaces tel: y wa.me (sin espacios ni signos)."""
    return "".join(ch for ch in telefono or "" if ch.isdigit())


@register.filter
def whatsapp(telefono):
    """Número internacional para wa.me: agrega el código de país si el usuario no lo escribió."""
    from django.conf import settings

    digitos = solo_digitos(telefono)
    if (telefono or "").strip().startswith("+") or len(digitos) > 9:
        return digitos
    return settings.OBJPER["PREFIJO_TELEFONO"] + digitos


@register.simple_tag(takes_context=True)
def insignia(context, clave):
    """Contador de pendientes de una opción del módulo (p. ej. «coordinaciones» → coordinaciones_pendientes)."""
    return context.get(f"{clave}_pendientes", 0) if clave else 0


@register.filter
def etiqueta_estado(estado):
    """Nombre legible de un estado de publicación guardado como texto (bitácora)."""
    return dict(Publicacion.Estado.choices).get(estado, estado)


@register.simple_tag
def accion(clave):
    """Nombre, ícono y enlace de una opción del módulo, para usar el mismo en toda la interfaz."""
    from portal.modulos import OPCIONES_OBJETOS

    opcion = next(o for o in OPCIONES_OBJETOS if o["clave"] == clave)
    return dict(opcion, href=reverse(opcion["url"], args=opcion.get("args", [])))


@register.filter
def hace(fecha):
    """«hace 3 días»: solo la unidad mayor, como se dice en español."""
    texto = timesince(fecha, depth=1)
    return "hace un momento" if texto.startswith("0 ") or texto.startswith("0 ") else f"hace {texto}"
