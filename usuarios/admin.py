from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.shortcuts import redirect, render
from django.urls import path, reverse

from .forms import ImportarPostulantesForm
from .models import Facultad, Postulante, Usuario
from .servicios import importar_postulantes


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "tipo", "rol", "facultad", "email_verificado", "is_active"]
    list_filter = ["rol", "tipo", "email_verificado", "is_active", "facultad"]
    search_fields = ["email", "first_name", "last_name", "codigo_postulante"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos personales", {"fields": ("first_name", "last_name", "tipo", "facultad", "codigo_postulante")}),
        ("Contacto", {"fields": ("telefono", "medio_preferido", "acepto_consentimiento")}),
        ("Estado", {"fields": ("rol", "email_verificado", "is_active", "bloqueado_hasta")}),
        ("Permisos", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions"), "classes": ("collapse",)}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "first_name", "last_name", "rol", "password1", "password2")}),
    )
    readonly_fields = ["acepto_consentimiento", "last_login", "date_joined"]


@admin.register(Facultad)
class FacultadAdmin(admin.ModelAdmin):
    list_display = ["nombre", "sigla", "activa"]
    list_editable = ["activa"]
    search_fields = ["nombre", "sigla"]


@admin.register(Postulante)
class PostulanteAdmin(admin.ModelAdmin):
    list_display = ["codigo", "nombres", "ciclo", "activo", "usuario"]
    list_filter = ["activo", "ciclo"]
    search_fields = ["codigo", "nombres"]
    raw_id_fields = ["usuario"]
    change_list_template = "admin/usuarios/postulante/change_list.html"

    def get_urls(self):
        propias = [
            path("importar/", self.admin_site.admin_view(self.importar), name="usuarios_postulante_importar"),
        ]
        return propias + super().get_urls()

    def importar(self, request):
        form = ImportarPostulantesForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                r = importar_postulantes(form.cleaned_data["archivo"].read(), form.cleaned_data["desactivar_ausentes"])
            except ValueError as error:
                form.add_error("archivo", str(error))
            else:
                self.message_user(
                    request,
                    f"Importación lista: {r['creados']} nuevos, {r['actualizados']} actualizados, "
                    f"{r['desactivados']} desactivados, {r['omitidos']} filas vacías.",
                    messages.SUCCESS,
                )
                return redirect(reverse("admin:usuarios_postulante_changelist"))
        contexto = {**self.admin_site.each_context(request), "form": form,
                    "opts": self.model._meta, "title": "Importar postulantes"}
        return render(request, "admin/usuarios/postulante/importar.html", contexto)
