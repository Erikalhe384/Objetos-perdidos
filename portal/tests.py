from django.test import TestCase
from django.urls import reverse

from publicaciones.models import PuntoCustodia
from usuarios.models import Usuario


class PortalTests(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            email="ana@uni.edu", password="clave-segura-123", first_name="Ana", last_name="Ríos",
            is_active=True, email_verificado=True)

    def test_inicio_con_sesion_muestra_modulos(self):
        self.client.force_login(self.usuario)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Mis Módulos")
        self.assertContains(r, reverse("publicaciones:modulo"))
        self.assertNotContains(r, "Administración</span>")

    def test_staff_ve_modulo_administracion_y_admin_ve_gestion(self):
        self.usuario.is_staff = True
        self.usuario.save()
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get(reverse("inicio")), "Administración")
        # El bloque de Gestión (auditoría) es solo para el rol Administrador.
        self.assertNotContains(self.client.get(reverse("publicaciones:modulo")), "Evidencias de entrega")
        self.usuario.rol = Usuario.Rol.ADMIN
        self.usuario.save()
        r = self.client.get(reverse("publicaciones:modulo"))
        self.assertContains(r, "Evidencias de entrega")
        self.assertContains(r, "Auditoría")

    def test_modulo_objetos_lista_opciones_y_requiere_sesion(self):
        self.assertEqual(self.client.get(reverse("publicaciones:modulo")).status_code, 302)
        self.client.force_login(self.usuario)
        r = self.client.get(reverse("publicaciones:modulo"))
        for texto in ("Tablero de objetos", "Reportar pérdida", "Reportar hallazgo",
                      "Mis publicaciones", "Coordinaciones de entrega", "Puntos de custodia"):
            self.assertContains(r, texto)
        self.assertNotContains(r, "Evidencias de entrega")

    def test_pestana_activa_en_vistas_del_modulo(self):
        self.client.force_login(self.usuario)
        r = self.client.get(reverse("publicaciones:crear", args=["encontrado"]))
        self.assertEqual(r.context["modulo_activa"], "encontrado")
        r = self.client.get(reverse("coordinaciones:lista"))
        self.assertEqual(r.context["modulo_activa"], "coordinaciones")

    def test_puntos_de_custodia_solo_activos(self):
        PuntoCustodia.objects.create(nombre="Vigilancia central", horario="7:00 a 22:00")
        PuntoCustodia.objects.create(nombre="Punto cerrado", activo=False)
        self.client.force_login(self.usuario)
        r = self.client.get(reverse("publicaciones:custodia"))
        self.assertContains(r, "Vigilancia central")
        self.assertNotContains(r, "Punto cerrado")
