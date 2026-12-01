from django.urls import path

from . import views

app_name = "auditoria"

urlpatterns = [
    # Partes de la entrega
    path("coordinacion/<int:pk>/evidencia/", views.subir, name="subir"),
    path("evidencia/<int:pk>/responder/", views.responder, name="responder"),
    path("evidencia/<int:pk>/archivo/", views.archivo, name="archivo"),
    # Administración
    path("evidencias/", views.evidencias, name="evidencias"),
    path("evidencia/<int:pk>/", views.evidencia, name="evidencia"),
    path("evidencia/<int:pk>/aprobar/", views.aprobar, name="aprobar"),
    path("evidencia/<int:pk>/rechazar/", views.rechazar, name="rechazar"),
    path("desbloqueos/", views.desbloqueos, name="desbloqueos"),
    path("desbloqueos/coordinacion/<int:pk>/reactivar/", views.reactivar, name="reactivar"),
    path("desbloqueos/coordinacion/<int:pk>/anular/", views.anular, name="anular"),
    path("desbloqueos/usuario/<int:pk>/", views.desbloquear_usuario, name="desbloquear_usuario"),
    path("bitacora/", views.bitacora, name="bitacora"),
    path("estadisticas/", views.panel, name="estadisticas"),
]
