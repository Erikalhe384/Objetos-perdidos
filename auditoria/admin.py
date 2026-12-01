from django.contrib import admin

from .models import Evidencia, PeriodoAcademico


@admin.register(PeriodoAcademico)
class PeriodoAcademicoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "inicio", "fin"]


@admin.register(Evidencia)
class EvidenciaAdmin(admin.ModelAdmin):
    """Solo consulta: las evidencias se deciden desde el panel de Auditoría del módulo."""

    list_display = ["id", "coordinacion", "subida_por", "estado", "respuesta", "fecha", "plazo_objecion"]
    list_filter = ["estado", "respuesta", "fecha"]
    search_fields = ["coordinacion__publicacion__titulo", "subida_por__email"]
    exclude = ["archivo"]
    readonly_fields = [f.name for f in Evidencia._meta.fields if f.name != "archivo"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
