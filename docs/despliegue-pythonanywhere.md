# Publicar en PythonAnywhere

Guía para dejar el sistema en línea con el plan gratuito de [PythonAnywhere](https://www.pythonanywhere.com). La dirección será `https://<usuario>.pythonanywhere.com`. En todos los comandos, reemplaza `<usuario>` por tu nombre de usuario de PythonAnywhere.

El plan gratuito guarda archivos en disco, así que SQLite, las fotos de los objetos y las evidencias funcionan sin cambios.

## 1. Crear la cuenta

Regístrate con el plan **Beginner** (gratis). El nombre de usuario que elijas formará la dirección del sitio.

## 2. Descargar el código e instalar dependencias

En la pestaña **Consoles**, abre una consola **Bash** y ejecuta:

```bash
git clone https://github.com/Erikalhe384/Objetos-perdidos.git
cd Objetos-perdidos
mkvirtualenv --python=python3.13 objper
pip install -r requirements.txt
```

Django 6 necesita Python 3.12 o superior. Si `python3.13` no existe en tu cuenta, usa la versión más alta que ofrezca, siempre que sea 3.12 o superior.

## 3. Configurar el entorno

Genera una clave secreta:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Crea el archivo `.env` en la carpeta del proyecto (con `nano .env` o desde la pestaña **Files**):

```ini
DEBUG=False
SECRET_KEY=<la clave que generaste>
ALLOWED_HOSTS=<usuario>.pythonanywhere.com
CSRF_TRUSTED_ORIGINS=https://<usuario>.pythonanywhere.com
SITIO_URL=https://<usuario>.pythonanywhere.com
DOMINIOS_INSTITUCIONALES=universidad.edu

# Solo si cargarás las cuentas de demostración (paso 4)
CLAVE_DEMO=<una contraseña para las cuentas de demostración>
```

El archivo `.env` no se sube a GitHub, así que la clave y la contraseña quedan solo en el servidor.

## 4. Preparar la base de datos y los archivos estáticos

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

Después elige cómo entrar:

- **Con datos de muestra** (recomendado para mostrar el proyecto): crea las cuentas de demostración, las facultades, los puntos de custodia y algunos avisos.

  ```bash
  python manage.py cargar_demo --en-produccion
  ```

- **Vacío**: crea solo tu cuenta de administrador.

  ```bash
  python manage.py createsuperuser
  ```

## 5. Crear la aplicación web

En la pestaña **Web**:

1. **Add a new web app** → **Manual configuration** (no elijas la opción "Django") → la misma versión de Python del paso 2.
2. En **Code**, pon *Source code* en `/home/<usuario>/Objetos-perdidos`.
3. En **Virtualenv**, pon `/home/<usuario>/.virtualenvs/objper`.
4. Abre el enlace del **WSGI configuration file**, borra todo su contenido y deja solo esto:

   ```python
   import os
   import sys

   ruta = "/home/<usuario>/Objetos-perdidos"
   if ruta not in sys.path:
       sys.path.insert(0, ruta)

   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```

5. En **Static files**, agrega dos filas:

   | URL | Directory |
   | :--- | :--- |
   | `/static/` | `/home/<usuario>/Objetos-perdidos/staticfiles` |
   | `/media/` | `/home/<usuario>/Objetos-perdidos/media` |

   No agregues la carpeta `privado/`: las evidencias de entrega solo se sirven mediante una vista que revisa permisos.

6. En **Security**, activa **Force HTTPS**.
7. Pulsa **Reload** arriba de la página y abre `https://<usuario>.pythonanywhere.com`.

## 6. Tarea programada

En la pestaña **Tasks**, crea una tarea diaria con este comando:

```bash
/home/<usuario>/.virtualenvs/objper/bin/python /home/<usuario>/Objetos-perdidos/manage.py procesar_vencimientos
```

El plan gratuito permite una tarea al día. En producción real conviene cada 15 minutos (ver el README), pero para un sitio de muestra una vez al día basta.

## Actualizar el sitio

Cada vez que subas cambios a GitHub, en una consola Bash:

```bash
cd ~/Objetos-perdidos
workon objper
git pull
python manage.py migrate
python manage.py collectstatic --noinput
```

Luego pulsa **Reload** en la pestaña **Web**.

## A tener en cuenta

- **Vencimiento del plan gratuito:** PythonAnywhere apaga las aplicaciones gratuitas que nadie renueva. En la pestaña **Web**, pulsa **Run until 3 months from today** antes de que se cumpla el plazo; la página indica la fecha.
- **Correos:** sin `EMAIL_HOST`, los correos (verificación de cuenta, avisos) no se envían; aparecen en el **Server log** de la pestaña **Web**. Las cuentas de demostración ya están verificadas, así que se puede entrar sin correo.
- **Errores:** si el sitio muestra un error, revisa el **Error log** de la pestaña **Web**. Las causas más comunes son una ruta mal escrita en el archivo WSGI o un `ALLOWED_HOSTS` que no coincide con la dirección.
