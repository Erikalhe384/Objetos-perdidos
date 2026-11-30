from django import forms

from publicaciones.models import Publicacion


class SolicitudForm(forms.Form):
    mensaje = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=600, min_length=10)

    def __init__(self, *args, publicacion, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["mensaje"]
        if publicacion.tipo == Publicacion.Tipo.PERDIDO:
            campo.label = "¿Dónde y cuándo lo encontraste?"
            campo.help_text = "Ayuda al dueño a reconocer que es su objeto. No incluyas tu número: se compartirá si acepta."
        else:
            campo.label = "Describe un detalle que solo el dueño conocería"
            campo.help_text = (
                "Quien lo encontró comparará tu descripción con un rasgo que guardó en secreto "
                "(una marca, un sticker, lo que hay dentro, etc.)."
            )
