# Sistema de Objetos Perdidos — Incrementos 1, 2 y 3

Sistema descrito en [docs/arquitectura.md](docs/arquitectura.md) (v2).

**Portal estilo SGA**

* Al ingresar se ve «Mis Módulos» con tarjetas: *Objetos perdidos*, *Mi perfil* y, para administradores, *Administración*.
* Dentro de *Objetos perdidos* (`/objetos/`) están sus opciones: Tablero, Perdí algo, Encontré algo, Mis publicaciones, Coordinaciones de entrega y Puntos de custodia, más un bloque de Gestión para administradores.
* Cada pantalla del módulo muestra migas de pan y pestañas con esas opciones.
* Para sumar módulos u opciones se edita `portal/modulos.py`. El nombre del portal se define con `NOMBRE_SISTEMA` en `.env`.

**Incremento 1 — Publicación y búsqueda**

* Registro con correo institucional y verificación por correo; preuniversitarios con código de postulante.
* Publicaciones de objetos perdidos y encontrados con categoría, rasgo verificador oculto, punto de custodia e imagen optimizada (WEBP ≤ 2 MB, máx. 1600 px, sin EXIF/GPS).
* Tablero con búsqueda y filtros por tipo, categoría, facultad, bloque y fechas.
* Mis publicaciones: editar, cerrar y republicar (con bitácora de estados).
* Panel de administración con importación de postulantes por CSV.

**Incremento 2 — Coordinación y PIN**

* Solicitudes «Lo encontré» / «Es mío» con bloqueo de concurrencia; quien publicó (o el custodio del punto) acepta o rechaza comparando con el rasgo verificador.
* Al aceptar se revelan los contactos (WhatsApp, llamada, correo) y se genera el PIN, que solo ve el dueño (en pantalla y por correo).
* El hallador o custodio ingresa el PIN: 3 intentos por coordinación (luego `BLOQUEADO`) y 5 fallos en 24 h bloquean al usuario por 24 h.
* Máximo 3 solicitudes en curso por usuario, cancelación por cualquiera de las partes y avisos por correo en cada paso.
* Vencimientos: solicitud sin respuesta a las 48 h, recordatorio a las 24 h y coordinación activa a las 72 h.
* Administración → Coordinaciones: reactivar (PIN nuevo) o anular las bloqueadas. El PIN nunca aparece en el panel.

**Incremento 3 — Auditoría, evidencias y analítica**

* **Evidencias de entrega:** si entregaron el objeto pero olvidaron el PIN, cualquiera de las partes sube una captura o foto desde la coordinación (mientras está activa o hasta 7 días después de vencida). La publicación pasa a `EN_REVISION` y la otra parte tiene 48 h para confirmar u objetar. El administrador aprueba (`ENTREGADO_VERIFICADO`) cuando la otra parte confirma o termina el plazo, o rechaza en cualquier momento (vuelve a `PUBLICADO`).
* Las imágenes de evidencia se guardan fuera de `media/` (carpeta `privado/evidencias`, configurable con `EVIDENCIAS_ROOT`) y solo se sirven a las partes y a la administración. Se borran 180 días después de la decisión.
* **Posibles coincidencias:** en cada publicación propia se sugieren avisos del tipo opuesto con la misma categoría y fechas cercanas (±15 días), ordenados por bloque, facultad y palabras en común.
* **Auditoría** (pestaña del módulo, solo administradores): evidencias, desbloqueos (reactivar o anular coordinaciones bloqueadas y desbloquear usuarios), bitácora de estados con filtros y estadísticas con Chart.js por facultad, categoría y periodo académico.
* Los periodos académicos se registran en *Administración → Periodos académicos*.

### Custodios

Crea el usuario (o usa uno registrado), ponle rol **Custodio** y agrégalo en *Administración → Puntos de custodia*. Podrá aceptar solicitudes e ingresar el PIN de los objetos encontrados que se dejaron en su punto.

## Puesta en marcha (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env        # y ajusta DOMINIOS_INSTITUCIONALES
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py cargar_demo   # opcional: datos de prueba
.\.venv\Scripts\python.exe manage.py runserver
```

Abre http://127.0.0.1:8000. Sin SMTP configurado, los correos de verificación se imprimen en la consola del servidor: copia de ahí el enlace.

### Cuentas de demostración

`cargar_demo` (solo con `DEBUG=True`) crea estas cuentas. Su contraseña es la que pongas en `CLAVE_DEMO` dentro de tu `.env`, que no se sube al repositorio:

| Correo | Rol |
| :--- | :--- |
| `admin@<dominio>` | Administrador (acceso a `/admin/`) |
| `ana.torres@<dominio>` | Estudiante |
| `luis.quispe@<dominio>` | Estudiante |

`<dominio>` es el primero de `DOMINIOS_INSTITUCIONALES`. También crea los códigos de postulante `PRE2026001` a `PRE2026005`.

Para producción crea el administrador con `manage.py createsuperuser`.

## Publicar en línea

La guía [docs/despliegue-pythonanywhere.md](docs/despliegue-pythonanywhere.md) explica paso a paso cómo publicarlo gratis en PythonAnywhere, con SQLite y las fotos en disco. Para un sitio de muestra, `cargar_demo --en-produccion` carga las cuentas y los avisos de demostración con `DEBUG=False`.

## Tareas programadas

`manage.py procesar_vencimientos` vence solicitudes (48 h) y coordinaciones (72 h), envía los recordatorios (24 h), pasa a `SIN_RECLAMAR` las publicaciones con más de 30 días y borra los archivos de evidencias decididas hace más de 180 días. Prográmalo cada 15 minutos (Programador de tareas de Windows o cron) y define `SITIO_URL` en `.env` para que los enlaces de los correos apunten al sitio real.

## Otros comandos

```powershell
.\.venv\Scripts\python.exe manage.py test                          # pruebas
.\.venv\Scripts\python.exe manage.py importar_postulantes lista.csv  # codigo,nombres,ciclo
```

## Pasar a PostgreSQL

Instala `psycopg[binary]`, define `DB_ENGINE=postgresql` y las variables `DB_*` en `.env`, y ejecuta `migrate`. Los cambios de estado usan actualizaciones condicionales (`UPDATE … WHERE estado IN (…)`), que funcionan igual en SQLite y PostgreSQL.

## Estructura

| Carpeta | Contenido |
| :--- | :--- |
| `config/` | Configuración (lee `.env`), URLs raíz |
| `usuarios/` | Usuario personalizado (login por correo), facultades, postulantes, registro y verificación |
| `publicaciones/` | Categorías, puntos de custodia, publicaciones, bitácora de estados, procesamiento de imágenes |
| `auditoria/` | Evidencias con plazo de objeción, desbloqueos, bitácora, periodos académicos y estadísticas |
| `portal/` | Pantalla «Mis Módulos», catálogo de módulos y barra de navegación del módulo |
| `coordinaciones/` | Solicitudes, PIN, intentos, vencimientos y avisos (`servicios.py` concentra las reglas) |
| `templates/`, `static/` | Bootstrap 5, Bootstrap Icons, SweetAlert2 |

## Pendiente

* Límite de frecuencia genérico por usuario (los límites de negocio de PIN y solicitudes ya están activos).
* Anonimizar las publicaciones cerradas al terminar cada periodo académico (sección 7 de la arquitectura).
