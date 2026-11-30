# Sistema Web de Gestión de Objetos Perdidos Universitarios

Documento de definición arquitectónica, flujo funcional con PIN de entrega, ciclo de vida de estados, modelo de datos, modelo de desarrollo y stack tecnológico para la plataforma de recuperación de objetos dentro del campus universitario.

> **Versión 2.** Incorpora la revisión de diseño: verificación de reclamos, PIN por coordinación, vencimientos, tabla de transiciones, tabla `Coordinacion`, acceso para preuniversitarios, puntos de custodia, privacidad de imágenes y concurrencia portable entre SQLite y PostgreSQL.

---

## 1. Propósito del Sistema

Facilitar la recuperación de objetos perdidos y encontrados dentro del campus universitario —especialmente durante periodos de exámenes presenciales y cursos preuniversitarios— conectando a los estudiantes mediante sus canales externos habituales (WhatsApp, correo o teléfono), sin necesidad de mantener un chat interno en tiempo real, pero garantizando trazabilidad y verificación de entrega para los administradores.

---

## 2. Actores y Roles

| Rol | Quién es | Qué puede hacer |
| :--- | :--- | :--- |
| `ESTUDIANTE` | Alumno regular (correo institucional) o preuniversitario verificado | Publicar reportes, solicitar coordinaciones, aprobar/rechazar solicitudes sobre sus publicaciones, ingresar o dictar el PIN. |
| `CUSTODIO` | Personal de un punto de custodia (vigilancia, secretaría de bloque) | Actúa como "quien encontró" para los objetos dejados en su punto: aprueba reclamos y digita el PIN al entregar. |
| `ADMIN` | Personal de bienestar / administración del sistema | Desbloquear publicaciones, auditar evidencias, gestionar usuarios, puntos de custodia y métricas. |

Dentro de cada coordinación hay dos papeles fijos, independientes de quién publicó:

* **Dueño:** la persona que recupera el objeto. **Siempre posee el PIN.**
* **Hallador:** la persona (o custodio) que tiene el objeto. **Siempre digita el PIN.**

---

## 3. Flujo Funcional y Lógica del PIN de Entrega

Regla fija: **el dueño que recibe el objeto siempre posee el PIN de 4 dígitos, y el hallador que lo entrega es quien lo digita en la plataforma.** El PIN es la confirmación del dueño de que recibió su objeto.

Regla de aprobación: **el contacto nunca se revela automáticamente.** Toda solicitud ("Lo encontré" / "Es mío") debe ser aprobada por quien publicó; recién entonces se revelan los contactos de ambas partes y se genera el PIN.

### Escenario A: Reporte de "Objeto Perdido"
1. El dueño publica el objeto perdido con categoría, descripción, lugar estimado, fecha y medio de contacto (oculto). Estado: `PUBLICADO`.
2. Otro estudiante encuentra el objeto, entra a la publicación y presiona **"Lo encontré"**, adjuntando una nota breve (dónde lo halló, foto opcional). Se crea una `Coordinacion` en estado `SOLICITADA` y la publicación pasa a `EN_COORDINACION` (nadie más puede solicitar).
3. El dueño revisa la nota y **acepta o rechaza** la solicitud.
   * Si acepta: la coordinación pasa a `ACTIVA`, se revelan los contactos de ambos y **se genera el PIN** en el panel privado del dueño.
   * Si rechaza: la coordinación pasa a `RECHAZADA` y la publicación vuelve a `PUBLICADO`.
4. Al reunirse en el campus, el dueño verifica su objeto, dicta su PIN y el hallador lo ingresa para cerrar el caso como `ENTREGADO`.

### Escenario B: Reporte de "Objeto Encontrado"
1. El hallador registra el objeto con categoría, foto, descripción **pública** y un **rasgo verificador oculto** (por ejemplo: "funda azul con sticker de gato", "tiene una foto en la billetera"). Opcionalmente indica un **punto de custodia** si dejó el objeto en vigilancia o secretaría. Estado: `PUBLICADO`.
2. El posible dueño presiona **"Es mío"** y debe **describir el rasgo verificador** con sus palabras. Se crea una `Coordinacion` en estado `SOLICITADA` y la publicación pasa a `EN_COORDINACION`.
3. El hallador (o el custodio) compara la descripción con el rasgo oculto y **acepta o rechaza**.
   * Si acepta: la coordinación pasa a `ACTIVA`, se revelan los contactos y **se genera el PIN** en el panel del dueño.
   * Si rechaza: vuelve a `PUBLICADO`.
4. En el encuentro físico, el dueño dicta el PIN y el hallador lo valida para pasar a `ENTREGADO`.

### Mecanismos de Control y Respaldo
* **PIN por coordinación:** cada coordinación activa genera un PIN nuevo con `secrets`. Al cancelar, rechazar, vencer o bloquear, el PIN queda invalidado y nunca se reutiliza.
* **Límite de intentos por coordinación:** máximo **3** intentos fallidos. Al superarlo, la publicación pasa a `BLOQUEADO` y se notifica al administrador.
* **Límite de intentos por usuario:** si un usuario acumula **5** intentos fallidos en 24 h (sumando todas sus coordinaciones), queda impedido de solicitar e ingresar PINs durante 24 h. Evita sacar el PIN a fuerza de intentos mediante ciclos de reclamar → fallar → cancelar.
* **Límite de solicitudes activas:** un usuario puede tener como máximo **3** coordinaciones en `SOLICITADA` o `ACTIVA` al mismo tiempo. Evita la recolección masiva de contactos.
* **Rechazo del solicitante:** quien publicó puede rechazar una solicitud en cualquier momento antes de la entrega.
* **Vencimientos automáticos:**
  * Solicitud sin respuesta en **48 h** → `VENCIDA`; la publicación vuelve a `PUBLICADO`.
  * Coordinación activa: recordatorio por correo a las **24 h**; sin cierre a las **72 h** → `VENCIDA`, PIN invalidado y la publicación vuelve a `PUBLICADO`.
* **Cancelación de coordinación:** cualquiera de las partes puede pulsar **"No es el objeto / Cancelar acuerdo"**. La coordinación pasa a `CANCELADA` (con motivo), se invalida el PIN y la publicación vuelve a `PUBLICADO`.
* **Evidencia excepcional con derecho a objeción:** si olvidaron ingresar el PIN, cualquiera de las partes puede subir una captura del acuerdo o una foto de la entrega mientras la coordinación esté `ACTIVA` o hasta **7 días** después de `VENCIDA`. La publicación pasa a `EN_REVISION`, **se notifica a la otra parte**, que tiene **48 h** para objetar, y luego el administrador decide: `ENTREGADO_VERIFICADO` o volver a `PUBLICADO`.

---

## 4. Ciclo de Vida y Transiciones

### Estados de la publicación

| Estado | Significado |
| :--- | :--- |
| `PUBLICADO` | Visible en el tablero; acepta solicitudes. |
| `EN_COORDINACION` | Tiene una coordinación `SOLICITADA` o `ACTIVA`; no acepta nuevas solicitudes. |
| `BLOQUEADO` | Se superó el límite de intentos de PIN; espera al administrador. |
| `EN_REVISION` | Hay una evidencia de entrega pendiente de auditoría. |
| `ENTREGADO` | Cerrado con PIN válido. **Final.** |
| `ENTREGADO_VERIFICADO` | Cerrado por el administrador con evidencia. **Final.** |
| `SIN_RECLAMAR` | Superó el plazo de publicación sin entrega; oculto del tablero principal. |
| `CERRADO_POR_AUTOR` | El autor lo cerró (por ejemplo, el dueño encontró su objeto por su cuenta). **Final.** |

### Estados de la coordinación
`SOLICITADA` → `ACTIVA` → `CERRADA` (entregada), o bien `RECHAZADA`, `CANCELADA`, `VENCIDA`, `BLOQUEADA`.

### Tabla de transiciones de la publicación

| Origen | Acción | Actor | Destino |
| :--- | :--- | :--- | :--- |
| — | Crear reporte | Estudiante | `PUBLICADO` |
| `PUBLICADO` | "Lo encontré" / "Es mío" | Otro estudiante | `EN_COORDINACION` (coordinación `SOLICITADA`) |
| `EN_COORDINACION` | Aceptar solicitud | Autor o custodio | `EN_COORDINACION` (coordinación `ACTIVA`, se genera PIN) |
| `EN_COORDINACION` | Rechazar solicitud | Autor o custodio | `PUBLICADO` |
| `EN_COORDINACION` | Cancelar acuerdo | Cualquiera de las partes | `PUBLICADO` |
| `EN_COORDINACION` | Vencimiento (48 h solicitud / 72 h activa) | Sistema | `PUBLICADO` |
| `EN_COORDINACION` | PIN correcto | Hallador | `ENTREGADO` |
| `EN_COORDINACION` | 3.er PIN incorrecto | Hallador | `BLOQUEADO` |
| `EN_COORDINACION` / `PUBLICADO`* | Subir evidencia | Cualquiera de las partes | `EN_REVISION` |
| `EN_REVISION` | Aprobar evidencia (tras 48 h de objeción) | Admin | `ENTREGADO_VERIFICADO` |
| `EN_REVISION` | Rechazar evidencia | Admin | `PUBLICADO` |
| `BLOQUEADO` | Reactivar coordinación (PIN nuevo, intentos en 0) | Admin | `EN_COORDINACION` |
| `BLOQUEADO` | Anular coordinación | Admin | `PUBLICADO` |
| `PUBLICADO` | Cerrar reporte | Autor | `CERRADO_POR_AUTOR` |
| `PUBLICADO` | 30 días sin entrega | Sistema | `SIN_RECLAMAR` |
| `SIN_RECLAMAR` | Republicar | Autor | `PUBLICADO` |

\* Desde `PUBLICADO` solo si la última coordinación venció hace 7 días o menos.

Un reporte en `EN_COORDINACION` no puede cerrarse directamente: primero hay que cancelar la coordinación.

---

## 5. Modelo de Datos

| Entidad | Campos principales |
| :--- | :--- |
| **Usuario** | correo, nombre, rol (`ESTUDIANTE`/`CUSTODIO`/`ADMIN`), tipo (`REGULAR`/`PREUNIVERSITARIO`), facultad, teléfono/WhatsApp, `bloqueado_hasta` |
| **Categoria** | nombre (Electrónicos, Documentos, Ropa, Llaves, Útiles, Otros) |
| **PuntoCustodia** | nombre, bloque, horario, usuarios custodios |
| **Publicacion** | tipo (`PERDIDO`/`ENCONTRADO`), autor, categoría, título, descripción pública, `rasgo_verificador` (solo `ENCONTRADO`, nunca visible), imagen, facultad/bloque/aula, fecha del suceso, punto de custodia (opcional), estado, fecha de creación, fecha de expiración |
| **Coordinacion** | publicación, solicitante, **dueño**, **hallador**, mensaje/descripción del solicitante, estado, PIN, `intentos_pin`, fecha de solicitud, de aceptación y de cierre, motivo de cancelación/rechazo |
| **IntentoPin** | coordinación, usuario, fecha, correcto (sí/no). Sirve para el límite por usuario y para auditoría. |
| **Evidencia** | coordinación, quién la subió, archivo, comentario, objeción de la otra parte, decisión del admin, fecha |
| **RegistroEstado** | publicación, estado anterior, estado nuevo, actor, fecha. Bitácora de auditoría. |

Notas:
* `dueño` y `hallador` se guardan explícitamente en `Coordinacion`, sin deducirlos del tipo de publicación. En el escenario A el dueño es el autor; en el B, el solicitante.
* Tener `Coordinacion` como tabla aparte conserva el historial de todas las solicitudes, cancelaciones y bloqueos de una misma publicación.
* El PIN se guarda en texto, pero solo se expone en el panel del dueño (nunca en listados, API pública ni panel admin) y queda invalidado al cerrar la coordinación.

---

## 6. Arquitectura del Sistema

Se recomienda una **arquitectura monolítica modular bajo el patrón MVT (Model-View-Template)** enriquecida con endpoints JSON asíncronos para transiciones de estado rápidas.

```text
+-------------------------------------------------------------------+
|                        CAPA DE PRESENTACIÓN                       |
|      HTML5 + CSS3 + Bootstrap 5 + JavaScript (Fetch API)          |
+---------------------------------+---------------------------------+
                                  | HTTP / JSON (CSRF Token)
+---------------------------------v---------------------------------+
|                    CAPA DE LÓGICA DE NEGOCIO                      |
|                    Python + Django (Patrón MVT)                   |
|                                                                   |
|  +------------------+  +------------------+  +-----------------+  |
|  | Módulo Usuarios  |  | Módulo Reportes  |  | Módulo PIN y    |  |
|  | (Acceso Inst. +  |  | (Catálogo/Filtro/|  | Coordinación    |  |
|  |  Preuniversit.)  |  |  Coincidencias)  |  |                 |  |
|  +------------------+  +------------------+  +-----------------+  |
|                                                                   |
|  +-------------------------------------------------------------+  |
|  | Módulo de Auditoría y Administración (Evidencias / Métricas)|  |
|  +-------------------------------------------------------------+  |
|  +-------------------------------------------------------------+  |
|  | Tareas Programadas (vencimientos, recordatorios, expiración)|  |
|  +-------------------------------------------------------------+  |
+---------------------------------+---------------------------------+
                                  | Django ORM (Transacciones)
+---------------------------------v---------------------------------+
|                        CAPA DE PERSISTENCIA                       |
|   SQLite (desarrollo) / PostgreSQL (producción) + Almacenamiento  |
|   de Media                                                        |
+-------------------------------------------------------------------+
```

### Módulos Internos
1. **Usuarios y Acceso:** registro por dominio institucional para alumnos regulares. **Preuniversitarios:** registro con cualquier correo verificado más el código de postulante, contrastado contra la lista que el administrador importa (CSV) por ciclo. Roles `ESTUDIANTE`, `CUSTODIO` y `ADMIN`, y privacidad de datos de contacto.
2. **Publicaciones:** creación de reportes con categoría, búsqueda filtrada por categoría, facultad, bloque o fecha, ciclo de vida de la sección 4 y **posibles coincidencias** (cruce de perdidos y encontrados por categoría, rango de fechas y bloque).
3. **Coordinación y PIN:** solicitudes, aprobación/rechazo, revelado de contactos, generación y validación del PIN, límites de intentos y de solicitudes, y cancelaciones.
4. **Auditoría y Administración:** evidencias con plazo de objeción, desbloqueos, gestión de puntos de custodia y listas de preuniversitarios, bitácora de estados y estadísticas.
5. **Tareas Programadas:** comando de Django (`manage.py procesar_vencimientos`) ejecutado cada 15 minutos por cron (Linux) o el Programador de tareas (Windows). Vence solicitudes y coordinaciones, envía recordatorios y pasa reportes a `SIN_RECLAMAR`.

---

## 7. Privacidad y Datos Personales

* **Contactos:** solo se revelan a la contraparte de una coordinación `ACTIVA`. Al cerrar o cancelar, la contraparte deja de verlos.
* **Consentimiento:** al registrarse, el usuario acepta que su medio de contacto se comparta con la contraparte de una coordinación que él mismo apruebe o solicite. Se debe ajustar a la ley de protección de datos personales del país.
* **Imágenes:** se eliminan los metadatos EXIF (incluida la ubicación GPS). Está prohibido subir fotos legibles de documentos de identidad, carnés o tarjetas; la categoría "Documentos" muestra un aviso y la descripción pública solo debe indicar el tipo ("DNI", "carné") sin nombre ni número. El nombre o número sirve como rasgo verificador.
* **Retención:** las evidencias se eliminan 180 días después del cierre; las publicaciones cerradas se anonimizan al terminar el periodo académico.

---

## 8. Modelo de Desarrollo

Se plantea un **modelo incremental e iterativo** organizado en tres entregas funcionales:

* **Incremento 1 — Núcleo de Publicación y Búsqueda:**
  * Autenticación con correo institucional y **verificación por correo (SMTP)**.
  * Registro de preuniversitarios con código de postulante e importación de la lista por el admin.
  * CRUD de objetos perdidos y encontrados con categoría, rasgo verificador, punto de custodia y carga de imagen optimizada (compresión y eliminación de EXIF).
  * Tablero principal con filtros por categoría, facultad/aula y fecha.
* **Incremento 2 — Flujo de Coordinación y PIN:**
  * Solicitudes "Lo encontré" / "Es mío" con bloqueo de concurrencia, y aprobación o rechazo por quien publicó.
  * Revelado de contactos, generación segura del PIN y validación con límites por coordinación y por usuario.
  * Cancelación de acuerdos, límite de solicitudes activas y rol `CUSTODIO`.
  * Tareas programadas: vencimientos de 48 h / 72 h, recordatorio a las 24 h y expiración a `SIN_RECLAMAR`.
* **Incremento 3 — Auditoría, Evidencias y Analítica:**
  * Formulario de evidencias con notificación y plazo de objeción para la otra parte.
  * Panel de desbloqueo y bitácora de estados.
  * Posibles coincidencias entre perdidos y encontrados.
  * Dashboard administrativo con métricas por facultad, categoría y periodo académico.

---

## 9. Stack Tecnológico Recomendado

| Capa | Tecnología | Justificación Técnica |
| :--- | :--- | :--- |
| **Backend** | **Python + Django** | Protección CSRF/XSS nativa, panel de administración extensible y transacciones atómicas. |
| **Base de Datos** | **SQLite (desarrollo) → PostgreSQL (producción)** | SQLite permite empezar sin instalar nada; la conexión se cambia por variables de entorno. PostgreSQL aporta integridad referencial y concurrencia real en producción. |
| **Frontend** | **HTML5, CSS3 + Bootstrap 5** | Interfaz responsiva y ligera para usar desde el teléfono en el campus. |
| **Interactividad** | **JavaScript (Fetch API) + SweetAlert2** | Validar el PIN y cambiar estados sin recargar, con confirmaciones claras antes de revelar contactos. |
| **Imágenes** | **Pillow** | Redimensionado, conversión a `.webp`/`.jpg`, límite de 2 MB y eliminación de EXIF. |
| **Tareas programadas** | **Comando de Django + cron / Programador de tareas** | Vencimientos y recordatorios sin añadir infraestructura (Celery queda como opción si crece la carga). |
| **Analítica** | **Chart.js** | Gráficos del panel admin: objetos por facultad y categoría, tasa de devolución y picos en exámenes. |
| **Notificaciones** | **SMTP (Correos HTML)** | Verificación de cuentas, PIN de respaldo al dueño, avisos de solicitudes, recordatorios y objeciones. |

### Consideraciones Técnicas Clave
* **Concurrencia portable:** la acción "Lo encontré / Es mío" usa una **actualización condicional** dentro de `transaction.atomic()`:
  ```python
  filas = Publicacion.objects.filter(pk=pid, estado="PUBLICADO").update(estado="EN_COORDINACION")
  if filas != 1:
      raise YaReclamado  # otro usuario se adelantó
  ```
  Es atómica tanto en SQLite (donde `select_for_update` no tiene efecto) como en PostgreSQL, y garantiza que solo un usuario pase el reporte a `EN_COORDINACION`.
* **PIN:** se genera con `f"{secrets.randbelow(10000):04d}"`, nunca con `random`. Cada intento de validación se registra en `IntentoPin` dentro de la misma transacción que actualiza `intentos_pin`.
* **Límite de peticiones:** las solicitudes y la validación del PIN tienen límite de frecuencia por usuario, además de los límites de negocio de la sección 3.
* **Optimización de imágenes:** compresión en el servidor a `.webp` o `.jpg` con un máximo de 2 MB y eliminación de EXIF antes de guardar.

---

## 10. Parámetros Configurables

Valores iniciales propuestos; deben poder ajustarse desde `settings` o desde el panel admin.

| Parámetro | Valor inicial |
| :--- | :--- |
| Intentos de PIN por coordinación | 3 |
| Intentos fallidos por usuario en 24 h | 5 |
| Coordinaciones simultáneas por usuario | 3 |
| Vencimiento de solicitud sin respuesta | 48 h |
| Recordatorio de coordinación activa | 24 h |
| Vencimiento de coordinación activa | 72 h |
| Plazo para subir evidencia tras vencimiento | 7 días |
| Plazo de objeción a una evidencia | 48 h |
| Días hasta `SIN_RECLAMAR` | 30 |
| Tamaño máximo de imagen | 2 MB |

---

## 11. Decisiones Pendientes

* Ley de protección de datos aplicable y texto del consentimiento.
* Formato del código de postulante y quién entrega la lista de preuniversitarios cada ciclo.
* Lista inicial de puntos de custodia y personal asignado como `CUSTODIO`.
* Destino de los objetos físicos en `SIN_RECLAMAR` (por ejemplo, traslado a una oficina central).
