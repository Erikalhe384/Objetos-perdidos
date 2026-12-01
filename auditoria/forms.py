from django import forms

from publicaciones.imagenes import procesar_imagen


class EvidenciaForm(forms.Form):
    archivo = forms.ImageField(
        label="Captura o foto",
        help_text="Captura del chat donde acordaron la entrega o foto del momento. Se eliminan los metadatos.",
    )
    comentario = forms.CharField(
        label="¿Qué pasó?", min_length=10, max_length=600, widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Por ejemplo: «Entregué el objeto el lunes en la biblioteca y olvidamos ingresar el PIN».",
    )

    def clean_archivo(self):
        return procesar_imagen(self.cleaned_data["archivo"])


class FiltroBitacoraForm(forms.Form):
    q = forms.CharField(label="Buscar", required=False,
                        widget=forms.TextInput(attrs={"placeholder": "Título, n.º de publicación o nota"}))
    estado = forms.ChoiceField(label="Estado nuevo", required=False)
    desde = forms.DateField(label="Desde", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        from publicaciones.models import Publicacion

        super().__init__(*args, **kwargs)
        self.fields["estado"].choices = [("", "Todos")] + list(Publicacion.Estado.choices)
