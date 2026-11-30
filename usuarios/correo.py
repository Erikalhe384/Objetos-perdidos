from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


class TokenVerificacion(PasswordResetTokenGenerator):
    """Token de un solo uso: deja de ser válido en cuanto se verifica el correo."""

    key_salt = "usuarios.TokenVerificacion"

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.email}{user.email_verificado}{user.password}{timestamp}"


token_verificacion = TokenVerificacion()


def enviar_correo(asunto, plantilla, contexto, destinatario):
    """Envía un correo con versión texto (`<plantilla>.txt`) y HTML (`<plantilla>.html`)."""
    contexto = {"institucion": settings.OBJPER["NOMBRE_INSTITUCION"], **contexto}
    texto = render_to_string(f"{plantilla}.txt", contexto)
    html = render_to_string(f"{plantilla}.html", contexto)
    mensaje = EmailMultiAlternatives(asunto, texto, settings.DEFAULT_FROM_EMAIL, [destinatario])
    mensaje.attach_alternative(html, "text/html")
    mensaje.send()


def enviar_verificacion(request, usuario):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = token_verificacion.make_token(usuario)
    enlace = request.build_absolute_uri(reverse("usuarios:verificar", args=[uid, token]))
    horas = settings.PASSWORD_RESET_TIMEOUT // 3600
    enviar_correo(
        "Verifica tu correo — Objetos Perdidos",
        "usuarios/correos/verificacion",
        {"usuario": usuario, "enlace": enlace, "horas": horas},
        usuario.email,
    )
