import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from usuarios.models import Usuario

from .models import Categoria, Publicacion, RegistroEstado

MEDIA_TMP = tempfile.mkdtemp()


def jpeg_con_exif(ancho=3000, alto=2000):
    img = Image.new("RGB", (ancho, alto), (200, 30, 30))
    exif = Image.Exif()
    exif[0x010F] = "CamaraFalsa"  # Make
    exif[0x0112] = 6  # Orientation: rotar 90°
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return SimpleUploadedFile("foto.jpg", buf.getvalue(), content_type="image/jpeg")


def usuario(email):
    return Usuario.objects.create_user(email, "Clave.Segura.2026", first_name="X", last_name="Y",
                                       is_active=True, email_verificado=True)


@override_settings(MEDIA_ROOT=MEDIA_TMP)
class PublicacionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TMP, ignore_errors=True)

    def setUp(self):
        self.ana = usuario("ana@uni.edu")
        self.luis = usuario("luis@uni.edu")
        self.cat = Categoria.objects.get(nombre="Electrónicos")

    def datos(self, **extra):
        base = {"categoria": self.cat.pk, "titulo": "Celular", "descripcion": "Celular negro",
                "fecha_suceso": timezone.localdate().isoformat(), "bloque": "B"}
        base.update(extra)
        return base

    def crear(self, autor=None, **extra):
        defaults = dict(tipo="ENCONTRADO", categoria=self.cat, titulo="Celular", descripcion="Negro",
                        rasgo_verificador="funda con gato", fecha_suceso=timezone.localdate(), bloque="B")
        defaults.update(extra)
        return Publicacion.objects.create(autor=autor or self.ana, **defaults)

    # --- Acceso ------------------------------------------------------------

    def test_tablero_requiere_sesion(self):
        r = self.client.get(reverse("publicaciones:tablero"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("usuarios:login"), r.url)

    # --- Crear -------------------------------------------------------------

    def test_crear_perdido(self):
        self.client.force_login(self.ana)
        r = self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos())
        p = Publicacion.objects.get()
        self.assertRedirects(r, p.get_absolute_url())
        self.assertEqual((p.tipo, p.estado, p.autor), ("PERDIDO", "PUBLICADO", self.ana))
        self.assertEqual(p.rasgo_verificador, "")
        self.assertGreater(p.expira_en, timezone.now() + timedelta(days=29))
        self.assertEqual(RegistroEstado.objects.filter(publicacion=p).count(), 1)

    def test_encontrado_exige_rasgo_y_no_puede_estar_en_descripcion(self):
        self.client.force_login(self.ana)
        url = reverse("publicaciones:crear", args=["encontrado"])
        self.assertContains(self.client.post(url, self.datos()), "obligatorio")
        r = self.client.post(url, self.datos(descripcion="Celular con funda de gato azul",
                                             rasgo_verificador="funda de gato"))
        self.assertContains(r, "no puede aparecer en la descripción")
        self.assertFalse(Publicacion.objects.exists())

    def test_fecha_futura_rechazada(self):
        self.client.force_login(self.ana)
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        r = self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos(fecha_suceso=manana))
        self.assertContains(r, "no puede ser futura")

    def test_requiere_bloque_o_referencia(self):
        self.client.force_login(self.ana)
        r = self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos(bloque=""))
        self.assertContains(r, "al menos el bloque")

    def test_tipo_invalido_404(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(reverse("publicaciones:crear", args=["otro"])).status_code, 404)

    # --- Imágenes ----------------------------------------------------------

    def test_imagen_se_convierte_a_webp_reducida_y_sin_exif(self):
        self.client.force_login(self.ana)
        self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos(imagen=jpeg_con_exif()))
        p = Publicacion.objects.get()
        self.assertTrue(p.imagen.name.endswith(".webp"))
        self.assertLessEqual(p.imagen.size, 2 * 1024 * 1024)
        with Image.open(p.imagen.path) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertLessEqual(max(img.size), 1600)
            # La orientación EXIF (90°) se aplicó: ahora es vertical.
            self.assertGreater(img.height, img.width)
            self.assertEqual(len(img.getexif()), 0)
            self.assertNotIn("exif", img.info)

    def test_archivo_que_no_es_imagen(self):
        self.client.force_login(self.ana)
        falso = SimpleUploadedFile("x.jpg", b"no soy una imagen", content_type="image/jpeg")
        r = self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos(imagen=falso))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Publicacion.objects.exists())

    # --- Privacidad --------------------------------------------------------

    def test_rasgo_verificador_solo_lo_ve_el_autor(self):
        p = self.crear()
        self.client.force_login(self.luis)
        self.assertNotContains(self.client.get(p.get_absolute_url()), "funda con gato")
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(p.get_absolute_url()), "funda con gato")

    def test_publicacion_cerrada_no_visible_para_otros(self):
        p = self.crear(estado=Publicacion.Estado.CERRADO_POR_AUTOR)
        self.client.force_login(self.luis)
        self.assertEqual(self.client.get(p.get_absolute_url()).status_code, 404)

    # --- Editar ------------------------------------------------------------

    def test_solo_el_autor_edita(self):
        p = self.crear()
        self.client.force_login(self.luis)
        self.client.post(reverse("publicaciones:editar", args=[p.pk]),
                         self.datos(titulo="Hackeado", rasgo_verificador="x"))
        p.refresh_from_db()
        self.assertEqual(p.titulo, "Celular")

    def test_autor_edita_y_reemplazo_de_imagen_borra_la_anterior(self):
        self.client.force_login(self.ana)
        self.client.post(reverse("publicaciones:crear", args=["perdido"]), self.datos(imagen=jpeg_con_exif(400, 300)))
        p = Publicacion.objects.get()
        anterior = p.imagen.name
        self.client.post(reverse("publicaciones:editar", args=[p.pk]),
                         self.datos(titulo="Celular Samsung", imagen=jpeg_con_exif(300, 200)))
        p.refresh_from_db()
        self.assertEqual(p.titulo, "Celular Samsung")
        self.assertNotEqual(p.imagen.name, anterior)
        self.assertFalse(p.imagen.storage.exists(anterior))

    def test_no_se_edita_si_no_esta_publicado(self):
        p = self.crear(estado=Publicacion.Estado.EN_COORDINACION)
        self.client.force_login(self.ana)
        r = self.client.get(reverse("publicaciones:editar", args=[p.pk]))
        self.assertRedirects(r, p.get_absolute_url())

    # --- Transiciones ------------------------------------------------------

    def test_cerrar_por_json(self):
        p = self.crear()
        self.client.force_login(self.ana)
        r = self.client.post(reverse("publicaciones:cerrar", args=[p.pk]), HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["estado"], "CERRADO_POR_AUTOR")
        self.assertTrue(RegistroEstado.objects.filter(publicacion=p, nuevo="CERRADO_POR_AUTOR", actor=self.ana).exists())

    def test_no_se_cierra_en_coordinacion(self):
        p = self.crear(estado=Publicacion.Estado.EN_COORDINACION)
        self.client.force_login(self.ana)
        r = self.client.post(reverse("publicaciones:cerrar", args=[p.pk]), HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 409)
        p.refresh_from_db()
        self.assertEqual(p.estado, "EN_COORDINACION")

    def test_otro_usuario_no_puede_cerrar(self):
        p = self.crear()
        self.client.force_login(self.luis)
        self.assertEqual(self.client.post(reverse("publicaciones:cerrar", args=[p.pk])).status_code, 404)

    def test_transicion_condicional_solo_aplica_una_vez(self):
        p = self.crear()
        copia = Publicacion.objects.get(pk=p.pk)
        self.assertTrue(p.cerrar_por_autor(self.ana))
        # La copia "vieja" cree que sigue PUBLICADO, pero la BD ya cambió.
        self.assertFalse(copia.transicionar("EN_COORDINACION", desde=["PUBLICADO"]))
        self.assertEqual(copia.estado, "CERRADO_POR_AUTOR")

    def test_vencimiento_y_republicar(self):
        p = self.crear()
        Publicacion.objects.filter(pk=p.pk).update(expira_en=timezone.now() - timedelta(minutes=1))
        call_command("procesar_vencimientos", stdout=io.StringIO())
        p.refresh_from_db()
        self.assertEqual(p.estado, "SIN_RECLAMAR")
        self.client.force_login(self.ana)
        self.client.post(reverse("publicaciones:republicar", args=[p.pk]))
        p.refresh_from_db()
        self.assertEqual(p.estado, "PUBLICADO")
        self.assertGreater(p.expira_en, timezone.now() + timedelta(days=29))

    # --- Tablero -----------------------------------------------------------

    def test_filtros(self):
        llaves = Categoria.objects.get(nombre="Llaves")
        self.crear(titulo="Celular azul")
        self.crear(tipo="PERDIDO", titulo="Llavero", categoria=llaves, rasgo_verificador="")
        self.crear(titulo="Oculto", estado=Publicacion.Estado.CERRADO_POR_AUTOR)
        self.client.force_login(self.luis)
        url = reverse("publicaciones:tablero")

        r = self.client.get(url)
        self.assertContains(r, "Celular azul")
        self.assertContains(r, "Llavero")
        self.assertNotContains(r, "Oculto")

        r = self.client.get(url, {"tipo": "PERDIDO"})
        self.assertNotContains(r, "Celular azul")
        r = self.client.get(url, {"categoria": llaves.pk})
        self.assertContains(r, "Llavero")
        self.assertNotContains(r, "Celular azul")
        r = self.client.get(url, {"q": "azul"})
        self.assertContains(r, "Celular azul")
        self.assertNotContains(r, "Llavero")

    def test_inicio_anonimo_no_muestra_publicaciones(self):
        self.crear(titulo="Secreto")
        r = self.client.get(reverse("inicio"))
        self.assertNotContains(r, "Secreto")

    def test_foto_borrada_se_muestra_como_sin_foto(self):
        p = self.crear(imagen="publicaciones/no-existe.jpg")
        self.assertIsNone(p.foto)
        self.client.force_login(self.luis)
        r = self.client.get(p.get_absolute_url())
        self.assertNotContains(r, "no-existe.jpg")
        self.assertContains(r, "icono-categoria")

    def test_tablero_vacio_ofrece_publicar(self):
        self.client.force_login(self.luis)
        r = self.client.get(reverse("publicaciones:tablero"))
        self.assertContains(r, "Aún no hay publicaciones")
        self.assertContains(r, "btn-perdido")
