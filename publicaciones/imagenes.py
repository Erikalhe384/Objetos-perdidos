"""Optimización de imágenes subidas: orientación, tamaño, WEBP ≤ 2 MB y sin EXIF."""

import io

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

# Rechaza imágenes absurdamente grandes (bombas de descompresión).
MAX_PIXELES = 40_000_000


def procesar_imagen(archivo) -> ContentFile:
    cfg = settings.OBJPER
    if archivo.size > cfg["IMAGEN_SUBIDA_MAX_BYTES"]:
        mb = cfg["IMAGEN_SUBIDA_MAX_BYTES"] // (1024 * 1024)
        raise ValidationError(f"La imagen pesa más de {mb} MB.")

    try:
        archivo.seek(0)
        imagen = Image.open(archivo)
        if imagen.width * imagen.height > MAX_PIXELES:
            raise ValidationError("La imagen tiene una resolución demasiado grande.")
        imagen.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError("El archivo no es una imagen válida.")

    # Aplica la rotación indicada por EXIF antes de descartar los metadatos.
    imagen = ImageOps.exif_transpose(imagen)
    if imagen.mode in ("RGBA", "LA", "P"):
        imagen = imagen.convert("RGBA")
        fondo = Image.new("RGB", imagen.size, (255, 255, 255))
        fondo.paste(imagen, mask=imagen.getchannel("A"))
        imagen = fondo
    else:
        imagen = imagen.convert("RGB")

    lado = cfg["IMAGEN_LADO_MAX_PX"]
    imagen.thumbnail((lado, lado), Image.Resampling.LANCZOS)

    # Al crear una imagen nueva y no pasar `exif=`, el archivo final no lleva metadatos.
    limpia = Image.new("RGB", imagen.size)
    limpia.paste(imagen)

    for calidad in (82, 72, 62, 50, 40):
        salida = io.BytesIO()
        limpia.save(salida, format="WEBP", quality=calidad, method=4)
        if salida.tell() <= cfg["IMAGEN_MAX_BYTES"]:
            break
    else:
        limpia.thumbnail((lado // 2, lado // 2), Image.Resampling.LANCZOS)
        salida = io.BytesIO()
        limpia.save(salida, format="WEBP", quality=60, method=4)

    return ContentFile(salida.getvalue(), name="imagen.webp")
