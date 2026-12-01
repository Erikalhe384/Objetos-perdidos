import io
import shutil
import tempfile
from datetime import date, timedelta

from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from coordinaciones import servicios as coord
from coordinaciones.models import Coordinacion
from coordinaciones.servicios import ErrorCoordinacion
from coordinaciones.tests import Base, usuario
from publicaciones.coincidencias import posibles_coincidencias
from publicaciones.models import Categoria, Publicacion
from usuarios.models import Facultad, Usuario

from . import estadisticas, servicios
from .models import Evidencia, PeriodoAcademico

P = Publicacion.Estado
C = Coordinacion.Estado
CARPETA = tempfile.mkdtemp()


def imagen(nombre="foto.png"):
    salida = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 30, 30)).save(salida, format="PNG")
    return salida.getvalue()


@override_settings(EVIDENCIAS_ROOT=CARPETA)
class BaseAuditoria(Base):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(CARPETA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.admin = usuario("admin@uni.edu", rol=Usuario.Rol.ADMIN)

    def subir(self, c, quien, **kw):
        return servicios.subir(c, quien, ContentFile(imagen()), "Le entregué el objeto en la biblioteca")

    def vencida(self):
        c = self.activa()
        coord.procesar_vencimientos(ahora=timezone.now() + timedelta(hours=73))
        c.refresh_from_db()
        return c

    def pasar_plazo(self, e):
        Evidencia.objects.filter(pk=e.pk).update(plazo_objecion=timezone.now() - timedelta(minutes=1))
        e.refresh_from_db()


class SubirEvidenciaTests(BaseAuditoria):
    def test_desde_coordinacion_activa_pasa_a_revision_e_invalida_el_pin(self):
        c = self.activa()  # publicación ENCONTRADO de Ana: Luis es el dueño, Ana la halladora
        with self.captureOnCommitCallbacks(execute=True):
            e = self.subir(c, self.ana)
        self.refrescar(c, c.publicacion)
        self.assertEqual((c.estado, c.pin, c.publicacion.estado), (C.REVISION, "", P.EN_REVISION))
        self.assertEqual((e.estado, e.estado_previo), (Evidencia.Estado.PENDIENTE, C.ACTIVA))
        self.assertTrue(e.archivo.name.endswith(".webp"))
        destinatarios = sorted(m.to[0] for m in mail.outbox)
        self.assertIn("luis@uni.edu", destinatarios)  # la otra parte
        self.assertIn("admin@uni.edu", destinatarios)
        self.assertNotIn("ana@uni.edu", destinatarios)

    def test_desde_coordinacion_vencida_dentro_del_plazo(self):
        c = self.vencida()
        self.assertEqual(c.publicacion.estado, P.PUBLICADO)
        self.subir(c, self.luis)
        self.refrescar(c, c.publicacion)
        self.assertEqual((c.estado, c.publicacion.estado), (C.REVISION, P.EN_REVISION))

    def test_vencida_hace_mas_de_siete_dias_no_admite_evidencia(self):
        c = self.vencida()
        Coordinacion.objects.filter(pk=c.pk).update(cerrada=timezone.now() - timedelta(days=8))
        c.refresh_from_db()
        with self.assertRaises(ErrorCoordinacion):
            self.subir(c, self.luis)

    def test_vencida_no_admite_evidencia_si_hubo_otra_solicitud(self):
        c = self.vencida()
        otra = coord.solicitar(c.publicacion, self.eva, "Creo que es mío también")
        coord.cancelar(otra, self.eva)
        c.refresh_from_db()
        with self.assertRaises(ErrorCoordinacion):
            self.subir(c, self.luis)

    def test_terceros_no_suben_y_solo_una_pendiente(self):
        c = self.activa()
        with self.assertRaises(ErrorCoordinacion):
            self.subir(c, self.eva)
        self.subir(c, self.ana)
        c.refresh_from_db()
        with self.assertRaises(ErrorCoordinacion):
            self.subir(c, self.luis)

    def test_vista_subir_procesa_la_imagen(self):
        c = self.activa()
        self.client.force_login(self.luis)
        r = self.client.post(reverse("auditoria:subir", args=[c.pk]), {
            "comentario": "Recibí mi celular ayer en la cafetería",
            "archivo": SimpleUploadedFile("captura.png", imagen(), content_type="image/png"),
        })
        self.assertRedirects(r, c.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(Evidencia.objects.get().subida_por, self.luis)
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, "Evidencia de entrega")


class ResponderYDecidirTests(BaseAuditoria):
    def setUp(self):
        super().setUp()
        self.c = self.activa()
        self.e = self.subir(self.c, self.ana)

    def test_solo_la_otra_parte_responde(self):
        with self.assertRaises(ErrorCoordinacion):
            servicios.responder(self.e, self.ana, confirma=True)
        with self.assertRaises(ErrorCoordinacion):
            servicios.responder(self.e, self.eva, confirma=True)

    def test_objetar_exige_motivo_y_avisa(self):
        with self.assertRaises(ErrorCoordinacion):
            servicios.responder(self.e, self.luis, confirma=False, texto="no")
        with self.captureOnCommitCallbacks(execute=True):
            servicios.responder(self.e, self.luis, confirma=False, texto="Nunca recibí el celular")
        self.assertEqual(self.e.respuesta, Evidencia.Respuesta.OBJETA)
        self.assertIn("ana@uni.edu", [m.to[0] for m in mail.outbox])
        with self.assertRaises(ErrorCoordinacion):
            servicios.responder(self.e, self.luis, confirma=True)

    def test_no_se_aprueba_antes_del_plazo_sin_confirmacion(self):
        with self.assertRaises(ErrorCoordinacion):
            servicios.aprobar(self.e, self.admin)

    def test_confirmacion_permite_aprobar_y_cierra_como_verificado(self):
        servicios.responder(self.e, self.luis, confirma=True)
        servicios.aprobar(self.e, self.admin, "Todo en orden")
        self.refrescar(self.c, self.c.publicacion)
        self.assertEqual(self.e.estado, Evidencia.Estado.APROBADA)
        self.assertEqual((self.c.estado, self.c.publicacion.estado), (C.CERRADA, P.ENTREGADO_VERIFICADO))

    def test_aprobar_tras_el_plazo_aunque_haya_objecion(self):
        servicios.responder(self.e, self.luis, confirma=False, texto="No coincide la fecha")
        self.pasar_plazo(self.e)
        servicios.aprobar(self.e, self.admin)
        self.c.publicacion.refresh_from_db()
        self.assertEqual(self.c.publicacion.estado, P.ENTREGADO_VERIFICADO)

    def test_tras_el_plazo_ya_no_se_responde(self):
        self.pasar_plazo(self.e)
        with self.assertRaises(ErrorCoordinacion):
            servicios.responder(self.e, self.luis, confirma=True)

    def test_rechazar_devuelve_al_tablero(self):
        servicios.rechazar(self.e, self.admin, "La foto no muestra la entrega")
        self.refrescar(self.c, self.c.publicacion)
        self.assertEqual((self.c.estado, self.c.publicacion.estado), (C.CANCELADA, P.PUBLICADO))
        with self.assertRaises(ErrorCoordinacion):
            servicios.aprobar(self.e, self.admin)

    def test_rechazar_evidencia_de_vencida_la_deja_vencida(self):
        c = self.vencida()
        e = self.subir(c, self.luis)
        servicios.rechazar(e, self.admin)
        c.refresh_from_db()
        self.assertEqual(c.estado, C.VENCIDA)

    def test_la_otra_parte_la_ve_pendiente_en_su_menu(self):
        self.assertIn(self.c, Coordinacion.objects.por_atender(self.luis))
        self.assertNotIn(self.c, Coordinacion.objects.por_atender(self.ana))

    def test_archivo_solo_para_partes_y_administracion(self):
        url = reverse("auditoria:archivo", args=[self.e.pk])
        for quien, codigo in ((self.luis, 200), (self.admin, 200), (self.eva, 404)):
            self.client.force_login(quien)
            r = self.client.get(url)
            self.assertEqual(r.status_code, codigo)
            if codigo == 200:
                self.assertEqual(r["Content-Type"], "image/webp")
                r.close()

    def test_vistas_de_decision_para_el_admin(self):
        servicios.responder(self.e, self.luis, confirma=True)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("auditoria:evidencias")), self.c.publicacion.titulo)
        self.assertContains(self.client.get(reverse("auditoria:evidencia", args=[self.e.pk])), "Confirma la entrega".lower())
        r = self.client.post(reverse("auditoria:aprobar", args=[self.e.pk]), {"motivo": "ok"},
                             HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["ok"], True)

    def test_retencion_borra_el_archivo(self):
        servicios.rechazar(self.e, self.admin)
        ruta = self.e.archivo.path
        Evidencia.objects.filter(pk=self.e.pk).update(decidida_en=timezone.now() - timedelta(days=181))
        self.assertEqual(servicios.limpiar_evidencias(), 1)
        self.e.refresh_from_db()
        self.assertEqual(self.e.archivo.name, "")
        import os
        self.assertFalse(os.path.exists(ruta))


class DesbloqueosTests(BaseAuditoria):
    def bloquear(self):
        c = self.activa()
        for _ in range(3):
            coord.validar_pin(c, self.ana, "0000" if c.pin != "0000" else "1111")
        c.refresh_from_db()
        return c

    def test_paginas_solo_para_administradores(self):
        nombres = ["evidencias", "desbloqueos", "bitacora", "estadisticas"]
        self.client.force_login(self.luis)
        for nombre in nombres:
            self.assertEqual(self.client.get(reverse(f"auditoria:{nombre}")).status_code, 403)
        self.client.force_login(self.admin)
        for nombre in nombres:
            self.assertEqual(self.client.get(reverse(f"auditoria:{nombre}")).status_code, 200)

    def test_reactivar_desde_el_panel(self):
        c = self.bloquear()
        self.assertEqual(c.publicacion.estado, P.BLOQUEADO)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("auditoria:desbloqueos")), c.publicacion.titulo)
        self.client.post(reverse("auditoria:reactivar", args=[c.pk]))
        self.refrescar(c, c.publicacion)
        self.assertEqual((c.estado, c.publicacion.estado, c.intentos_pin), (C.ACTIVA, P.EN_COORDINACION, 0))

    def test_desbloquear_usuario_reinicia_el_conteo(self):
        self.ana.bloqueado_hasta = timezone.now() + timedelta(hours=20)
        self.ana.save()
        c1 = self.activa()
        for _ in range(2):
            coord.IntentoPin.objects.create(coordinacion=c1, usuario=self.ana, correcto=False)
        self.client.force_login(self.admin)
        self.client.post(reverse("auditoria:desbloquear_usuario", args=[self.ana.pk]))
        self.ana.refresh_from_db()
        self.assertFalse(coord.usuario_bloqueado(self.ana))
        # Un fallo nuevo no vuelve a bloquear: los anteriores ya no cuentan.
        coord.validar_pin(c1, self.ana, "0000" if c1.pin != "0000" else "1111")
        self.ana.refresh_from_db()
        self.assertFalse(coord.usuario_bloqueado(self.ana))

    def test_bitacora_filtra_por_texto(self):
        self.publicar(titulo="Mochila roja")
        self.publicar(titulo="Paraguas")
        from publicaciones.models import RegistroEstado
        for p in Publicacion.objects.all():
            RegistroEstado.objects.create(publicacion=p, nuevo=p.estado, nota="Publicación creada")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("auditoria:bitacora"), {"q": "mochila"})
        self.assertContains(r, "Mochila roja")
        self.assertNotContains(r, "Paraguas")


class CoincidenciasTests(BaseAuditoria):
    def test_cruza_tipo_opuesto_categoria_y_fechas(self):
        hoy = timezone.localdate()
        perdido = self.publicar(autor=self.luis, tipo="PERDIDO", titulo="Celular Samsung negro", bloque="B")
        mismo_bloque = self.publicar(titulo="Celular negro", bloque="B", fecha_suceso=hoy)
        otro_bloque = self.publicar(autor=self.eva, titulo="Teléfono", bloque="F", fecha_suceso=hoy)
        self.publicar(titulo="Celular", fecha_suceso=hoy - timedelta(days=40))  # fuera del rango
        self.publicar(titulo="Celular", categoria=Categoria.objects.exclude(pk=self.cat.pk).first())
        self.publicar(autor=self.luis, titulo="Celular propio")  # del mismo autor
        resultado = posibles_coincidencias(perdido)
        self.assertEqual(resultado, [mismo_bloque, otro_bloque])
        self.assertIn("bloque B", resultado[0].motivos)

    def test_detalle_las_muestra_solo_al_autor(self):
        perdido = self.publicar(autor=self.luis, tipo="PERDIDO", titulo="Celular")
        self.publicar(titulo="Celular negro")
        self.client.force_login(self.luis)
        self.assertContains(self.client.get(perdido.get_absolute_url()), "Posibles coincidencias")
        self.client.force_login(self.eva)
        self.assertNotContains(self.client.get(perdido.get_absolute_url()), "Posibles coincidencias")


class EstadisticasTests(BaseAuditoria):
    def test_metricas_por_facultad_categoria_y_tasa(self):
        fi = Facultad.objects.create(nombre="Ingeniería", sigla="FI")
        self.publicar(tipo="PERDIDO", facultad=fi)
        self.publicar(facultad=fi)
        c = self.activa()
        coord.validar_pin(c, self.ana, Coordinacion.objects.get(pk=c.pk).pin)
        d = estadisticas.calcular()
        self.assertEqual((d["total"], d["perdidos"], d["devueltos"], d["tasa"]), (3, 1, 1, 33))
        self.assertEqual(d["facultades"][0]["etiqueta"], "FI")
        self.assertEqual(d["categorias"][0]["total"], 3)
        self.assertEqual(sum(d["serie"]["perdidos"]) + sum(d["serie"]["encontrados"]), 3)
        self.assertIsNotNone(d["mediana_dias"])

    def test_filtro_por_periodo(self):
        self.publicar()
        periodo = PeriodoAcademico.objects.create(nombre="2020-I", inicio=date(2020, 3, 1), fin=date(2020, 7, 31))
        self.assertEqual(estadisticas.calcular(periodo)["total"], 0)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("auditoria:estadisticas"), {"periodo": periodo.pk})
        self.assertContains(r, "No hay publicaciones en este periodo")
