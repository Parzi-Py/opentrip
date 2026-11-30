# Arquitectura Técnica — OpenTrip ERP

Este documento describe la arquitectura de software, las decisiones tecnológicas, el flujo de sincronización de datos y la organización estructural del sistema **OpenTrip ERP**.

---

## 1. Stack Tecnológico

El sistema está diseñado como una aplicación de escritorio cliente-servidor con arquitectura modular en capas, conectada directamente a una infraestructura *Backend-as-a-Service* (BaaS) en la nube.

| Capa / Dominio | Tecnología / Librería | Función dentro del Sistema |
| :--- | :--- | :--- |
| **Lenguaje Base** | Python 3.12+ | Lógica de negocio, concurrencia mediante hilos (`threading`) y orquestación general. |
| **Interfaz Gráfica (UI)** | `CustomTkinter` + `Tkinter` + `Pillow` | Interfaz oscura moderna (ERP Dark UI), componentes personalizados, renderizado de avatares e iconos vectoriales rasterizados. |
| **Base de Datos Principal** | Supabase (PostgreSQL + PostgREST) | Almacenamiento relacional en la nube, integridad referencial, políticas de seguridad (RLS) y funciones transaccionales (`RPC`). |
| **Motor de Caché Local** | `CacheManager` (Diccionario en RAM con TTL) | Almacenamiento temporal en memoria volátil para evitar consultas redundantes y acelerar cambios entre pestañas. |
| **Reportes y Analítica** | `Pandas` + `OpenPyXL` + `Matplotlib` | Transformación de datos tabulares, exportación a Excel (`.xlsx`) con autoajuste de columnas y gráficas de proyección *Run-Rate*. |
| **Generación de Documentos** | `Jinja2` + `pdfkit` (`wkhtmltopdf`) + `qrcode` | Renderizado de plantillas HTML (`plantilla_recibo.html`) a recibos oficiales en PDF tamaño A5 con código QR de verificación. |
| **Servicios Externos** | Google Drive API (`google-api-python-client`) | Autenticación OAuth2 (`credentials.json` / `token.json`) para subida automática y manual de respaldos JSON a la nube. |
| **Mensajería Operativa** | Enlaces Profundos (`webbrowser` + `wa.me`) | Apertura directa de WhatsApp Web con mensajes prellenados para cobranza y seguimiento de viajes. |
| **Empaquetado** | PyInstaller (`OpenTrip.spec` / `main.spec`) | Compilación de la aplicación y sus recursos (`assets/`, `wkhtmltopdf/`) en un ejecutable independiente para Windows. |

---

## 2. Flujo de Datos, Caché y Fuente de Verdad

### A. Fuente Única de Verdad (Single Source of Truth)
* **Supabase (PostgreSQL)** es la **única fuente de verdad** del sistema. Todo registro maestro (clientes, grupos, habitaciones, pagos, puntos, referidos, metas y alarmas) reside y se valida en la nube.
* Si existe cualquier discrepancia entre un archivo local y la base de datos remota, **siempre prevalece Supabase**.
* Las operaciones financieras críticas (como registrar abonos consolidados o eliminar movimientos) se delegan a **Procedimientos Almacenados (RPC)** en PostgreSQL (`rpc_registrar_ingreso`, `eliminar_pago_transaccional_rpc`, `eliminar_entidad_operativa_rpc`) para garantizar atomicidad (ACID) y evitar estados intermedios corruptos.

### B. Estrategia de Caché y Sincronización
Para ofrecer una interfaz fluida sin bloquear el hilo principal de `CustomTkinter`:
1. **Consultas Asíncronas:** Todas las vistas ejecutan sus peticiones a Supabase en hilos secundarios (`threading.Thread`) y actualizan los widgets en el hilo principal mediante `self.after(0, ...)`, protegidas por guardias de idempotencia y secuencias de navegación.
2. **Caché en Memoria (`CacheManager`):** Cada vista almacena los resultados consultados bajo claves aisladas por rol/asesor (ej. `finanzas_cache_global`, `clientes_ui_completo_admin`, `alertas_cobros_cache_...`).
3. **Invalidación Reactiva:** Cada vez que un usuario crea, edita o elimina una reserva, pago, meta o alarma, se invoca `CacheManager.invalidar_todo_operativo()`. Esto purga inmediatamente la caché en RAM y obliga a que la siguiente lectura descargue el estado actualizado desde Supabase.
4. **Filtros Locales Persistentes:** Únicamente el descarte temporal de alertas visuales (`alertas_descartadas.json`) se guarda en disco local con una vigencia de 30 días.

### C. Respaldos y Comportamiento ante Caída de Internet
* **Mecanismo de Respaldo (`RespaldosManager`):** El sistema descarga periódicamente todas las tablas de Supabase y las serializa en formato JSON tanto en disco local (`respaldo_mas_reciente.json`) como en una carpeta designada de **Google Drive**. Existe también un esquema SQLite (`agencia_viajes.db` / `crear_bd_completa.py`) para pruebas aisladas o recuperación estructural.
* **Comportamiento sin Conexión (Offline):** El sistema **no cuenta con una cola de escritura offline**. Si se pierde la conexión a Internet:
  * Los datos previamente cargados en RAM (`CacheManager`) siguen siendo visibles mientras no se cambie de módulo o no se fuerce una recarga.
  * Cualquier intento de lectura remota o escritura transaccional (abonos, reservas, pagos a operadoras) será interceptado por manejadores de excepciones y mostrará una alerta controlada al usuario sin corromper la interfaz ni duplicar registros.

```
┌──────────────────────┐      HTTPS / PostgREST      ┌──────────────────────────┐
│   Interfaz Desktop   │ ◄─────────────────────────► │   Supabase (PostgreSQL)  │
│   (CustomTkinter)    │       (Hilos / RPCs)        │   [Fuente de Verdad]     │
└──────────┬───────────┘                             └────────────┬─────────────┘
           │ Lectura/Invalidación                                 │ Extracción JSON
           ▼                                                      ▼
┌──────────────────────┐                             ┌──────────────────────────┐
│  CacheManager (RAM)  │                             │    RespaldosManager      │
│  [Temporal por Rol]  │                             │  (JSON Local + G. Drive) │
└──────────────────────┘                             └──────────────────────────┘
```

---

## 3. Estructura de Carpetas y Responsabilidades

El código fuente sigue una separación clara entre presentación (`vistas/`), lógica de negocio (`servicios/` y módulos raíz) y recursos estáticos (`assets/`):

```text
OpenTrip_ERP/
│
├── main.py                      # Punto de entrada: ventana principal, barra lateral, RBAC y control de sesión única (session.lock)
├── splash.py                    # Pantalla de carga inicial durante el arranque del sistema
├── auth_manager.py              # Gestión de autenticación, roles (Admin / Asesor) y permisos de sesión (SessionManager)
├── estilos.py                   # Sistema de diseño: paletas cromáticas, tipografías (GestorFuentes) e iconos (IconosUI)
├── ui_componentes.py            # Widgets reutilizables (ej. buscador con autocompletado de reservas)
├── ui_alertas.py                # Diálogos modales estandarizados para confirmaciones críticas
│
├── base_datos.py                # Cliente de conexión a Supabase y configuración de credenciales de red
├── cache_manager.py             # Gestor de caché en memoria volátil e invalidación operativa
├── utilidades.py                # Reglas de negocio transversales: Puntos de Lealtad, referidos, planes de pago, fechas y PDF
├── respaldos_manager.py         # Motor de exportación JSON local y sincronización con Google Drive API
├── crear_bd_completa.py         # Generador de esquema SQLite local y datos semilla para pruebas
│
├── servicios/                   # Capa de servicios y acceso transaccional a datos
│   └── finanzas_service.py      # Lógica financiera exacta (Decimal), estados de cuenta, RPCs de ingresos/egresos y recibos
│
├── vistas/                      # Módulos visuales (Pantallas principales del ERP)
│   ├── vista_clientes.py        # Directorio de clientes, expedientes y asistente de reservas individuales
│   ├── vista_grupos.py          # Gestión de salidas grupales, tarifas por edad y descuentos de organizador
│   ├── vista_finanzas.py        # Caja global, modales de ingreso/egreso y visor de estados de cuenta
│   ├── vista_alertas.py         # Centro de alertas (operadoras, cobranza, seguimiento y alarmas personalizadas)
│   ├── vista_metas.py           # Tablero comercial, proyección Run-Rate y cuotas por asesor
│   ├── vista_reportes.py        # Generación de reportes ejecutivos y exportación de datos
│   └── vista_configuracion.py   # Administración de asesores, operadoras, parámetros y respaldo manual
│
├── assets/                      # Recursos gráficos institucionales (logo.png, opentrip_icon.ico, hero.png)
├── plantilla_recibo.html        # Plantilla HTML/CSS utilizada por Jinja2 + wkhtmltopdf para emitir recibos PDF
│
└── Scripts de Mantenimiento/    # Herramientas auxiliares de auditoría y sincronización
    ├── auditoria_saldos.py      # Verificación de integridad entre pagos registrados y saldos de habitaciones
    ├── script_caducidad.py      # Proceso de vencimiento y degradación anual de niveles Puntos de Lealtad
    └── sincronizar_puntos.py    # Recálculo y alineación del historial de puntos de clientes
```