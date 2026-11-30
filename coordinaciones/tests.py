import io
from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from publicaciones.models import Categoria, Publicacion, PuntoCustodia
from usuarios.models import Usuario

from . import servicios
from .models import Coordinacion, IntentoPin
from .servicios import ErrorCoordinacion

P = Publicacion.Estado
C = Coordinacion.Estado


def usuario(email, **extra):
    return Usuario.objects.create_user(email, "Clave.Segura.2026", first_name=email.split("@")[0].title(),
                                       last_name="Prueba", is_active=True, email_verificado=True,
                                       telefono="987654321", **extra)


class Base(TestCase):
    def setUp(self):
        self.ana = usuario("ana@uni.edu")
        self.luis = usuario("luis@uni.edu")
        self.eva = usuario("eva@uni.edu")
        self.cat = Categoria.objects.get(nombre="Electrónicos")

    def publicar(self, autor=None, tipo="ENCONTRADO", **extra):
        datos = dict(tipo=tipo, categoria=self.cat, titulo="Celular", descripcion="Negro",
                     rasgo_verificador="funda con gato" if tipo == "ENCONTRADO" else "",
                     fecha_suceso=timezone.localdate(), bloque="B")
        datos.update(extra)
        return Publicacion.objects.create(autor=autor or self.ana, **datos)

    def activa(self, publicacion=None, solicitante=None):
        publicacion = publicacion or self.publicar()
        c = servicios.solicitar(publicacion, solicitante or self.luis, "Tiene una funda con un gato")
        return servicios.aceptar(c, publicacion.autor)

    def refrescar(self, *objetos):
        for o in objetos:
            o.refresh_from_db()


class SolicitudTests(Base):
    def test_es_mio_asigna_papeles_y_bloquea_la_publicacion(self):
        p = self.publicar()
        with self.captureOnCommitCallbacks(execute=True):
            c = servicios.solicitar(p, self.luis, "Tiene una funda con un gato")
        p.refresh_from_db()
        self.assertEqual(p.estado, P.EN_COORDINACION)
        self.assertEqual((c.estado, c.dueno, c.hallador), (C.SOLICITADA, self.luis, self.ana))
        self.assertEqual(c.pin, "")
        self.assertEqual([m.to for m in mail.outbox], [["ana@uni.edu"]])

    def test_lo_encontre_hace_dueno_al_autor(self):
        c = servicios.solicitar(self.publicar(tipo="PERDIDO"), self.luis, "Lo vi en el aula B-201")
        self.assertEqual((c.dueno, c.hallador), (self.ana, self.luis))

    def test_no_se_puede_solicitar_la_propia_publicacion(self):
        with self.assertRaises(ErrorCoordinacion):
            servicios.solicitar(self.publicar(), self.ana, "Es mío de verdad")

    def test_solo_una_solicitud_en_curso_por_publicacion(self):
        p = self.publicar()
        servicios.solicitar(p, self.luis, "Tiene una funda con un gato")
        with self.assertRaises(ErrorCoordinacion):
            servicios.solicitar(Publicacion.objects.get(pk=p.pk), self.eva, "También es mío")
        # Aun con una copia desactualizada en memoria, la actualización condicional lo impide.
        p.estado = P.PUBLICADO
        with self.assertRaises(ErrorCoordinacion):
            servicios.solicitar(p, self.eva, "También es mío")
        self.assertEqual(Coordinacion.objects.count(), 1)

    def test_limite_de_solicitudes_simultaneas(self):
        for _ in range(3):
            servicios.solicitar(self.publicar(), self.luis, "Tiene una funda con un gato")
        with self.assertRaisesMessage(ErrorCoordinacion, "3 solicitudes en curso"):
            servicios.solicitar(self.publicar(), self.luis, "Tiene una funda con un gato")

    def test_usuario_bloqueado_no_puede_solicitar(self):
        self.luis.bloqueado_hasta = timezone.now() + timedelta(hours=3)
        with self.assertRaises(ErrorCoordinacion):
            servicios.solicitar(self.publicar(), self.luis, "Tiene una funda con un gato")

    def test_rechazar_devuelve_la_publicacion(self):
        p = self.publicar()
        c = servicios.solicitar(p, self.luis, "Es negro")
        with self.assertRaises(ErrorCoordinacion):
            servicios.rechazar(c, self.eva)
        servicios.rechazar(c, self.ana, "No coincide")
        self.refrescar(p)
        self.assertEqual((c.estado, c.motivo, p.estado), (C.RECHAZADA, "No coincide", P.PUBLICADO))


class PinTests(Base):
    def test_aceptar_genera_pin_y_lo_envia_solo_al_dueno(self):
        p = self.publicar()
        c = servicios.solicitar(p, self.luis, "Tiene una funda con un gato")
        with self.captureOnCommitCallbacks(execute=True):
            servicios.aceptar(c, self.ana)
        self.assertEqual(c.estado, C.ACTIVA)
        self.assertRegex(c.pin, r"^\d{4}$")
        correos = {m.to[0]: m.body for m in mail.outbox}
        self.assertIn(c.pin, correos["luis@uni.edu"])
        self.assertNotIn(c.pin, correos["ana@uni.edu"])

    def test_pin_correcto_entrega(self):
        c = self.activa()
        pin = c.pin
        with self.assertRaises(ErrorCoordinacion):  # el dueño no ingresa el PIN
            servicios.validar_pin(c, self.luis, pin)
        self.assertEqual(servicios.validar_pin(c, self.ana, pin), (True, 3))
        self.refrescar(c.publicacion)
        self.assertEqual((c.estado, c.pin, c.publicacion.estado), (C.CERRADA, "", P.ENTREGADO))

    def test_tres_pin_incorrectos_bloquean(self):
        c = self.activa()
        malo = "0000" if c.pin != "0000" else "1111"
        self.assertEqual(servicios.validar_pin(c, self.ana, malo), (False, 2))
        self.assertEqual(servicios.validar_pin(c, self.ana, malo), (False, 1))
        self.assertEqual(servicios.validar_pin(c, self.ana, malo), (False, 0))
        self.refrescar(c.publicacion)
        self.assertEqual((c.estado, c.pin, c.publicacion.estado), (C.BLOQUEADA, "", P.BLOQUEADO))
        self.assertEqual(IntentoPin.objects.filter(correcto=False).count(), 3)
        with self.assertRaises(ErrorCoordinacion):
            servicios.validar_pin(c, self.ana, malo)

    def test_limite_por_usuario_en_24h(self):
        # Ana falla 3 veces en una coordinación y 2 en otra: queda bloqueada 24 h.
        c1 = self.activa()
        malo1 = "0000" if c1.pin != "0000" else "1111"
        for _ in range(3):
            servicios.validar_pin(c1, self.ana, malo1)
        c2 = self.activa(solicitante=self.eva)
        malo2 = "0000" if c2.pin != "0000" else "1111"
        servicios.validar_pin(c2, self.ana, malo2)
        self.ana.refresh_from_db()
        self.assertIsNone(self.ana.bloqueado_hasta)
        servicios.validar_pin(c2, self.ana, malo2)
        self.ana.refresh_from_db()
        self.assertTrue(servicios.usuario_bloqueado(self.ana))
        with self.assertRaisesMessage(ErrorCoordinacion, "Por seguridad"):
            servicios.validar_pin(c2, self.ana, c2.pin)

    def test_pin_mal_formado_no_cuenta_como_intento(self):
        c = self.activa()
        with self.assertRaises(ErrorCoordinacion):
            servicios.validar_pin(c, self.ana, "12a")
        self.assertEqual(IntentoPin.objects.count(), 0)

    def test_cancelar_invalida_el_pin(self):
        c = self.activa()
        servicios.cancelar(c, self.luis, "No es mi celular")
        self.refrescar(c.publicacion)
        self.assertEqual((c.estado, c.pin, c.publicacion.estado), (C.CANCELADA, "", P.PUBLICADO))
        with self.assertRaises(ErrorCoordinacion):
            servicios.cancelar(c, self.eva)

    def test_admin_reactiva_con_pin_nuevo(self):
        c = self.activa()
        for _ in range(3):
            servicios.validar_pin(c, self.ana, "0000" if c.pin != "0000" else "1111")
        admin = usuario("admin@uni.edu", rol=Usuario.Rol.ADMIN)
        servicios.reactivar(c, admin)
        self.refrescar(c.publicacion)
        self.assertEqual((c.estado, c.intentos_pin, c.publicacion.estado), (C.ACTIVA, 0, P.EN_COORDINACION))
        self.assertRegex(c.pin, r"^\d{4}$")

    def test_admin_anula_y_devuelve_al_tablero(self):
        c = self.activa()
        for _ in range(3):
            servicios.validar_pin(c, self.ana, "0000" if c.pin != "0000" else "1111")
        servicios.anular(c, usuario("admin@uni.edu", rol=Usuario.Rol.ADMIN))
        self.refrescar(c.publicacion)
        self.assertEqual((c.estado, c.publicacion.estado), (C.BLOQUEADA, P.PUBLICADO))


class CustodioTests(Base):
    def setUp(self):
        super().setUp()
        self.vigilante = usuario("vigilancia@uni.edu", rol=Usuario.Rol.CUSTODIO)
        self.punto = PuntoCustodia.objects.create(nombre="Vigilancia")
        self.punto.custodios.add(self.vigilante)

    def test_custodio_acepta_y_entrega(self):
        p = self.publicar(punto_custodia=self.punto)
        c = servicios.solicitar(p, self.luis, "Tiene una funda con un gato")
        self.assertIn(c, Coordinacion.objects.por_atender(self.vigilante))
        servicios.aceptar(c, self.vigilante)
        self.assertEqual(servicios.validar_pin(c, self.vigilante, c.pin)[0], True)

    def test_custodio_de_otro_punto_no_actua(self):
        otro = usuario("otro@uni.edu", rol=Usuario.Rol.CUSTODIO)
        PuntoCustodia.objects.create(nombre="Secretaría").custodios.add(otro)
        c = servicios.solicitar(self.publicar(punto_custodia=self.punto), self.luis, "Funda con gato")
        with self.assertRaises(ErrorCoordinacion):
            servicios.aceptar(c, otro)


class VencimientoTests(Base):
    def test_solicitud_sin_respuesta_vence_a_las_48h(self):
        c = servicios.solicitar(self.publicar(), self.luis, "Funda con gato")
        r = servicios.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=47))
        self.assertEqual(r["solicitudes_vencidas"], 0)
        servicios.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=49))
        self.refrescar(c, c.publicacion)
        self.assertEqual((c.estado, c.publicacion.estado), (C.VENCIDA, P.PUBLICADO))

    def test_recordatorio_a_las_24h_y_vencimiento_a_las_72h(self):
        c = self.activa()
        with self.captureOnCommitCallbacks(execute=True):
            r = servicios.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=25))
        self.assertEqual(r["recordatorios"], 1)
        self.assertTrue(any("Recordatorio" in m.subject for m in mail.outbox))
        r = servicios.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=26))
        self.assertEqual(r["recordatorios"], 0)  # solo una vez

        call_command("procesar_vencimientos", stdout=io.StringIO())
        self.refrescar(c)
        self.assertEqual(c.estado, C.ACTIVA)
        servicios.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=73))
        self.refrescar(c, c.publicacion)
        self.assertEqual((c.estado, c.pin, c.publicacion.estado), (C.VENCIDA, "", P.PUBLICADO))


class VistaTests(Base):
    def test_flujo_completo_por_http(self):
        p = self.publicar()
        self.client.force_login(self.luis)
        r = self.client.get(reverse("publicaciones:detalle", args=[p.pk]))
        self.assertContains(r, "Es mío")
        r = self.client.post(reverse("coordinaciones:solicitar", args=[p.pk]), {"mensaje": "Tiene una funda con gato"})
        c = Coordinacion.objects.get()
        self.assertRedirects(r, c.get_absolute_url())
        r = self.client.get(c.get_absolute_url())
        self.assertNotContains(r, "funda con gato\n")  # el rasgo oculto no se muestra al solicitante
        self.assertNotContains(r, self.ana.email)  # contactos ocultos hasta aceptar

        self.client.force_login(self.ana)
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, "Tu rasgo verificador")
        r = self.client.post(reverse("coordinaciones:aceptar", args=[c.pk]), HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["ok"], True)
        c.refresh_from_db()
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, self.luis.email)
        self.assertNotContains(r, c.pin)  # el hallador nunca ve el PIN

        self.client.force_login(self.luis)
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, c.pin)
        self.assertContains(r, self.ana.email)

        self.client.force_login(self.ana)
        r = self.client.post(reverse("coordinaciones:pin", args=[c.pk]), {"pin": c.pin}, HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["ok"], True)
        p.refresh_from_db()
        self.assertEqual(p.estado, P.ENTREGADO)

    def test_tercero_no_ve_la_coordinacion(self):
        c = self.activa()
        self.client.force_login(self.eva)
        self.assertEqual(self.client.get(c.get_absolute_url()).status_code, 404)
        r = self.client.post(reverse("coordinaciones:pin", args=[c.pk]), {"pin": c.pin})
        self.assertEqual(r.status_code, 404)

    def test_pin_incorrecto_responde_intentos_restantes(self):
        c = self.activa()
        self.client.force_login(self.ana)
        malo = "0000" if c.pin != "0000" else "1111"
        r = self.client.post(reverse("coordinaciones:pin", args=[c.pk]), {"pin": malo}, HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["restantes"], 2)

    def test_insignia_de_pendientes(self):
        servicios.solicitar(self.publicar(), self.luis, "Funda con gato")
        self.client.force_login(self.ana)
        r = self.client.get(reverse("publicaciones:tablero"))
        self.assertEqual(r.context["coordinaciones_pendientes"], 1)
