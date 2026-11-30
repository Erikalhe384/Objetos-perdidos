from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.http import require_http_methods

from .correo import enviar_verificacion, token_verificacion
from .forms import LoginForm, PerfilForm, RegistroForm, ReenviarVerificacionForm
from .models import Postulante, Usuario


@require_http_methods(["GET", "POST"])
def registro(request):
    if request.user.is_authenticated:
        return redirect("publicaciones:tablero")

    if request.method == "POST":
        # Una cuenta sin verificar no bloquea el correo: quien realmente controla
        # el buzón puede volver a registrarse y verificarla.
        email = request.POST.get("email", "").strip().lower()
        pendiente = Usuario.objects.filter(email__iexact=email, email_verificado=False).first() if email else None
        form = RegistroForm(request.POST, instance=pendiente)
        if form.is_valid():
            usuario = form.save()
            enviar_verificacion(request, usuario)
            request.session["registro_email"] = usuario.email
            return redirect("usuarios:registro_enviado")
    else:
        form = RegistroForm(initial={"tipo": Usuario.Tipo.REGULAR, "medio_preferido": Usuario.MedioContacto.WHATSAPP})
    return render(request, "usuarios/registro.html", {"form": form})


def registro_enviado(request):
    return render(request, "usuarios/registro_enviado.html", {"email": request.session.get("registro_email")})


def verificar(request, uidb64, token):
    try:
        usuario = Usuario.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, Usuario.DoesNotExist):
        usuario = None

    if usuario is None or not token_verificacion.check_token(usuario, token):
        return render(request, "usuarios/verificacion_resultado.html", {"ok": False}, status=400)

    with transaction.atomic():
        if usuario.tipo == Usuario.Tipo.PREUNIVERSITARIO:
            # Actualización condicional: solo la primera cuenta en verificar se queda el código.
            vinculados = Postulante.objects.filter(
                codigo__iexact=usuario.codigo_postulante, activo=True, usuario__isnull=True
            ).update(usuario=usuario)
            if vinculados != 1:
                return render(request, "usuarios/verificacion_resultado.html",
                              {"ok": False, "codigo_ocupado": True}, status=409)
        usuario.email_verificado = True
        usuario.is_active = True
        usuario.save(update_fields=["email_verificado", "is_active"])

    login(request, usuario, backend="django.contrib.auth.backends.AllowAllUsersModelBackend")
    messages.success(request, f"¡Bienvenido, {usuario.nombre_corto}! Tu correo quedó verificado.")
    return redirect("publicaciones:tablero")


@require_http_methods(["GET", "POST"])
def reenviar_verificacion(request):
    form = ReenviarVerificacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = Usuario.objects.filter(
            email__iexact=form.cleaned_data["email"], email_verificado=False
        ).first()
        if usuario:
            enviar_verificacion(request, usuario)
        # Mismo mensaje exista o no la cuenta, para no revelar qué correos están registrados.
        messages.info(request, "Si hay una cuenta pendiente con ese correo, te enviamos un nuevo enlace.")
        return redirect("usuarios:login")
    return render(request, "usuarios/reenviar_verificacion.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "usuarios/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@login_required
@require_http_methods(["GET", "POST"])
def perfil(request):
    form = PerfilForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Perfil actualizado.")
        return redirect("usuarios:perfil")
    return render(request, "usuarios/perfil.html", {"form": form})


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "usuarios/password_reset_form.html"
    email_template_name = "usuarios/correos/password_reset.txt"
    html_email_template_name = "usuarios/correos/password_reset.html"
    subject_template_name = "usuarios/correos/password_reset_asunto.txt"
    success_url = reverse_lazy("usuarios:password_reset_done")


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "usuarios/password_reset_confirm.html"
    success_url = reverse_lazy("usuarios:password_reset_complete")
