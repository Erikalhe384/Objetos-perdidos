"""Llena las bases del interruptor de datos de prueba (solo desarrollo).

- peor:  valores extremos pero realistas, todos los estados y 1.284 objetos perdidos.
- vacio: ninguna publicación ni coordinación.
- uno:   exactamente un elemento en cada lista y cada contador en 1.

Cada base recibe los mismos usuarios, facultades y puntos de custodia que la base normal
(con los mismos id), para que la sesión iniciada siga valiendo al cambiar de conjunto.
"""
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from coordinaciones.models import Coordinacion
from publicaciones.models import Categoria, Publicacion, PuntoCustodia
from usuarios.models import Facultad, Usuario

ALIAS = ("peor", "vacio", "uno")


class Command(BaseCommand):
    help = "Crea las bases peor / vacio / uno para el interruptor de datos de prueba."

    def handle(self, *args, **opciones):
        if not getattr(settings, "DATOS_PRUEBA", False):
            raise CommandError("Solo disponible en desarrollo (DEBUG con SQLite).")
        for alias in ALIAS:
            ruta = Path(settings.DATABASES[alias]["NAME"])
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.unlink(missing_ok=True)
            call_command("migrate", database=alias, verbosity=0)
            self._copiar_base(alias)
            getattr(self, f"_llenar_{alias}")(alias)
            self.stdout.write(f"{alias}: {Publicacion.objects.using(alias).count()} publicaciones")
        self.stdout.write(self.style.SUCCESS("Listo. Cambia de conjunto con ?datos=peor|vacio|uno|demo."))

    # ------------------------------------------------------------------

    def _copiar_base(self, alias):
        for modelo in (Facultad, Categoria, Usuario, PuntoCustodia):
            for obj in modelo.objects.using("default").all():
                obj.save(using=alias, force_insert=True)
        relacion = PuntoCustodia.custodios.through
        relacion.objects.using(alias).bulk_create(relacion.objects.using("default").all())

    def _admin(self, alias):
        return Usuario.objects.using(alias).filter(is_superuser=True).order_by("pk").first()

    def _usuario(self, alias, email, nombres, apellidos, **extra):
        u = Usuario(email=email, first_name=nombres, last_name=apellidos, is_active=True,
                    email_verificado=True, acepto_consentimiento=timezone.now(), **extra)
        u.set_unusable_password()
        u.save(using=alias)
        return u

    def _publicar(self, alias, creado=None, **datos):
        datos.setdefault("fecha_suceso", timezone.localdate() - timedelta(days=1))
        p = Publicacion(**datos)
        p.save(using=alias)
        if creado:
            Publicacion.objects.using(alias).filter(pk=p.pk).update(creado=creado)
        return p

    def _imagen(self, nombre, ancho, alto):
        """Foto de prueba con proporciones extremas (panorámica o captura vertical)."""
        from PIL import Image, ImageDraw

        ruta = Path(settings.MEDIA_ROOT) / "datos_prueba" / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        img = Image.new("RGB", (ancho, alto), (96, 120, 150))
        ImageDraw.Draw(img).rectangle([ancho // 10, alto // 10, ancho * 9 // 10, alto * 9 // 10], outline=(240, 240, 240), width=8)
        img.save(ruta, "JPEG", quality=70)
        return f"datos_prueba/{nombre}"

    # ------------------------------------------------------------------

    def _llenar_vacio(self, alias):
        pass

    def _llenar_uno(self, alias):
        admin = self._admin(alias)
        otro = Usuario.objects.using(alias).exclude(pk=admin.pk).order_by("pk").first()
        cat = Categoria.objects.using(alias).order_by("pk")
        perdido = self._publicar(alias, autor=admin, tipo="PERDIDO", categoria=cat[0], titulo="Tomatodo celeste",
                                 descripcion="Tomatodo celeste con stickers.", bloque="A")
        encontrado = self._publicar(alias, autor=otro, tipo="ENCONTRADO", categoria=cat[1], titulo="Tomatodo celeste",
                                    descripcion="Encontré un tomatodo celeste en el patio.", bloque="A",
                                    rasgo_verificador="Tiene un sticker de un gato")
        Publicacion.objects.using(alias).filter(pk=encontrado.pk).update(estado="EN_COORDINACION")
        Coordinacion(publicacion=encontrado, solicitante=admin, dueno=admin, hallador=otro,
                     mensaje="Creo que es mío: tiene un sticker de gato.", estado="ACTIVA",
                     pin="4821", aceptada=timezone.now()).save(using=alias)
        del perdido

    def _llenar_peor(self, alias):
        admin = self._admin(alias)
        dominio = settings.OBJPER["DOMINIOS_INSTITUCIONALES"][0]
        ahora = timezone.now()

        aleksandra = self._usuario(alias, f"aleksandra.wisniewska-kowalczyk@{dominio}", "Aleksandra", "Wiśniewska-Kowalczyk")
        maria = self._usuario(alias, f"maria.huamani.quispecondori+objetos@{dominio}",
                              "María de los Ángeles", "Huamaní Quispe-Condori")
        jo = self._usuario(alias, f"jo@{dominio}", "Jo", "Li")
        han = self._usuario(alias, f"dang.thi.ngoc.han@{dominio}", "Đặng Thị Ngọc", "Hân")
        christopher = self._usuario(alias, f"christopher.montgomery@{dominio}",
                                    "Christopher Alexander", "Montgomery Fitzgerald III")

        fac = Facultad(nombre="Facultad de Ingeniería de Producción y Servicios — Escuela de Ingeniería Electrónica",
                       sigla="FIPS-EIE")
        fac.save(using=alias)
        cat_larga = Categoria(nombre="Útiles de escritorio, cuadernos y material de laboratorio",
                              icono="bi-icono-que-no-existe")
        cat_larga.save(using=alias)
        punto = PuntoCustodia(nombre="Oficina de Bienestar Universitario y Servicio Social — Pabellón Administrativo, 3.er piso",
                              bloque="Pabellón Administrativo", horario="Lun-Vie 8:00-13:00 y 15:00-18:00; sáb 9:00-12:00 (excepto feriados)")
        punto.save(using=alias)
        cat = {c.nombre: c for c in Categoria.objects.using(alias).all()}
        docs = cat.get("Documentos") or cat_larga
        elec = cat.get("Electrónicos") or cat_larga

        panoramica = self._imagen("panoramica.jpg", 2400, 360)
        vertical = self._imagen("vertical.jpg", 360, 2400)

        # Relleno: 1.280 avisos antiguos con títulos que se repiten, como en la realidad.
        comunes = ["Tomatodo", "Paraguas negro", "Casaca", "Cargador de celular", "USB", "Carnet universitario",
                   "Lentes", "Audífonos", "Calculadora", "Cuaderno"]
        categorias = list(Categoria.objects.using(alias).all())
        hace_un_mes = ahora - timedelta(days=30)
        relleno = [Publicacion(
            autor=(aleksandra, maria, jo, han)[i % 4], tipo="PERDIDO" if i % 5 else "ENCONTRADO",
            categoria=categorias[i % len(categorias)], titulo=comunes[i % len(comunes)],
            descripcion="Aviso de relleno para probar listas largas.", bloque="ABCDEFG"[i % 7],
            fecha_suceso=timezone.localdate() - timedelta(days=30), expira_en=ahora + timedelta(days=30),
        ) for i in range(1280)]
        Publicacion.objects.using(alias).bulk_create(relleno, batch_size=500)
        Publicacion.objects.using(alias).filter(descripcion__startswith="Aviso de relleno").update(creado=hace_un_mes)

        # Primeras tarjetas del tablero: cada una rompe algo distinto.
        self._publicar(
            alias, creado=ahora, autor=aleksandra, tipo="PERDIDO", categoria=cat_larga,
            titulo="Casaca impermeable azul marino con capucha desmontable y logo bordado de la promoción 2026",
            descripcion=("Se me cayó saliendo del laboratorio. Es una casaca impermeable azul marino talla M, "
                         "con capucha desmontable.\n\nEn el bolsillo interno había un llavero y un recibo de la "
                         "biblioteca. Por favor escríbeme si la ves: "
                         "https://example.com/objetos/perdidos/2026/casaca-impermeable-azul-marino-promocion?origen=whatsapp\n\n"
                         + "Tiene el cierre un poco dañado y una mancha de pintura en la manga izquierda. " * 8),
            facultad=fac, bloque="Pabellón de Ciencias Básicas y Laboratorios de Investigación",
            aula="Laboratorio de Química Orgánica II", imagen=panoramica,
            lugar_referencia="Entre el laboratorio de Química Orgánica II y la escalera de emergencia del ala norte, "
                             "cerca del dispensador de agua y del mural de la promoción",
        )
        self._publicar(alias, creado=ahora - timedelta(seconds=5), autor=jo, tipo="PERDIDO", categoria=docs,
                       titulo="DNI", descripcion="DNI", imagen=vertical)
        self._publicar(
            alias, creado=ahora - timedelta(minutes=1), autor=han, tipo="ENCONTRADO", categoria=elec,
            titulo="Audífonos JBL Tune 520BT de Đặng Thị Ngọc Hân",
            descripcion="Encontrados en la cafetería.", imagen="publicaciones/2026/11/foto-que-ya-no-existe.jpg",
            punto_custodia=punto, rasgo_verificador="Tienen un nombre grabado en la diadema",
            lugar_referencia="Cafetería",
        )
        self._publicar(
            alias, creado=ahora - timedelta(minutes=2), autor=christopher, tipo="ENCONTRADO", categoria=cat_larga,
            titulo="Carnet universitario de bartholomew.fitzgerald@northwind-industries-holdings.example.com",
            descripcion="Encontrado junto a la fotocopiadora. Correo impreso en el reverso: "
                        "bartholomew.fitzgerald@northwind-industries-holdings.example.com",
            bloque="C", aula="C-101", rasgo_verificador="Foto con lentes",
        )
        self._publicar(alias, creado=ahora - timedelta(minutes=3), autor=maria, tipo="PERDIDO", categoria=docs,
                       titulo="Benachrichtigungseinstellungen-Handbuch (manual de intercambio)",
                       descripcion="<b>Manual</b> &amp; apuntes **importantes** — no es HTML.", bloque="B")

        # Publicaciones del administrador en todos los estados que se ven en «Tus publicaciones».
        estados = ["PUBLICADO", "EN_COORDINACION", "EN_COORDINACION", "BLOQUEADO", "EN_REVISION", "SIN_RECLAMAR"]
        propias = []
        for i, estado in enumerate(estados):
            p = self._publicar(
                alias, creado=ahora - timedelta(days=[0, 1, 2, 40, 300, 1100][i]), autor=admin,
                tipo="ENCONTRADO" if i % 2 else "PERDIDO", categoria=cat_larga,
                titulo=["Laptop Lenovo ThinkPad E14 Gen 5 con funda gris y cargador USB-C de 65 W",
                        "Tomatodo", "Calculadora Casio fx-991LA CW ClassWiz con tapa rota",
                        "Mochila", "Lentes de medida con montura de carey en estuche verde",
                        "Cuaderno"][i],
                descripcion="Aviso del administrador para probar estados.", bloque="D",
            )
            Publicacion.objects.using(alias).filter(pk=p.pk).update(estado=estado)
            propias.append(p)

        # Coordinaciones que esperan al administrador, con nombres largos.
        Coordinacion(publicacion=propias[1], solicitante=christopher, dueno=christopher, hallador=admin,
                     mensaje="Es mío, tiene una calcomanía de la promoción.", estado="SOLICITADA").save(using=alias)
        Coordinacion(publicacion=propias[2], solicitante=maria, dueno=maria, hallador=admin,
                     mensaje="Creo que es mía.", estado="ACTIVA", pin="0007",
                     aceptada=ahora - timedelta(hours=3)).save(using=alias)
        # Bloqueos pendientes para la administración.
        for autor in (admin, aleksandra):
            p = self._publicar(alias, autor=autor, tipo="ENCONTRADO", categoria=elec, titulo="Celular bloqueado",
                               descripcion="Para probar desbloqueos.", bloque="E")
            Publicacion.objects.using(alias).filter(pk=p.pk).update(estado="BLOQUEADO")
            Coordinacion(publicacion=p, solicitante=jo, dueno=jo, hallador=autor, mensaje="Es mío.",
                         estado="BLOQUEADA", intentos_pin=3).save(using=alias)
