from django.urls import path

from . import views

app_name = "publicaciones"

urlpatterns = [
    path("", views.modulo, name="modulo"),
    path("tablero/", views.tablero, name="tablero"),
    path("custodia/", views.custodia, name="custodia"),
    path("mias/", views.mis_publicaciones, name="mias"),
    path("publicar/<str:tipo>/", views.crear, name="crear"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/editar/", views.editar, name="editar"),
    path("<int:pk>/cerrar/", views.cerrar, name="cerrar"),
    path("<int:pk>/republicar/", views.republicar, name="republicar"),
]
