"""Datos de demostración para desarrollo. No usar en producción."""

import os
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from auditoria.models import PeriodoAcademico

from publicaciones.models import Categoria, Publicacion, PuntoCustodia, RegistroEstado
from usuarios.models import Facultad, Postulante, Usuario

FACULTADES = [
    ("Facultad de Ingeniería", "FI"),
    ("Facultad de Ciencias de la Salud", "FCS"),
    ("Facultad de Ciencias Económicas", "FCE"),
    ("Facultad de Derecho", "FD"),
    ("Facultad de Educación", "FE"),
]

PUNTOS = [
    ("Vigilancia — Puerta principal", "Puerta 1", "Lun-Sáb 7:00-21:00"),
    ("Secretaría del Bloque C", "C", "Lun-Vie 8:00-17:00"),
]


class Command(BaseCommand):
    help = "Carga facultades, puntos de custodia, postulantes, usuarios y publicaciones de demostración."

    def add_arguments(self, parser):
        parser.add_argument(
            "--en-produccion", action="store_true",
            help="Permite cargar la demostración con DEBUG=False (sitio de muestra para el portafolio).",
        )

    def handle(self, *args, **opciones):
        if not settings.DEBUG and not opciones["en_produccion"]:
            raise CommandError("Solo disponible con DEBUG=True. En un sitio de muestra usa --en-produccion.")
        # La contraseña de las cuentas de demostración vive en tu .env, no en el repositorio.
        clave_demo = os.environ.get("CLAVE_DEMO")
        if not clave_demo:
            raise CommandError("Define CLAVE_DEMO en tu archivo .env con la contraseña que quieras para las cuentas de demostración.")

        for nombre, sigla in FACULTADES:
            Facultad.objects.get_or_create(nombre=nombre, defaults={"sigla": sigla})
        for nombre, bloque, horario in PUNTOS:
            PuntoCustodia.objects.get_or_create(nombre=nombre, defaults={"bloque": bloque, "horario": horario})
        for i in range(1, 6):
            Postulante.objects.get_or_create(codigo=f"PRE2026{i:03d}", defaults={"nombres": f"Postulante {i}", "ciclo": "2026-II"})
        for nombre, inicio, fin in [("2026-I", (2026, 3, 23), (2026, 7, 25)), ("2026-II", (2026, 8, 17), (2026, 12, 19))]:
            PeriodoAcademico.objects.get_or_create(nombre=nombre, defaults={"inicio": date(*inicio), "fin": date(*fin)})

        dominio = settings.OBJPER["DOMINIOS_INSTITUCIONALES"][0]
        ing = Facultad.objects.get(sigla="FI")
        salud = Facultad.objects.get(sigla="FCS")

        def usuario(email, nombres, apellidos, **extra):
            u, creado = Usuario.objects.get_or_create(email=email, defaults={
                "first_name": nombres, "last_name": apellidos, "is_active": True,
                "email_verificado": True, "acepto_consentimiento": timezone.now(), **extra,
            })
            if creado:
                u.set_password(clave_demo)
                u.save()
            return u

        admin = usuario(f"admin@{dominio}", "Admin", "Demo", rol=Usuario.Rol.ADMIN, is_staff=True, is_superuser=True)
        ana = usuario(f"ana.torres@{dominio}", "Ana", "Torres", facultad=ing, telefono="987654321")
        luis = usuario(f"luis.quispe@{dominio}", "Luis", "Quispe", facultad=salud, telefono="912345678")

        if Publicacion.objects.exists():
            self.stdout.write("Ya hay publicaciones; no se crean ejemplos nuevos.")
        else:
            cat = {c.nombre: c for c in Categoria.objects.all()}
            hoy = timezone.localdate()
            ejemplos = [
                (ana, "PERDIDO", "Electrónicos", "Audífonos inalámbricos blancos",
                 "Estuche blanco con un pequeño rayón en la tapa.", "", ing, "B", "B-204", "", 1, None),
                (luis, "ENCONTRADO", "Calculadoras", "Calculadora científica",
                 "Calculadora científica negra, con tapa.", "Tiene iniciales grabadas en la parte trasera",
                 ing, "C", "C-101", "Después del examen de admisión", 0, "Secretaría del Bloque C"),
                (ana, "ENCONTRADO", "Mochilas y bolsos", "Mochila azul",
                 "Mochila azul de dos compartimentos, encontrada en la cafetería.",
                 "Dentro hay un cuaderno de Anatomía con stickers", salud, "", "", "Cafetería central", 2, None),
                (luis, "PERDIDO", "Documentos", "DNI",
                 "Perdí mi DNI cerca de la biblioteca.", "", salud, "", "", "Biblioteca central, 2.º piso", 3, None),
                (luis, "PERDIDO", "Llaves", "Llavero con 3 llaves",
                 "Llavero de cuero marrón con tres llaves.", "", None, "A", "", "Estacionamiento", 4, None),
            ]
            for autor, tipo, c, titulo, desc, rasgo, fac, bloque, aula, ref, dias, punto in ejemplos:
                p = Publicacion.objects.create(
                    autor=autor, tipo=tipo, categoria=cat[c], titulo=titulo, descripcion=desc,
                    rasgo_verificador=rasgo, facultad=fac, bloque=bloque, aula=aula, lugar_referencia=ref,
                    fecha_suceso=hoy - timedelta(days=dias),
                    punto_custodia=PuntoCustodia.objects.filter(nombre=punto).first() if punto else None,
                )
                RegistroEstado.objects.create(publicacion=p, nuevo=p.estado, actor=autor, nota="Publicación creada")

        self.stdout.write(self.style.SUCCESS(
            f"Demo lista. Cuentas: {admin.email}, {ana.email}, {luis.email} (contraseña: CLAVE_DEMO de tu .env). "
            "Códigos de postulante libres: PRE2026001…PRE2026005."
        ))
