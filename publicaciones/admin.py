from django.contrib import admin
from django.utils.html import format_html

from .models import Categoria, Publicacion, PuntoCustodia, RegistroEstado


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "icono", "es_documento", "orden"]
    list_editable = ["orden", "es_documento"]


@admin.register(PuntoCustodia)
class PuntoCustodiaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "bloque", "horario", "activo"]
    list_filter = ["activo"]
    filter_horizontal = ["custodios"]


class RegistroEstadoInline(admin.TabularInline):
    model = RegistroEstado
    extra = 0
    can_delete = False
    readonly_fields = ["fecha", "anterior", "nuevo", "actor", "nota"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Publicacion)
class PublicacionAdmin(admin.ModelAdmin):
    list_display = ["titulo", "tipo", "estado", "categoria", "facultad", "bloque", "autor", "creado", "miniatura"]
    list_filter = ["tipo", "estado", "categoria", "facultad", "creado"]
    search_fields = ["titulo", "descripcion", "autor__email"]
    date_hierarchy = "creado"
    raw_id_fields = ["autor"]
    # El estado solo cambia mediante transiciones registradas en la bitácora.
    readonly_fields = ["estado", "creado", "actualizado"]
    inlines = [RegistroEstadoInline]

    @admin.display(description="Imagen")
    def miniatura(self, obj):
        if obj.imagen:
            return format_html('<img src="{}" style="height:40px;border-radius:4px">', obj.imagen.url)
        return "—"
