# Modelo y Diccionario de Datos — OpenTrip ERP

Este documento especifica el esquema relacional en **Supabase (PostgreSQL)**, las cardinalidades entre entidades, el significado operativo de cada columna y estado, así como las funciones almacenadas (`RPC`) y políticas de seguridad a nivel de fila (`RLS`) que protegen la integridad financiera del sistema.

---

## 1. Diagrama Entidad-Relación (DER)

El modelo gira en torno a **`habitaciones`** como unidad transaccional central (que representa tanto una reserva individual como una habitación dentro de un bloqueo grupal), conectada hacia arriba con **`clientes`** y **`grupos`**, y hacia abajo con **`pagos`** y el ecosistema de lealtad/referidos.

```mermaid
erDiagram
    CLIENTES ||--o{ HABITACIONES : "titular (id_cliente)"
    CLIENTES ||--o{ HABITACIONES : "responsable de pago (id_cliente_responsable)"
    CLIENTES ||--o{ HABITACIONES : "promotor (id_referente)"
    CLIENTES ||--o{ PAGOS : "pagador real (id_cliente_pagador)"
    CLIENTES ||--o{ HISTORIAL_PUNTOS : "acumula/canjea"
    CLIENTES ||--o{ HISTORIAL_SALDO_FAVOR : "movimientos monedero"
    CLIENTES ||--o{ REFERIDOS_LEDGER : "genera comisiones"

    GRUPOS ||--o{ HABITACIONES : "agrupa (id_grupo)"
    GRUPOS ||--o{ TARIFAS_EXTRA : "define variantes"
    GRUPOS ||--o{ PAGOS : "vincula movimientos"

    HABITACIONES ||--o{ PAGOS : "recibe abonos/egresos (id_habitacion)"
    HABITACIONES ||--o{ REFERIDOS_LEDGER : "origina bono (id_habitacion_nueva)"
    OPERADORAS ||--o{ PAGOS : "recibe egresos (id_operadora)"

    ASESORES ||--o{ METAS_ASESORES : "tiene cuotas"

    CLIENTES {
        bigint id PK
        text nombre
        text telefono
        text correo
        integer puntos
        integer puntos_historicos
        text nivel_calculado
        numeric saldo_favor
        numeric referidos_acumulado
        text nivel_referidor
        text asesor_asignado
    }

    GRUPOS {
        bigint id PK
        text nombre_grupo
        text hotel
        date fecha_entrada
        date fecha_salida
        integer total_habitaciones
        numeric tarifa_adulto
        numeric tarifa_proveedor
        date fecha_pago_proveedor
        text estado
        text operadora
        text folio
    }

    HABITACIONES {
        bigint id PK
        bigint id_grupo FK
        bigint id_cliente FK
        bigint id_cliente_responsable FK
        bigint id_referente FK
        text titular
        text acompanantes
        text juniors
        text menores
        text infantes
        numeric costo_habitacion
        numeric costo_transporte
        numeric descuento_referidos
        numeric monto_abonado
        numeric saldo_pendiente
        text estado_pago
        date fecha_limite_pago
        text asesor
        boolean viaje_cerrado
    }

    PAGOS {
        bigint id PK
        text folio
        text tipo
        text modalidad
        bigint id_habitacion FK
        bigint id_grupo FK
        bigint id_operadora FK
        bigint id_cliente_pagador FK
        text concepto
        numeric cantidad
        date fecha
        text forma_pago
        text recibo_snapshot
        text usuario_registro
    }

    REFERIDOS_LEDGER {
        bigint id PK
        bigint id_referente FK
        bigint id_habitacion_nueva FK
        numeric monto_generado
        numeric valor_base
        numeric porcentaje_aplicado
        date fecha
    }

    HISTORIAL_SALDO_FAVOR {
        bigint id PK
        bigint id_cliente FK
        bigint id_referido_ledger FK
        numeric cantidad
        text tipo
        text concepto
        date fecha
    }

    HISTORIAL_PUNTOS {
        bigint id PK
        bigint id_cliente FK
        bigint id_habitacion FK
        integer cantidad
        text motivo
        date fecha_registro
    }

    METAS_ASESORES {
        bigint id PK
        bigint id_asesor FK
        text nombre_asesor
        text periodo_tipo
        date fecha_inicio
        date fecha_fin
        numeric meta_individual
        numeric meta_grupal
        numeric meta_general
    }

    ALARMAS_PERSONALIZADAS {
        bigint id PK
        text titulo
        text tipo
        date fecha_objetivo
        text hora_turno
        integer dias_anticipacion
        numeric monto
        text asesor
        boolean completada
    }
```

---

## 2. Diccionario de Tablas Críticas

### 2.1. `clientes` (Maestro de Clientes, Lealtad y Monedero)
Almacena el perfil único de cada viajero, pagador o promotor, centralizando su balance de puntos (**Puntos de Lealtad**) y su monedero electrónico (**Saldo a Favor**).

| Columna | Tipo | Restricciones | Descripción y Reglas de Negocio |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PK, IDENTITY` | Identificador único del cliente. |
| `nombre` | `TEXT` | `NOT NULL` | Nombre completo del cliente (usado como clave de búsqueda y vinculación). |
| `telefono` / `correo` | `TEXT` | Nullable | Medios de contacto principal para recibos y enlaces de WhatsApp Web. |
| `puntos` | `INTEGER` | `DEFAULT 0` | Saldo actual de **Puntos de Lealtad** disponibles para canje (`>= 0`). |
| `puntos_historicos` | `INTEGER` | `DEFAULT 0` | Acumulado histórico de puntos ganados (nunca baja al canjear, solo por reversión o caducidad anual). |
| `nivel_calculado` | `TEXT` | `DEFAULT 'Bronce'` | Nivel de lealtad derivado de `puntos_historicos`: `Bronce` (0–60), `Plata` (61–130), `Oro` (131–320), `Platino` (321–700), `Diamante` (>700). |
| `saldo_favor` | `NUMERIC` | `DEFAULT 0.00` | Dinero disponible en monedero MXN (generado por comisiones de referidos o excedentes de descuento). |
| `referidos_acumulado` | `NUMERIC` | `DEFAULT 0.00` | Volumen histórico acumulado por recomendaciones. Define `nivel_referidor`: `Inicial` ($\le \$50\text{k}$), `Plata` ($\le \$150\text{k}$), `Oro` ($> \$150\text{k}$). |
| `asesor_asignado` | `TEXT` | Nullable | Asesor propietario del prospecto/cliente para aislamiento RBAC. |

---

### 2.2. `grupos` (Bloqueos y Salidas Grupales)
Representa un viaje grupal organizado por la agencia con inventario de habitaciones, tarifas estandarizadas por rango de edad y compromisos financieros ante una operadora mayorista.

| Columna | Tipo | Restricciones | Descripción y Reglas de Negocio |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PK, IDENTITY` | Identificador único del grupo. |
| `nombre_grupo` | `TEXT` | `NOT NULL` | Nombre comercial de la salida (ej. *"Glamping Diciembre"*). |
| `hotel` | `TEXT` | Nullable | Propiedad o destino principal del bloqueo. |
| `fecha_entrada` / `fecha_salida` | `DATE` | Nullable | Fechas oficiales de check-in y check-out del grupo. |
| `total_habitaciones` | `INTEGER` | `DEFAULT 0` | Cupo total de habitaciones bloqueadas. |
| `tarifa_adulto` / `junior` / `menor` / `infante` | `NUMERIC` | `DEFAULT 0.00` | Tarifas base por persona según rango de edad (`edad_infante`, `edad_menor`, `edad_junior`). |
| `tarifa_proveedor` | `NUMERIC` | `DEFAULT 0.00` | Costo neto total a liquidar a la operadora mayorista (base para alertas de egreso). |
| `fecha_pago_proveedor` | `DATE` | Nullable | Fecha límite crítica para pagar a la operadora antes de perder el bloqueo. |
| `estado` | `TEXT` | `DEFAULT 'Activo'` | Estado operativo del bloqueo: `'Activo'`, `'Cerrado'` o `'Cancelado'`. |
| `operadora` / `folio` | `TEXT` | Nullable | Mayorista proveedor y clave de localización del bloqueo (visible solo para Admin). |

---

### 2.3. `habitaciones` (Unidad Central de Reserva / Venta)
Es la tabla núcleo del ERP. Cada fila representa una habitación vendida (ya sea individual cuando `id_grupo IS NULL` o asignada a un grupo cuando `id_grupo IS NOT NULL`) o un servicio de solo transporte.

| Columna | Tipo | Restricciones | Descripción y Reglas de Negocio |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PK, IDENTITY` | Identificador único de la reserva/habitación. |
| `id_grupo` | `BIGINT` | `FK -> grupos.id` | `NULL` si es reserva individual; ID del grupo si pertenece a un paquete grupal. |
| `id_cliente` | `BIGINT` | `FK -> clientes.id` | Cliente titular que ocupa la habitación. |
| `id_cliente_responsable` | `BIGINT` | `FK -> clientes.id` | Cliente pagador responsable de la cuenta (permite agrupar múltiples habitaciones bajo un mismo estado de cuenta). |
| `id_referente` | `BIGINT` | `FK -> clientes.id` | Cliente promotor que recomendó la reserva (dispara descuentos internos o comisiones en monedero). |
| `titular` | `TEXT` | `NOT NULL` | Nombre del titular (se cuenta como 1 adulto en los recibos). |
| `acompanantes`, `juniors`, `menores`, `infantes` | `TEXT` | Nullable | Listas separadas por comas con nombres y edades de los pasajeros adicionales (ej. `"Ana (8 años), Luis (4 años)"`). |
| `costo_habitacion` / `costo_transporte` | `NUMERIC` | `DEFAULT 0.00` | Precio de venta al público del hospedaje y transporte adicional. |
| `descuento_referidos` | `NUMERIC` | `DEFAULT 0.00` | Bonificación aplicada automáticamente si el titular es organizador interno de grupo (15%, 50%, 75% o 100% de 1 adulto neto). |
| `monto_abonado` | `NUMERIC` | `DEFAULT 0.00` | Suma verificada de ingresos aplicados a esta habitación desde `pagos`. |
| `saldo_pendiente` | `NUMERIC` | `DEFAULT 0.00` | Deuda vigente: $\max(0, \text{costo\_habitacion} + \text{costo\_transporte} - \text{descuento\_referidos} - \text{monto\_abonado})$. |
| `estado_pago` | `TEXT` | `DEFAULT 'Pendiente'` | Texto dinámico de estatus: `'Liquidado'` (cuando `saldo_pendiente <= 0.01`) o `'$X,XXX.XX Pdt.'` (con etiqueta opcional de descuento). |
| `fecha_limite_pago` / `fecha_liquidacion` | `DATE` | Nullable | Compromiso de liquidación del cliente (calculado por defecto 22 días antes de `fecha_entrada`) y límite del hotel. |
| `frecuencia_pago` | `TEXT` | Nullable | Plan pactado: `'Único / Al Límite'`, `'Semanal'`, `'Quincenal'` o `'Mensual'`. |
| `tipo_habitacion` / `concepto_venta` | `TEXT` | Nullable | Modalidad (`'Doble'`, `'Triple'`, `'N/A - Solo Transporte'`, etc.). Permite excluir transporte en `VistaMetas`. |
| `asesor` | `TEXT` | `NOT NULL` | Nombre del asesor propietario de la venta (clave de filtrado RBAC). |
| `viaje_cerrado` | `BOOLEAN` | `DEFAULT FALSE` | `TRUE` cuando el viaje concluyó o fue cerrado manualmente en seguimiento. |

---

### 2.4. `pagos` (Libro Mayor de Flujo de Caja)
Registra todos los movimientos financieros reales de entrada y salida de dinero. Un mismo folio de ingreso (`ING-YYMMDD-XXX`) puede generar múltiples filas en `pagos` cuando un abono consolidado se distribuye en cascada entre varias habitaciones de una cuenta agrupada.

| Columna | Tipo | Restricciones | Descripción y Reglas de Negocio |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PK, IDENTITY` | Identificador único del asiento financiero. |
| `folio` | `TEXT` | `NOT NULL` | Folio consecutivo inteligente: `ING-YYMMDD-XXX` para ingresos, `EGR-YYMMDD-XXX` para egresos. |
| `tipo` | `TEXT` | `NOT NULL` | Dirección del flujo: `'Ingreso'` (abono de cliente) o `'Egreso'` (pago a operadora / gasto operativo). |
| `modalidad` | `TEXT` | Nullable | Alcance contable: `'Individual'`, `'Grupal'`, `'General'` o `'Extraordinario'` (sin reserva ligada, solo Admin). |
| `id_habitacion` | `BIGINT` | `FK -> habitaciones.id` | Habitación acreditada (en ingresos) o asociada al costo (en egresos). |
| `id_grupo` | `BIGINT` | `FK -> grupos.id` | Grupo vinculado cuando el movimiento corresponde a un paquete grupal. |
| `id_operadora` | `BIGINT` | `FK -> operadoras.id` | Proveedor receptor cuando `tipo = 'Egreso'`. |
| `id_cliente_pagador` | `BIGINT` | `FK -> clientes.id` | Cliente real que entregó el pago (puede diferir del titular de la habitación). |
| `cantidad` | `NUMERIC` | `NOT NULL` | Monto exacto del movimiento en MXN (`NUMERIC(12,2)`). |
| `forma_pago` | `TEXT` | `NOT NULL` | Medio utilizado: `'Efectivo'`, `'Transferencia'`, `'Tarjeta de Crédito'`, `'Tarjeta de Débito'`, `'Saldo a Favor'` (monedero, tope 80% del costo), `'Depósito'` o `'Tarjeta Empresarial'`. |
| `recibo_snapshot` | `TEXT` | Nullable | Objeto JSON inmutable con los datos exactos al momento del cobro (`reserva_str`, `saldo_pdt`, `asesor`, `pagador_nombre`, `id_hab_objetivo`, `modo_consolidado`) para garantizar que la reimpresión del PDF sea fiel al momento histórico. |
| `usuario_registro` | `TEXT` | Nullable | Auditoría de quién capturó el movimiento (`"Nombre (username)"`). |

---

### 2.5. Tablas de Soporte Operativo y Comercial

* **`referidos_ledger` & `historial_saldo_favor`:** Libro contable de comisiones por recomendación. Calcula tramos móviles de 365 días no retroactivos (`2.0%` hasta $\$50\text{k}$, `2.75%` de $\$50\text{k}$ a $\$200\text{k}$, y `3.5%` $> \$200\text{k}$). En `historial_saldo_favor`, la columna `tipo` admite `'Credito'`, `'Debito'` y `'Reversion'`.
* **`historial_puntos`:** Bitácora de movimientos de **Puntos de Lealtad** (`cantidad` positiva por reservas/bonos de 10 pts por referido; negativa por canjes o caducidad).
* **`metas_asesores`:** Cuotas comerciales por asesor o globales (`nombre_asesor = 'Global'`) con desglose en `meta_individual`, `meta_grupal` y `meta_general` delimitadas por `fecha_inicio` y `fecha_fin`.
* **`alarmas_personalizadas`:** Recordatorios operativos creados por asesores o administradores.
  * `tipo`: `'Pago'`, `'Salida'`, `'Cobro'`, `'Recordatorio'`.
  * `dias_anticipacion`: Entero de días previos para mostrar la alerta (`0`, `1`, `3`, `7`) o **`-1`** como bandera especial para *"Siempre visible hasta completar"*.
  * `completada`: `FALSE` (activa en feed) / `TRUE` (archivada).

---

## 3. Lógica en Base de Datos: RPCs y Seguridad (RLS)

Para evitar condiciones de carrera, desincronización de saldos o manipulaciones parciales desde el cliente de escritorio, las operaciones críticas están encapsuladas en funciones almacenadas (`RPC`) dentro de PostgreSQL:

### 3.1. `rpc_registrar_ingreso`
Registra un ingreso de forma **atómica (ACID)**, distribuye el monto entre una o varias habitaciones (si se activó el modo consolidado de cuenta agrupada) y actualiza `monto_abonado`, `saldo_pendiente` y `estado_pago` en una sola transacción.

* **Parámetros de Entrada:**
  * `p_folio` (`TEXT`): Folio generado (`ING-YYMMDD-XXX`).
  * `p_monto` (`NUMERIC` / `TEXT`): Importe total cobrado.
  * `p_forma_pago` (`TEXT`): Método de pago seleccionado.
  * `p_fecha` (`DATE`): Fecha efectiva del abono (`YYYY-MM-DD`).
  * `p_concepto` (`TEXT`): Concepto del recibo.
  * `p_es_extraordinario` (`BOOLEAN`): `TRUE` si no está ligado a una reserva.
  * `p_id_hab_principal` (`BIGINT`, opcional): Habitación objetivo prioritaria.
  * `p_id_grupo` (`BIGINT`, opcional): ID del grupo si aplica.
  * `p_ids_habitaciones` (`BIGINT[]`, opcional): Lista ordenada de habitaciones a abonar en cascada.
  * `p_id_cliente_payer` (`BIGINT`, opcional): ID del cliente pagador real.
  * `p_asesor` (`TEXT`, opcional): Asesor asociado.
  * `p_recibo_snapshot` (`TEXT`, opcional): JSON inmutable para reconstrucción de recibos PDF.
* **Salida:** Ejecución transaccional (`VOID` / estado HTTP `200`). Si ocurre cualquier error en alguna habitación, revierte toda la operación (`ROLLBACK`).

### 3.2. `eliminar_pago_transaccional_rpc`
Revierte por completo un movimiento financiero identificado por su folio, eliminando todas las filas asociadas en `pagos` (incluyendo abonos divididos en múltiples habitaciones) y recalculando inmediatamente los saldos pendientes de las habitaciones afectadas.

* **Parámetros de Entrada:**
  * `p_folio` (`TEXT`): Folio único del movimiento a revertir (ej. `'ING-261124-001'`).
* **Salida:** Revierte saldos en `habitaciones` y elimina registros en `pagos` de forma atómica.

### 3.3. `eliminar_entidad_operativa_rpc`
Ejecuta el borrado en cascada seguro de una habitación o de un cliente completo, limpiando sus pagos, puntos y registros en `referidos_ledger` sin dejar registros huérfanos.

* **Parámetros de Entrada:**
  * `p_tipo` (`TEXT`): Tipo de entidad a eliminar (`'habitacion'` o `'cliente'`).
  * `p_id` (`BIGINT`): Identificador numérico de la entidad.
* **Salida (`JSONB` / `DICT`):** Retorna `{"grupos_afectados": [id1, id2, ...]}` para que la capa de servicio invoque `Utilidades.sincronizar_descuentos_grupo(gid)` y recalcule los descuentos por volumen del grupo restante.

### 3.4. Políticas de Seguridad a Nivel de Fila (RLS)
El sistema implementa un modelo híbrido de seguridad (**Zero Trust en Servidor + RBAC en Cliente**):

1. **Tablas Operativas (`habitaciones`, `pagos`, `clientes`, `grupos`):** Protegidas mediante políticas RLS en Supabase. Cuando PostgREST rechaza una operación no autorizada (códigos PostgreSQL `42501`, `PGRST301`, HTTP `401`/`403`), `FinanzasService._ejecutar_seguro()` captura la excepción y la transforma en `PermisoDenegadoError`.
2. **Aislamiento por Rol (`SessionManager`):**
   * **Administrador (`es_admin() == True`):** Acceso global sin restricciones a todos los asesores, egresos a operadoras, ingresos extraordinarios, edición de operadoras/folios y eliminación de clientes.
   * **Asesor (`es_asesor() == True`):** Todas las consultas agregan filtros explícitos (`.eq("asesor", SessionManager.nombre_asesor)` o joins `!inner` en `pagos`), bloqueando la lectura o modificación de carteras de otros vendedores.
3. **Tabla `alarmas_personalizadas`:** Configurada con RLS habilitado y política explícita de acceso para roles `anon` y `authenticated` (`USING (true) WITH CHECK (true)`), delegando el filtrado por asesor a la capa de aplicación para evitar bloqueos `401/403` durante el alta rápida de recordatorios.