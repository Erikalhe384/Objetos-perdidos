from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.html import format_html

from .models import Facultad, Postulante, Usuario, dominio_institucional


class RegistroForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    password2 = forms.CharField(
        label="Repite la contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    acepta = forms.BooleanField(
        label="Acepto que mi medio de contacto se comparta únicamente con la otra persona "
              "de una coordinación de entrega que yo solicite o apruebe.",
        required=True,
    )

    class Meta:
        model = Usuario
        fields = ["tipo", "first_name", "last_name", "email", "codigo_postulante",
                  "facultad", "telefono", "medio_preferido"]
        labels = {"tipo": "Soy", "codigo_postulante": "Código de postulante", "telefono": "Teléfono / WhatsApp"}
        widgets = {"tipo": forms.RadioSelect}
        help_texts = {
            "telefono": "Solo se mostrará a la otra parte cuando ambos acepten coordinar una entrega.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["facultad"].queryset = Facultad.objects.filter(activa=True)
        self.fields["facultad"].empty_label = "Elige tu facultad"
        self.fields["facultad"].required = False
        dominios = ", ".join("@" + d for d in settings.OBJPER["DOMINIOS_INSTITUCIONALES"])
        self.fields["email"].help_text = (
            f"Alumnos regulares: usa tu correo institucional ({dominios}). "
            "Preuniversitarios: cualquier correo que revises."
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        existe = Usuario.objects.filter(email__iexact=email)
        if self.instance.pk:
            existe = existe.exclude(pk=self.instance.pk)
        if existe.exists():
            raise ValidationError("Ya existe una cuenta con este correo. Inicia sesión o recupera tu contraseña.")
        return email

    def clean_codigo_postulante(self):
        return self.cleaned_data.get("codigo_postulante", "").strip().upper()

    def clean(self):
        datos = super().clean()
        tipo = datos.get("tipo")
        email = datos.get("email")

        if tipo == Usuario.Tipo.REGULAR:
            if email and not dominio_institucional(email):
                self.add_error("email", "Los alumnos regulares deben usar su correo institucional.")
            if not datos.get("facultad"):
                self.add_error("facultad", "Selecciona tu facultad.")
            datos["codigo_postulante"] = ""
        elif tipo == Usuario.Tipo.PREUNIVERSITARIO:
            codigo = datos.get("codigo_postulante")
            if not codigo:
                self.add_error("codigo_postulante", "Ingresa tu código de postulante.")
            elif not Postulante.objects.filter(
                codigo__iexact=codigo, activo=True, usuario__isnull=True
            ).exists():
                self.add_error(
                    "codigo_postulante",
                    "El código no está habilitado o ya tiene una cuenta. Consulta con la coordinación del ciclo.",
                )

        medio = datos.get("medio_preferido")
        if medio in (Usuario.MedioContacto.WHATSAPP, Usuario.MedioContacto.TELEFONO) and not datos.get("telefono"):
            self.add_error("telefono", "Ingresa tu número para que puedan contactarte por ese medio.")

        p1, p2 = datos.get("password1"), datos.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Las contraseñas no coinciden.")
        return datos

    def _post_clean(self):
        super()._post_clean()
        password = self.cleaned_data.get("password1")
        if password:
            try:
                password_validation.validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error("password1", error)

    def save(self, commit=True):
        from django.utils import timezone

        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data["password1"])
        usuario.is_active = False
        usuario.email_verificado = False
        usuario.rol = Usuario.Rol.ESTUDIANTE
        usuario.acepto_consentimiento = timezone.now()
        if commit:
            usuario.save()
        return usuario


class LoginForm(AuthenticationForm):
    username = forms.EmailField(label="Correo", widget=forms.EmailInput(attrs={"autofocus": True}))

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        if not user.is_active:
            if not user.email_verificado:
                enlace = reverse("usuarios:reenviar")
                raise ValidationError(
                    format_html(
                        'Aún no verificas tu correo. Revisa tu bandeja o <a href="{}">reenvía el enlace</a>.',
                        enlace,
                    ),
                    code="sin_verificar",
                )
            raise ValidationError("Esta cuenta está desactivada. Contacta al administrador.", code="inactive")


class ReenviarVerificacionForm(forms.Form):
    email = forms.EmailField(label="Correo con el que te registraste")


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "facultad", "telefono", "medio_preferido"]
        labels = {"telefono": "Teléfono / WhatsApp"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["facultad"].empty_label = "Elige tu facultad"
        self.fields["facultad"].queryset = Facultad.objects.filter(activa=True)
        self.fields["facultad"].required = self.instance.tipo == Usuario.Tipo.REGULAR

    def clean(self):
        datos = super().clean()
        medio = datos.get("medio_preferido")
        if medio in (Usuario.MedioContacto.WHATSAPP, Usuario.MedioContacto.TELEFONO) and not datos.get("telefono"):
            self.add_error("telefono", "Ingresa tu número para que puedan contactarte por ese medio.")
        return datos


class ImportarPostulantesForm(forms.Form):
    archivo = forms.FileField(
        label="Archivo CSV",
        help_text="Columnas: codigo, nombres, ciclo (con o sin encabezado; separador coma o punto y coma).",
    )
    desactivar_ausentes = forms.BooleanField(
        label="Desactivar los códigos que no estén en el archivo (nuevo ciclo)", required=False,
    )
