from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q
from django.utils import timezone

from usuarios.models import Facultad

from .imagenes import procesar_imagen
from .models import Categoria, Publicacion, PuntoCustodia


class FechaInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class PublicacionForm(forms.ModelForm):
    class Meta:
        model = Publicacion
        fields = ["categoria", "titulo", "descripcion", "rasgo_verificador", "imagen",
                  "fecha_suceso", "facultad", "bloque", "aula", "lugar_referencia", "punto_custodia"]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "fecha_suceso": FechaInput(),
            "imagen": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, tipo, **kwargs):
        super().__init__(*args, **kwargs)
        self.tipo = tipo
        self.fields["facultad"].queryset = Facultad.objects.filter(activa=True)
        self.fields["fecha_suceso"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.fields["categoria"].label = "Categoría"
        self.fields["categoria"].empty_label = "Elige una categoría"
        for campo in self.fields.values():
            if isinstance(campo, forms.ModelChoiceField) and not campo.required:
                campo.empty_label = "Sin especificar"
        self.fields["categoria"].widget.attrs["data-documentos"] = ",".join(
            str(pk) for pk in Categoria.objects.filter(es_documento=True).values_list("pk", flat=True)
        )

        if tipo == Publicacion.Tipo.PERDIDO:
            del self.fields["rasgo_verificador"]
            del self.fields["punto_custodia"]
            self.fields["titulo"].widget.attrs["placeholder"] = "Ej.: Calculadora Casio fx-991 negra"
            self.fields["descripcion"].help_text = (
                "Describe el objeto sin revelar todos los detalles: guarda alguno para confirmar que es tuyo."
            )
            self.fields["fecha_suceso"].label = "¿Cuándo lo perdiste?"
        else:
            self.fields["rasgo_verificador"].required = True
            self.fields["punto_custodia"].queryset = PuntoCustodia.objects.filter(activo=True)
            self.fields["titulo"].widget.attrs["placeholder"] = "Ej.: Casaca azul talla M"
            self.fields["descripcion"].help_text = (
                "Describe lo general. No incluyas nombres, números de documento ni el rasgo verificador."
            )
            self.fields["fecha_suceso"].label = "¿Cuándo lo encontraste?"

    def clean_fecha_suceso(self):
        fecha = self.cleaned_data["fecha_suceso"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean_imagen(self):
        imagen = self.cleaned_data.get("imagen")
        if isinstance(imagen, UploadedFile):
            return procesar_imagen(imagen)
        return imagen

    def clean(self):
        datos = super().clean()
        rasgo = (datos.get("rasgo_verificador") or "").strip().lower()
        descripcion = (datos.get("descripcion") or "").lower()
        if rasgo and len(rasgo) >= 6 and rasgo in descripcion:
            self.add_error("rasgo_verificador", "El rasgo verificador no puede aparecer en la descripción pública.")
        if not datos.get("bloque") and not datos.get("lugar_referencia"):
            self.add_error("bloque", "Indica al menos el bloque o una referencia del lugar.")
        return datos

    def save(self, commit=True):
        publicacion = super().save(commit=False)
        publicacion.tipo = self.tipo
        if commit:
            publicacion.save()
        return publicacion


class FiltroForm(forms.Form):
    q = forms.CharField(label="Buscar", required=False,
                        widget=forms.TextInput(attrs={"placeholder": "Buscar: mochila, USB, casaca…"}))
    tipo = forms.ChoiceField(label="Tipo", required=False,
                             choices=[("", "Todos")] + list(Publicacion.Tipo.choices))
    categoria = forms.ModelChoiceField(label="Categoría", required=False,
                                       queryset=Categoria.objects.all(), empty_label="Todas")
    facultad = forms.ModelChoiceField(label="Facultad", required=False,
                                      queryset=Facultad.objects.filter(activa=True), empty_label="Todas")
    bloque = forms.CharField(label="Bloque", required=False)
    desde = forms.DateField(label="Desde", required=False, widget=FechaInput())
    hasta = forms.DateField(label="Hasta", required=False, widget=FechaInput())

    def filtrar(self, qs):
        if not self.is_valid():
            return qs
        d = self.cleaned_data
        if d["q"]:
            for palabra in d["q"].split()[:6]:
                qs = qs.filter(Q(titulo__icontains=palabra) | Q(descripcion__icontains=palabra))
        if d["tipo"]:
            qs = qs.filter(tipo=d["tipo"])
        if d["categoria"]:
            qs = qs.filter(categoria=d["categoria"])
        if d["facultad"]:
            qs = qs.filter(facultad=d["facultad"])
        if d["bloque"]:
            qs = qs.filter(bloque__icontains=d["bloque"].strip())
        if d["desde"]:
            qs = qs.filter(fecha_suceso__gte=d["desde"])
        if d["hasta"]:
            qs = qs.filter(fecha_suceso__lte=d["hasta"])
        return qs

    @property
    def activos(self):
        return self.is_valid() and any(self.cleaned_data.values())

    @property
    def avanzados(self):
        """Cuántos filtros además de la búsqueda están en uso (para «Filtros (n)» en el celular)."""
        if not self.is_valid():
            return 0
        return sum(1 for nombre, valor in self.cleaned_data.items() if nombre != "q" and valor)
