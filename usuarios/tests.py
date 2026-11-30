import re

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Facultad, Postulante, Usuario
from .servicios import importar_postulantes

OBJPER_TEST = {"NOMBRE_INSTITUCION": "U", "DOMINIOS_INSTITUCIONALES": ["uni.edu"]}


def datos_registro(**extra):
    base = {
        "tipo": "REGULAR", "first_name": "Ana", "last_name": "Torres", "email": "ana@uni.edu",
        "codigo_postulante": "", "telefono": "987654321", "medio_preferido": "WHATSAPP",
        "password1": "Clave.Segura.2026", "password2": "Clave.Segura.2026", "acepta": "on",
    }
    base.update(extra)
    return base


def enlace_del_correo():
    return re.search(r"https?://\S+/verificar/\S+/", mail.outbox[-1].body).group(0)


class RegistroTests(TestCase):
    def setUp(self):
        from django.conf import settings
        self.cfg = {**settings.OBJPER, **OBJPER_TEST}
        self.facultad = Facultad.objects.create(nombre="Ingeniería")

    def post(self, **extra):
        with self.settings(OBJPER=self.cfg):
            return self.client.post(reverse("usuarios:registro"), datos_registro(facultad=self.facultad.pk, **extra))

    def test_regular_requiere_dominio_institucional(self):
        r = self.post(email="ana@gmail.com")
        self.assertContains(r, "correo institucional")
        self.assertFalse(Usuario.objects.exists())

    def test_subdominio_institucional_permitido(self):
        r = self.post(email="ana@alumnos.uni.edu")
        self.assertRedirects(r, reverse("usuarios:registro_enviado"))

    def test_registro_crea_cuenta_inactiva_y_envia_correo(self):
        r = self.post()
        self.assertRedirects(r, reverse("usuarios:registro_enviado"))
        u = Usuario.objects.get(email="ana@uni.edu")
        self.assertFalse(u.is_active)
        self.assertFalse(u.email_verificado)
        self.assertIsNotNone(u.acepto_consentimiento)
        self.assertEqual(len(mail.outbox), 1)

    def test_verificacion_activa_e_inicia_sesion_y_token_es_de_un_uso(self):
        self.post()
        enlace = enlace_del_correo()
        r = self.client.get(enlace)
        self.assertRedirects(r, reverse("publicaciones:tablero"))
        u = Usuario.objects.get(email="ana@uni.edu")
        self.assertTrue(u.is_active and u.email_verificado)
        self.client.logout()
        self.assertEqual(self.client.get(enlace).status_code, 400)

    def test_login_sin_verificar_muestra_aviso(self):
        self.post()
        r = self.client.post(reverse("usuarios:login"), {"username": "ana@uni.edu", "password": "Clave.Segura.2026"})
        self.assertContains(r, "Aún no verificas tu correo")

    def test_reregistro_sobre_cuenta_sin_verificar(self):
        self.post()
        r = self.post(first_name="Ana María", password1="Otra.Clave.2026", password2="Otra.Clave.2026")
        self.assertRedirects(r, reverse("usuarios:registro_enviado"))
        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Usuario.objects.get().first_name, "Ana María")

    def test_correo_verificado_no_se_puede_reusar(self):
        Usuario.objects.create_user("ana@uni.edu", "x", first_name="A", last_name="T", email_verificado=True)
        r = self.post()
        self.assertContains(r, "Ya existe una cuenta")

    def test_whatsapp_requiere_telefono(self):
        r = self.post(telefono="")
        self.assertContains(r, "Ingresa tu número")


class PreuniversitarioTests(TestCase):
    def setUp(self):
        from django.conf import settings
        self.cfg = {**settings.OBJPER, **OBJPER_TEST}
        Postulante.objects.create(codigo="PRE001")

    def post(self, email, codigo="pre001"):
        with self.settings(OBJPER=self.cfg):
            return self.client.post(reverse("usuarios:registro"), datos_registro(
                tipo="PREUNIVERSITARIO", email=email, codigo_postulante=codigo))

    def test_codigo_invalido(self):
        r = self.post("pre@gmail.com", codigo="NOEXISTE")
        self.assertContains(r, "no está habilitado")

    def test_codigo_valido_cualquier_dominio_y_se_vincula_al_verificar(self):
        self.assertRedirects(self.post("pre@gmail.com"), reverse("usuarios:registro_enviado"))
        self.assertIsNone(Postulante.objects.get().usuario)
        self.client.get(enlace_del_correo())
        self.assertEqual(Postulante.objects.get().usuario.email, "pre@gmail.com")

    def test_solo_la_primera_verificacion_se_queda_el_codigo(self):
        self.post("uno@gmail.com")
        enlace_uno = enlace_del_correo()
        self.post("dos@gmail.com")
        enlace_dos = enlace_del_correo()
        self.client.get(enlace_dos)
        self.client.logout()
        r = self.client.get(enlace_uno)
        self.assertEqual(r.status_code, 409)
        self.assertFalse(Usuario.objects.get(email="uno@gmail.com").is_active)

    def test_codigo_desactivado_no_permite_registro(self):
        Postulante.objects.update(activo=False)
        self.assertContains(self.post("pre@gmail.com"), "no está habilitado")


class ImportarPostulantesTests(TestCase):
    def test_csv_con_encabezado_y_punto_y_coma(self):
        r = importar_postulantes("codigo;nombres;ciclo\nA1;Ana;2026-II\nb2;Beto;2026-II\n".encode("utf-8"))
        self.assertEqual(r["creados"], 2)
        self.assertTrue(Postulante.objects.filter(codigo="B2").exists())

    def test_desactivar_ausentes(self):
        Postulante.objects.create(codigo="VIEJO")
        r = importar_postulantes(b"NUEVO,Ana,2026-II\n", desactivar_ausentes=True)
        self.assertEqual(r["desactivados"], 1)
        self.assertFalse(Postulante.objects.get(codigo="VIEJO").activo)

    def test_csv_en_cp1252(self):
        importar_postulantes("X1,José Ñúñez,2026\n".encode("cp1252"))
        self.assertEqual(Postulante.objects.get().nombres, "José Ñúñez")
