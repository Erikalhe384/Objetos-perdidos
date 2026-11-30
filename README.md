# Sistema de Objetos Perdidos — Incremento 1

Núcleo de publicación y búsqueda del sistema descrito en [docs/arquitectura.md](docs/arquitectura.md) (v2):

* Registro con correo institucional y verificación por correo; preuniversitarios con código de postulante.
* Publicaciones de objetos perdidos y encontrados con categoría, rasgo verificador oculto, punto de custodia e imagen optimizada (WEBP ≤ 2 MB, máx. 1600 px, sin EXIF/GPS).
* Tablero con búsqueda y filtros por tipo, categoría, facultad, bloque y fechas.
* Mis publicaciones: editar, cerrar y republicar (con bitácora de estados).
* Panel de administración con importación de postulantes por CSV.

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

`cargar_demo` (solo con `DEBUG=True`) crea estas cuentas con la contraseña `Campus.Demo.2026`:

| Correo | Rol |
| :--- | :--- |
| `admin@<dominio>` | Administrador (acceso a `/admin/`) |
| `ana.torres@<dominio>` | Estudiante |
| `luis.quispe@<dominio>` | Estudiante |

`<dominio>` es el primero de `DOMINIOS_INSTITUCIONALES`. También crea los códigos de postulante `PRE2026001` a `PRE2026005`.

Para producción crea el administrador con `manage.py createsuperuser`.

## Tareas programadas

`manage.py procesar_vencimientos` pasa a `SIN_RECLAMAR` las publicaciones con más de 30 días. Prográmalo cada 15 minutos (Programador de tareas de Windows o cron). En el Incremento 2 también vencerá solicitudes y coordinaciones.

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
| `templates/`, `static/` | Bootstrap 5, Bootstrap Icons, SweetAlert2 |

## Pendiente (Incrementos 2 y 3)

Solicitudes "Lo encontré / Es mío" con aprobación, PIN de entrega, límites de intentos, vencimientos de coordinación, rol custodio operativo, evidencias, coincidencias y dashboard con Chart.js.
