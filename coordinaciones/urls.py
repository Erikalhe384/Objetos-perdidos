from django.urls import path

from . import views

app_name = "coordinaciones"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("solicitar/<int:pk>/", views.solicitar, name="solicitar"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/aceptar/", views.aceptar, name="aceptar"),
    path("<int:pk>/rechazar/", views.rechazar, name="rechazar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("<int:pk>/pin/", views.validar_pin, name="pin"),
]
