from django.contrib import admin, messages

from . import servicios
from .models import Coordinacion, IntentoPin


class IntentoPinInline(admin.TabularInline):
    model = IntentoPin
    extra = 0
    can_delete = False
    readonly_fields = ["fecha", "usuario", "correcto"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Coordinacion)
class CoordinacionAdmin(admin.ModelAdmin):
    list_display = ["id", "publicacion", "estado", "dueno", "hallador", "intentos_pin", "solicitada", "aceptada"]
    list_filter = ["estado", "solicitada"]
    search_fields = ["publicacion__titulo", "dueno__email", "hallador__email", "solicitante__email"]
    date_hierarchy = "solicitada"
    # El PIN nunca se muestra en el panel de administración.
    exclude = ["pin"]
    readonly_fields = ["publicacion", "solicitante", "dueno", "hallador", "mensaje", "estado", "intentos_pin",
                       "recordatorio_enviado", "solicitada", "aceptada", "cerrada", "motivo", "finalizada_por"]
    inlines = [IntentoPinInline]
    actions = ["reactivar", "anular"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _aplicar(self, request, queryset, funcion, texto):
        hechas = 0
        for coordinacion in queryset.select_related("publicacion"):
            try:
                funcion(coordinacion, request.user)
                hechas += 1
            except servicios.ErrorCoordinacion as error:
                self.message_user(request, f"#{coordinacion.pk}: {error}", messages.WARNING)
        if hechas:
            self.message_user(request, f"{hechas} coordinación(es) {texto}.", messages.SUCCESS)

    @admin.action(description="Reactivar (PIN nuevo, intentos en 0)")
    def reactivar(self, request, queryset):
        self._aplicar(request, queryset.filter(estado=Coordinacion.Estado.BLOQUEADA), servicios.reactivar,
                      "reactivadas")

    @admin.action(description="Anular y devolver la publicación al tablero")
    def anular(self, request, queryset):
        self._aplicar(request, queryset.filter(estado=Coordinacion.Estado.BLOQUEADA), servicios.anular,
                      "anuladas")


@admin.register(IntentoPin)
class IntentoPinAdmin(admin.ModelAdmin):
    list_display = ["fecha", "usuario", "coordinacion", "correcto"]
    list_filter = ["correcto", "fecha"]
    search_fields = ["usuario__email"]
    readonly_fields = ["fecha", "usuario", "coordinacion", "correcto"]

    def has_add_permission(self, request):
        return False
