from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from publicaciones.views import inicio

admin.site.site_header = "Objetos Perdidos — Administración"
admin.site.site_title = "Objetos Perdidos"

urlpatterns = [
    path("", inicio, name="inicio"),
    path("objetos/", include("publicaciones.urls")),
    path("coordinaciones/", include("coordinaciones.urls")),
    path("cuenta/", include("usuarios.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
