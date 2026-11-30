from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "usuarios"

urlpatterns = [
    path("registro/", views.registro, name="registro"),
    path("registro/enviado/", views.registro_enviado, name="registro_enviado"),
    path("verificar/<uidb64>/<token>/", views.verificar, name="verificar"),
    path("verificar/reenviar/", views.reenviar_verificacion, name="reenviar"),
    path("ingresar/", views.LoginView.as_view(), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("perfil/", views.perfil, name="perfil"),
    path("contrasena/recuperar/", views.PasswordResetView.as_view(), name="password_reset"),
    path(
        "contrasena/recuperar/enviado/",
        auth_views.PasswordResetDoneView.as_view(template_name="usuarios/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "contrasena/restablecer/<uidb64>/<token>/",
        views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "contrasena/restablecer/listo/",
        auth_views.PasswordResetCompleteView.as_view(template_name="usuarios/password_reset_complete.html"),
        name="password_reset_complete",
    ),
]
