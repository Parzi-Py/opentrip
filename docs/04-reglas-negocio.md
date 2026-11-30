# Reglas de Negocio y Flujos Críticos — OpenTrip ERP

Este documento detalla la lógica financiera, las fórmulas matemáticas exactas, el ciclo de vida operativo, las validaciones de bloqueo y el tratamiento de excepciones que gobiernan el comportamiento interno de **OpenTrip ERP**.

---

## 1. Fórmulas y Cálculos Financieros

Para evitar errores de redondeo propios del punto flotante en Python, el núcleo financiero (`servicios/finanzas_service.py` / clase `Moneda`) opera en aritmética exacta de coma fija (`Decimal`) redondeada a 2 decimales bajo el estándar bancario `ROUND_HALF_UP`.

### 1.1. Cálculo de Saldos y Estatus de Habitación
Cada habitación (individual o grupal) determina su adeudo vigente mediante la ecuación:

$$\text{Costo Neto Habitación} = \max\left(0.00,\; \text{costo\_habitacion} + \text{costo\_transporte} - \text{descuento\_referidos}\right)$$

$$\text{Saldo Pendiente} = \max\left(0.00,\; \text{Costo Neto Habitación} - \text{monto\_abonado}\right)$$

* **Criterio de Liquidación:** Una habitación se considera pagada en su totalidad cuando $\text{Saldo Pendiente} \le \$0.01\text{ MXN}$ (tolerancia de un centavo para evitar residuos decimales), asignando automáticamente el texto `"Liquidado"` en `estado_pago`.
* **Fecha Límite de Pago al Cliente:** Al capturar una fecha de salida (`fecha_entrada`), el sistema calcula por defecto la fecha compromiso de liquidación exactamente **22 días naturales antes del viaje**:

$$\text{Fecha Límite Cliente} = \text{Fecha Entrada} - 22\text{ días}$$

### 1.2. Planes de Pago Periódicos
Cuando se pacta una frecuencia de cobro (`Semanal`, `Quincenal` o `Mensual`), `Utilidades.calcular_plan_pagos()` calcula los periodos disponibles entre la fecha actual ($F_{\text{ini}}$) y la fecha límite ($F_{\text{lim}}$, ajustada a $+7$ días si $F_{\text{lim}} \le F_{\text{ini}}$):

$$N_{\text{periodos}} = \max\left(1,\; \left\lfloor \frac{\text{Días Disponibles}}{\text{Intervalo}} \right\rfloor\right), \quad \text{Cuota Sugerida} = \frac{\text{Saldo Pendiente}}{N_{\text{periodos}}}$$

Donde $\text{Intervalo} \in \{7, 15, 30\}$ días según la frecuencia seleccionada.

### 1.3. Motor de Referidos (Reglas *Empire Vision*)
El sistema distingue dos modalidades de recomendación, excluyendo siempre los autorreferidos ($\text{id\_referente} = \text{id\_cliente}$):

#### A. Descuento Interno Grupal (Organizador que viaja en el grupo)
Aplica **únicamente** cuando el cliente promotor (`id_referente`) también tiene una habitación reservada dentro del mismo grupo (`id_grupo`). Se calcula sobre la tarifa neta de **1 persona adulta** ($\text{Base Neta} = \max(0,\; \text{tarifa\_adulto} - \text{costo\_transporte})$) según el número de habitaciones referidas ($H_{\text{ref}}$):

| Habitaciones Referidas ($H_{\text{ref}}$) | Porcentaje de Descuento |
| :--- | :---: |
| $3 \le H_{\text{ref}} \le 5$ | $15\%$ |
| $6 \le H_{\text{ref}} \le 10$ | $50\%$ |
| $11 \le H_{\text{ref}} \le 14$ | $75\%$ |
| $H_{\text{ref}} \ge 15$ | $100\%$ |

* El descuento se aplica directamente a la habitación del referente. Si el cliente ya había realizado abonos previos y la resta $(\text{Costo Total} - \text{Descuento} - \text{Abonado}) < 0$, el excedente absoluto se transfiere automáticamente a su monedero (`clientes.saldo_favor`).

#### B. Saldo a Favor Externo (Promotor que no viaja en la reserva)
Aplica en reservas individuales o cuando el referente no viaja en el grupo. Utiliza una **escala móvil acumulada de 365 días NO retroactiva** (calculada por tramos marginales sobre el costo total de la nueva reserva sin alterar liquidaciones pasadas):

* **Tramo 1 (Socio Plata — $\$0$ a $\$50,000$ acumulados en 365 días):** $2.00\%$
* **Tramo 2 (Socio Oro — $\$50,000.01$ a $\$200,000$ acumulados en 365 días):** $2.75\%$
* **Tramo 3 (Socio Platino — $> \$200,000$ acumulados en 365 días):** $3.50\%$

### 1.4. Programa de Lealtad (`Puntos de Lealtad`)
* **Acumulación por Compra:** Al crear una reserva nueva se acredita $\lfloor \text{Costo Habitacion} / 1000 \rfloor$ puntos (1 punto por cada $\$1,000\text{ MXN}$).
* **Bono Universal por Referido:** Cada habitación referida válida otorga **$+10\text{ puntos}$** al promotor (tanto en modalidad grupal como individual).
* **Niveles Calculados (`puntos_historicos`):**
  * **Bronce:** $0 \text{ a } 60\text{ pts}$
  * **Plata:** $61 \text{ a } 130\text{ pts}$
  * **Oro:** $131 \text{ a } 320\text{ pts}$
  * **Platino:** $321 \text{ a } 700\text{ pts}$
  * **Diamante:** $> 700\text{ pts}$

### 1.5. Metas Comerciales, Proyección *Run-Rate* y Exclusiones
En el tablero ejecutivo (`vistas/vista_metas.py`), los KPIs siguen reglas estrictas para evitar distorsiones:

1. **Exclusión Absoluta de Transporte:** Toda reserva identificada como `"Solo Transporte"` (por hotel, `tipo_habitacion = 'N/A - Solo Transporte'`, `concepto_venta = 'Solo Transporte'` o presencia de transporte sin hotel) **se excluye** de los KPIs, gráficas *Run-Rate*, alertas de pipeline y cuotas de asesores. En la exportación a Excel se separa en una segunda pestaña (`"Transporte (Excluido)"`).
2. **Cálculo de Venta Real:** Se toma $\text{saldo\_pendiente} + \text{monto\_abonado}$ (o `costo_habitacion` si ambos son cero). *No* se resta `costo_transporte` de esa suma, ya que en habitaciones grupales `saldo_pendiente` no incluye transporte y restarlo subestimaría la venta real.
3. **Ritmo de Avance (*Pacing*) y Proyección:**
   $$\text{Velocidad Diaria} = \frac{\text{Total Vendido}}{\text{Día Actual}}, \quad \text{Proyección Cierre} = \text{Velocidad Diaria} \times \text{Días Totales}$$
   $$\text{Run-Rate Requerido} = \frac{\max(0,\; \text{Meta} - \text{Total Vendido})}{\max(1,\; \text{Días Restantes})}$$

---

## 2. Ciclo de Vida de una Operación

El flujo operativo completo de una reserva desde su captación hasta su cierre contable sigue seis etapas secuenciales:

```
[1. Alta Cliente] ──► [2. Creación Reserva] ──► [3. Abonos / Cascada]
                                                         │
[6. Cierre Viaje] ◄── [5. Pre-Viaje / Retorno] ◄── [4. Liquidación]
```

1. **Registro / Vinculación del Cliente (`VistaClientes` / `VistaGrupos`):** Se busca o crea el perfil del titular y, opcionalmente, del `responsable de pago` (cuando una misma persona paga múltiples habitaciones) y del `referidor`.
2. **Creación de la Reserva (`habitaciones`):**
   * Se capturan fechas, pasajeros desglosados (titular + acompañantes, juniors, menores, infantes), tarifa y frecuencia de pago.
   * Si se captura un **abono inicial $> \$0$**, el sistema genera automáticamente un registro en `pagos` con folio `ING-YYMMDD-XXX`, congela el `recibo_snapshot` (incluyendo el conteo de pasajeros) y ofrece imprimir el recibo PDF.
   * Si pertenece a un grupo o tiene referidor, se ejecuta la sincronización idempotente de descuentos y puntos.
3. **Gestión de Abonos y Flujo de Caja (`VistaFinanzas`):**
   * Los abonos posteriores pueden aplicarse a **una habitación específica** o distribuirse en **cascada sobre toda la cuenta agrupada** (marcando *"Aplicar excedente a toda la cuenta agrupada"*).
   * Paralelamente, el Administrador registra los **egresos** (`EGR-YYMMDD-XXX`) hacia la operadora mayorista vinculada al grupo o habitación.
4. **Monitoreo de Alertas y Liquidación (`VistaAlertas`):**
   * El sistema alerta automáticamente sobre vencimientos de pago a operadoras, cuotas vencidas/próximas de clientes y alarmas personalizadas creadas por el asesor.
   * Al cubrirse el saldo restante, el estado cambia a `"Liquidado"`.
5. **Seguimiento Operativo (`SALIDA` y `REGRESO`):**
   * En las fechas cercanas al check-in, se activa la alerta de **Salida** con botón directo a WhatsApp Web; al confirmarse, se etiqueta `[CONTACTADO SALIDA]`.
   * Tras la fecha de check-out, se activa la alerta de **Regreso** para encuesta de satisfacción post-viaje.
6. **Cierre del Expediente:** Al marcar el regreso como contactado (o activar manualmente el interruptor de cierre), `viaje_cerrado` pasa a `TRUE` y se inserta `[VIAJE CERRADO]` en `notas`, retirando la reserva de las alertas activas.

---

## 3. Validaciones y Bloqueos del Sistema

El ERP impone candados operativos y contables para impedir inconsistencias:

| Regla / Bloqueo | Condición que lo Activa | Comportamiento del Sistema |
| :--- | :--- | :--- |
| **Bloqueo de Sobre-abono** | `monto > saldo_maximo_permitido` | Impide registrar ingresos superiores al saldo pendiente de la habitación (o de la cuenta agrupada si está activo el modo consolidado). |
| **Tope de Monedero (80%)** | `forma_pago == "Saldo a Favor"` y `monto > 0.80 * costo_total` | Por política de la agencia, limita el pago con monedero a un máximo del **80% del valor total del viaje** (el 20% restante debe cubrirse con dinero real) y ajusta automáticamente el campo al tope permitido. |
| **Validación de Fondos en Monedero** | `forma_pago == "Saldo a Favor"` y `monto > saldo_favor` | Bloquea la transacción si el pagador seleccionado no tiene saldo suficiente en su monedero. |
| **Exclusividad de Modalidad** | Selección entre `"Solo Hotel"` y `"Solo Transporte"` | Deshabilita y limpia el campo opuesto para evitar reservas híbridas mal clasificadas en reportes y metas. |
| **Protección de Abonos en Edición** | Edición de una reserva existente (`es_edicion == True`) | Bloquea el campo `monto_abonado` como **solo lectura**; todo cambio financiero debe pasar obligatoriamente por `VistaFinanzas` para dejar rastro en `pagos`. |
| **Bloqueo de Borrado con Pagos (RBAC)** | Asesor intenta eliminar una habitación con `monto_abonado > 0` | Deniega la operación y exige intervención de un Administrador para garantizar la reversión contable. |
| **Control de Instancia Única** | Apertura de un segundo ejecutable en la misma PC | `session.lock` detecta el proceso activo y bloquea la duplicidad de ventanas. |

---

## 4. Manejo de Excepciones (Cancelaciones, Reversiones y Saldos a Favor)

### 4.1. Reversión y Eliminación de Movimientos Financieros
Cuando se elimina un ingreso o egreso desde `VistaFinanzas` (`eliminar_pago_transaccional_rpc`):
1. Se localizan **todas** las filas que comparten ese `folio` (vital cuando un abono consolidado se dividió entre varias habitaciones).
2. Se descuentan los montos abonados y se restauran los saldos pendientes de cada habitación afectada en una transacción atómica.
3. Si el folio pertenecía a un grupo, se ejecuta `Utilidades.sincronizar_descuentos_grupo(id_grupo)` para recalcular los descuentos internos de organizador en caso de que el movimiento hubiera afectado balances.
4. Se invalida toda la caché operativa en RAM (`CacheManager.invalidar_todo_operativo()`).

### 4.2. Cancelación o Desvinculación de Habitaciones y Referidos
* **Eliminación Atómica (`eliminar_entidad_operativa_rpc`):** Al borrar una habitación o cliente, la base de datos elimina en cascada sus pagos, movimientos de puntos y registros de `referidos_ledger`, devolviendo la lista de `grupos_afectados`. Acto seguido, el sistema recalcula los descuentos del grupo restante (por ejemplo, si el grupo baja de 6 a 5 habitaciones referidas, el descuento del organizador se ajusta automáticamente del $50\%$ al $15\%$).
* **Reversión de Referidos (`revertir_referido_habitacion`):** Si a una habitación se le quita el `id_referente` o se elimina, el sistema resta los puntos otorgados (`-10 pts`, recalculando el nivel de lealtad) y registra un asiento negativo con `tipo = 'Reversion'` en `historial_saldo_favor` para descontar la comisión del monedero del promotor.

### 4.3. Traspasos de Saldo y Reasignaciones de Titular
Cuando un cliente cancela su participación pero cede su saldo a otro viajero o reserva, el sistema utiliza `Utilidades.generar_recibo_reasignacion_pdf()`, emitiendo un comprobante oficial con concepto `"Reconocimiento de saldo"` y forma de pago `"Traspaso"`, documentando explícitamente el titular anterior y el titular receptor sin alterar el arqueo de efectivo del día.