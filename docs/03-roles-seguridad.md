# Matriz de Roles, Permisos y Auditoría — OpenTrip ERP

Este documento establece el modelo de gobierno de datos, control de acceso basado en roles (**RBAC**) y mecanismos de auditoría financiera y operativa de **OpenTrip ERP**, garantizando el principio de mínimo privilegio (*Zero Trust*) sobre el flujo de efectivo, tarifas netas y carteras de clientes.

---

## 1. Arquitectura de Roles en el Sistema

El motor de autenticación (`auth_manager.py` / `SessionManager`) gestiona la identidad y los privilegios de cada sesión activa mediante dos roles operativos principales en código (`Asesor` y `Administrador`), complementados con un perfil de **Supervisor / Coordinador** para supervisión de equipo cuando se habilitan permisos delegados:

1. **Asesor / Vendedor (`SessionManager.es_asesor()`):** Personal comercial encargado de prospección, cotización, registro de reservas, seguimiento pre/post-viaje y cobro de abonos de su propia cartera.
2. **Supervisor / Coordinador Comercial:** Perfil intermedio de gestión operativa (configurable mediante políticas RLS / permisos de grupo) orientado al monitoreo de metas de equipo y autorizaciones acotadas.
3. **Administrador (`SessionManager.es_admin()`):** Dirección y tesorería de la agencia (`OpenTrip ERP`). Posee visibilidad global, control total sobre egresos a operadoras mayoristas, tarifas netas, ajustes de monedero y depuración de registros.

---

## 2. Matriz de Control de Acceso (RBAC)

La siguiente tabla define los permisos autorizados por módulo y acción crítica dentro de la aplicación y en las políticas del servidor (Supabase RLS):

| Acción / Módulo | Asesor / Vendedor | Supervisor | Administrador | Mecanismo de Validación Técnico |
| :--- | :---: | :---: | :---: | :--- |
| **Crear cliente y prospecto** | Sí (asignado a sí mismo) | Sí | Sí | `VistaClientes` asigna `asesor_asignado` automáticamente. |
| **Crear reserva individual** | Sí (cartera propia) | Sí | Sí | `cmb_asesor` bloqueado al usuario de sesión en `VistaClientes`. |
| **Ver y gestionar grupos / bloqueos** | Solo lectura / ventas propias | Equipo | Sí (Creación y tarifas) | `COLS_GRUPOS_ASESOR` oculta `tarifa_proveedor`, `operadora` y `folio`. |
| **Ver precios netos y operadoras** | No (oculto / `"Restringido"`) | Parcial | Sí | Enmascarado en UI y excluido de `SELECT` para asesores. |
| **Modificar precios o descuentos** | No (solo tarifa manual base) | Con límite | Sí | Descuentos grupales calculados automáticamente por `Utilidades`. |
| **Registrar ingreso (abono de cliente)** | Sí (solo sus reservas) | Sí (equipo) | Sí | `FinanzasService` valida `hab.asesor == SessionManager.nombre_asesor`. |
| **Registrar ingreso extraordinario** | No | No | Sí | Switch oculto en `ModalRegistroIngreso` + validación en `FinanzasService`. |
| **Usar Saldo a Favor (Monedero)** | Sí (tope 80% del viaje) | Sí (tope 80%) | Sí (tope 80%) | Regla `TOPE_MONEDERO_PCT = Decimal("0.80")` en `ModalRegistroIngreso`. |
| **Registrar egreso (pago a operadora)** | No | No | Sí | Botón `- Nuevo Egreso` oculto y bloqueado en `FinanzasService`. |
| **Eliminar o cancelar movimiento (`pagos`)** | Solo propios sin bloqueo RLS | No | Sí (con confirmación) | `eliminar_pago_transaccional_rpc` + validación de propietario. |
| **Eliminar reserva (`habitaciones`)** | Solo si `monto_abonado == 0` | Solo sin pagos | Sí (reversión atómica) | Bloqueado para asesores si `monto_pagos_activos > 0.009`. |
| **Eliminar perfil de cliente (`clientes`)** | No | No | Sí (atómico) | Botón oculto y validación `SessionManager.es_admin()` en `eliminar_cliente`. |
| **Ajustar puntos (`Puntos de Lealtad`)** | Sí (bonos/canjes manuales) | Sí | Sí | Registra movimiento obligatorio con motivo en `historial_puntos`. |
| **Crear / editar alarmas personalizadas** | Sí (propias) | Sí (equipo) | Sí (todas) | `ModalNuevaAlarma` fija `asesor` al vendedor en sesión. |
| **Ver reportes financieros globales** | Solo propios (`Mis Cobros`) | Equipo | Todos (Ingresos/Egresos/Balance) | Join `!inner(asesor)` en `FinanzasService.listar_movimientos()`. |
| **Ajustar metas comerciales** | Solo consulta / autoajuste | Equipo | Todos + Meta Global | Filtrado de `diccionario_asesores` en `VistaMetas`. |
| **Configuración y respaldos en nube** | No (solo lectura limitada) | No | Sí | `VistaConfiguracion` y `RespaldosManager` restringidos a Admin. |

---

## 3. Defensa en Profundidad (Doble Barrera de Seguridad)

El sistema no confía únicamente en ocultar botones en la interfaz gráfica; aplica dos capas independientes de validación:

1. **Capa de Presentación y Servicio (Cliente Python):**
   * `SessionManager` bloquea selectores de asesor, deshabilita botones de egresos/eliminación y filtra todas las consultas de Supabase con `.eq("asesor", SessionManager.nombre_asesor)`.
2. **Capa de Base de Datos (Supabase PostgreSQL RLS — *Zero Trust*):**
   * Las políticas *Row-Level Security* en PostgreSQL inspeccionan el token de sesión del usuario. Si un cliente modificado intenta ejecutar una consulta o RPC fuera de su jurisdicción, PostgREST rechaza la petición con códigos `42501`, `PGRST301`, `401` o `403`, y `FinanzasService._ejecutar_seguro()` lanza inmediatamente `PermisoDenegadoError`.

---

## 4. Sistema de Auditoría, Bitácoras y Trazabilidad

Dado que los ERPs de viajes están expuestos a cambios constantes (reprogramaciones de fechas, traspasos de titulares, abonos parciales y cancelaciones), **OpenTrip ERP** implementa un esquema distribuido de auditoría que registra tanto **quién ejecutó cada acción** como **el estado histórico exacto del dinero**.

### 4.1. Tablas y Campos de Auditoría en Base de Datos

| Tabla / Destino | Campos de Auditoría | Qué Rastro Histórico Guarda |
| :--- | :--- | :--- |
| **`pagos`** | `usuario_registro`, `folio`, `fecha`, `id_cliente_pagador` | Registra el nombre y usuario exacto que capturó cada cobro o egreso con el formato `"Nombre Asesor (username)"`, junto con el pagador real que entregó el dinero. |
| **`pagos.recibo_snapshot`** | Objeto JSON inmutable por recibo | Congela una fotografía exacta al momento del cobro (`reserva_str`, `saldo_pdt`, `asesor`, `pagador_nombre`, `id_hab_objetivo`, `modo_consolidado`). Si posteriormente se edita la habitación o cambia el titular, la reimpresión del PDF conserva los datos históricos reales de ese recibo. |
| **`historial_saldo_favor`** | `id_cliente`, `cantidad`, `tipo`, `concepto`, `fecha`, `id_referido_ledger` | Bitácora contable de cada peso que entra o sale del monedero del cliente, clasificada en `Credito` (comisión ganada), `Debito` (pago de reserva con monedero) o `Reversion` (cancelación o desvinculación de referido). |
| **`referidos_ledger`** | `id_referente`, `id_habitacion_nueva`, `monto_generado`, `valor_base`, `porcentaje_aplicado`, `fecha` | Libro mayor de comisiones por recomendación; permite auditar qué tramo móvil (2.0%, 2.75% o 3.5%) se aplicó en cada venta. |
| **`historial_puntos`** | `id_cliente`, `id_habitacion`, `cantidad`, `motivo`, `fecha_registro` | Rastro completo de cada punto (`Jarapoint`) otorgado por reserva, bono por referido (+10 pts), ajuste manual con motivo o degradación por caducidad anual. |
| **`habitaciones.notas`** | Etiquetas estructuradas `[TAG]` | Registra hitos operativos con marca de control dentro del expediente: `[VIAJE CERRADO]`, `[CONTACTADO SALIDA]`, `[CONTACTADO REGRESO]`, `[Canal: ...]` y `[Frecuencia: ...]`. |
| **`alarmas_personalizadas`** | `creado_por`, `created_at`, `completada` | Guarda la identidad del creador (`"Nombre (username)"`) y marca de tiempo UTC de creación de cada recordatorio operativo. |

### 4.2. Trazabilidad de Eliminaciones y Reversiones

Cuando se elimina un pago o una entidad operativa, el sistema garantiza que no queden saldos alterados silenciosamente:

* **Eliminación de Movimientos (`eliminar_pago_transaccional_rpc`):** Antes de borrar las filas del folio en `pagos`, el sistema solicita confirmación explícita mostrando folio, tipo y monto, revierte los saldos de todas las habitaciones vinculadas en una sola transacción y ejecuta `Utilidades.sincronizar_descuentos_grupo()` si el movimiento afectaba a un grupo.
* **Traspasos / Reasignaciones de Saldo:** Al transferir saldo de un titular original a uno nuevo, `Utilidades.generar_recibo_reasignacion_pdf()` emite un comprobante oficial con folio bajo el concepto `"Reconocimiento de saldo"` y forma de pago `"Traspaso"`, dejando constancia documental del cambio de titularidad.

### 4.3. Logs Locales y Scripts de Auditoría Contable

Además de las tablas en Supabase, el proyecto cuenta con herramientas locales de diagnóstico y control de calidad en el directorio raíz:

1. **`utilidades_error.log`:** Bitácora local en formato `YYYY-MM-DD HH:MM:SS | ERROR | <detalle>` donde `_log_error()` registra fallos en operaciones críticas de puntos, monedero, referidos o creación de clientes/operadoras sin interrumpir la sesión del usuario.
2. **`auditoria_saldos.py` y `auditoria_inconsistencias.csv`:** Herramienta de conciliación que compara la suma real de ingresos registrados en la tabla `pagos` contra el campo `monto_abonado` y `saldo_pendiente` de `habitaciones`, exportando cualquier discrepancia detectada a CSV para su corrección inmediata.
3. **`script_caducidad.py` y `sincronizar_puntos.py`:** Procesos de mantenimiento que auditan la antigüedad de actividad de los clientes, aplican degradaciones reglamentarias de nivel cuando corresponde y reconcilian los saldos de `clientes.puntos` contra la suma histórica en `historial_puntos`.
4. **`session.lock` y `respaldo_mas_reciente.json`:** Control de concurrencia local (evita abrir dos instancias simultáneas del ERP en la misma computadora) y respaldo JSON íntegro sincronizado con Google Drive.