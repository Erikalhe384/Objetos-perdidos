# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Estudiantes** (alumnos regulares con correo institucional y preuniversitarios con código de postulante): perdieron algo en el campus o encontraron un objeto ajeno y quieren devolverlo o recuperarlo sin exponer sus datos de contacto a desconocidos.
- **Custodios**: personal de un punto de custodia (vigilancia, secretarías) que guarda objetos encontrados y entrega en nombre de quien los dejó.
- **Administradores** (bienestar / administración): resuelven bloqueos, auditan evidencias de entrega, gestionan catálogos y miran las métricas.

## Product Purpose

Módulo «Objetos perdidos» dentro de un portal académico estilo SGA (Sistema de Gestión Académica). Permite publicar objetos perdidos y encontrados, coordinar la devolución entre las dos partes y cerrar el caso con una prueba verificable. Éxito: que el objeto vuelva a su dueño con la menor exposición de datos personales posible, y que cada entrega quede registrada.

Es un proyecto de portafolio: vive en el GitHub del autor y se presenta en su CV, así que el acabado visual y técnico debe resistir la revisión de un reclutador o evaluador a primera vista. Todavía no tiene usuarios reales.

## Positioning

La entrega se confirma con un PIN de un solo uso que solo ve el dueño y que digita quien entrega el objeto. Los contactos solo se revelan cuando quien publicó acepta la solicitud, y quien encontró el objeto guarda un rasgo verificador oculto para comprobar al verdadero dueño. Si se olvidó el PIN, hay un circuito de evidencia con derecho a objeción y auditoría.

## Operating Context

- Se usa dentro del portal: «Mis Módulos» → «Objetos perdidos», con pestañas para Tablero, Reportar pérdida, Reportar hallazgo, Mis publicaciones, Coordinaciones, Puntos de custodia y Auditoría (solo administradores).
- El encuentro físico ocurre en el campus; la coordinación se hace por WhatsApp, llamada o correo una vez aceptada la solicitud.
- Los avisos llegan por correo (solicitud, aceptación con PIN, recordatorios, vencimientos, evidencias).
- Una tarea programada cada 15 minutos vence solicitudes y coordinaciones y aplica la retención de datos.

## Capabilities and Constraints

- Stack existente: Django 6 (plantillas MVT), Bootstrap 5.3, Bootstrap Icons, SweetAlert2, Chart.js 4; SQLite en desarrollo y PostgreSQL en producción.
- Ciclo de vida de publicaciones y coordinaciones, límites de PIN (3 por coordinación, 5 fallos en 24 h por usuario), máximo 3 solicitudes en curso, vencimientos de 48 h / 72 h, evidencias con 48 h de objeción, posibles coincidencias entre perdidos y encontrados, bitácora y estadísticas por facultad, categoría y periodo académico. Detalle en `docs/arquitectura.md`.
- Terminología fija: publicación, coordinación, PIN de entrega, rasgo verificador, punto de custodia, evidencia, dueño, hallador, custodio.
- Interfaz en español.
- **Decisión abierta:** dispositivo dominante (celular en el campus o computadora). Hasta confirmarlo, todo debe funcionar bien en ambos.

## Brand Commitments

- Nombre del portal configurable (`NOMBRE_SISTEMA`, por defecto «Sistema de Gestión Académica») e institución genérica («Universidad»). **Decisión abierta:** no hay una universidad ni identidad institucional real confirmada; no inventar logotipos, escudos ni colores oficiales.
- El repositorio se presenta como trabajo propio del autor: sin carpetas ni créditos de herramientas de asistencia.

## Evidence on Hand

- Datos de demostración (`manage.py cargar_demo`): facultades, puntos de custodia, tres cuentas y cinco publicaciones de ejemplo.
- Documento de arquitectura en `docs/arquitectura.md`.
- No hay usuarios reales, testimonios, métricas de uso ni logos institucionales: no fabricarlos.

## Product Principles

1. **Privacidad por defecto:** ningún dato de contacto, PIN o evidencia se muestra a quien no participa en la entrega.
2. **Cada entrega deja rastro verificable:** PIN, evidencia auditada o bitácora; nada se cierra «de palabra».
3. **Integrado al SGA, no un sitio aparte:** se navega como un módulo más del portal académico.
4. **Calidad de portafolio:** cada pantalla debe verse terminada y profesional, también en estados vacíos y de error.

## Accessibility & Inclusion

Sin un estándar exigido por la institución todavía. Mínimo de trabajo: WCAG 2.1 AA (contraste, foco visible, etiquetas en formularios, información que no dependa solo del color).
