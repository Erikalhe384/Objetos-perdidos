from django import forms, template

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


COLORES_ESTADO = {
    Publicacion.Estado.PUBLICADO: "success",
    Publicacion.Estado.EN_COORDINACION: "warning",
    Publicacion.Estado.BLOQUEADO: "danger",
    Publicacion.Estado.EN_REVISION: "info",
    Publicacion.Estado.ENTREGADO: "primary",
    Publicacion.Estado.ENTREGADO_VERIFICADO: "primary",
    Publicacion.Estado.SIN_RECLAMAR: "secondary",
    Publicacion.Estado.CERRADO_POR_AUTOR: "secondary",
}


@register.filter
def color_estado(estado):
    return COLORES_ESTADO.get(estado, "secondary")


COLORES_COORDINACION = {
    "SOLICITADA": "warning",
    "ACTIVA": "info",
    "CERRADA": "primary",
    "RECHAZADA": "secondary",
    "CANCELADA": "secondary",
    "VENCIDA": "secondary",
    "BLOQUEADA": "danger",
    "REVISION": "info",
}


@register.filter
def color_coordinacion(estado):
    return COLORES_COORDINACION.get(estado, "secondary")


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
