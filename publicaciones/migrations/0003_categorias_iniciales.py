from django.db import migrations

CATEGORIAS = [
    # (nombre, icono de Bootstrap Icons, es_documento)
    ("Electrónicos", "bi-phone", False),
    ("Documentos", "bi-person-vcard", True),
    ("Llaves", "bi-key", False),
    ("Billeteras y monederos", "bi-wallet2", False),
    ("Mochilas y bolsos", "bi-backpack", False),
    ("Ropa y accesorios", "bi-handbag", False),
    ("Útiles y libros", "bi-book", False),
    ("Calculadoras", "bi-calculator", False),
    ("Botellas y táperes", "bi-cup-straw", False),
    ("Lentes", "bi-eyeglasses", False),
    ("Otros", "bi-box", False),
]


def crear(apps, schema_editor):
    Categoria = apps.get_model("publicaciones", "Categoria")
    for orden, (nombre, icono, es_documento) in enumerate(CATEGORIAS):
        Categoria.objects.get_or_create(
            nombre=nombre, defaults={"icono": icono, "es_documento": es_documento, "orden": orden}
        )


def borrar(apps, schema_editor):
    apps.get_model("publicaciones", "Categoria").objects.filter(nombre__in=[c[0] for c in CATEGORIAS]).delete()


class Migration(migrations.Migration):
    dependencies = [("publicaciones", "0002_initial")]
    operations = [migrations.RunPython(crear, borrar)]
