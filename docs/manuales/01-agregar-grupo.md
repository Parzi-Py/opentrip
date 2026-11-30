# Manual: Cómo Agregar un Grupo Nuevo

Este manual explica paso a paso cómo registrar un **bloqueo o salida grupal** en **OpenTrip ERP**.

---

## Paso 1: Abrir el módulo de Grupos
1. En la esquina superior izquierda, haz clic en el botón **`☰ MENÚ`**.
2. Selecciona **`Grupos y Habitaciones`**.
3. En la barra superior derecha, haz clic en **`+ Nuevo Grupo`**.

---

## Paso 2: Llenar los datos del Grupo
Se abrirá la ventana **`Nuevo Grupo +`** dividida en secciones:

1. **Datos generales del viaje:**
   - **Nombre del Grupo:** Nombre comercial de la salida (ej. *Cancún Verano 2026*).
   - **Hotel:** Nombre del hotel o propiedad principal.
   - **Fechas de Entrada y Salida:** Usa el formato `AAAA-MM-DD` o el selector de fecha.
   - **Total de Habitaciones:** Cupo total bloqueado con la operadora.
   - **Cortesías:** Cantidad de cortesías de venta y de coordinador (si aplica).
2. **Tarifas por rango de edad:**
   - Captura **Tarifa Adulto**, **Tarifa Junior**, **Tarifa Menor** y **Tarifa Infante**.
   - Ajusta los límites de edad (**Edad Infante**, **Edad Menor**, **Edad Junior**) según las políticas del hotel.
3. **Datos de Proveedor / Operadora (solo Administrador):**
   - **Operadora:** Mayorista con la que se bloqueó el grupo.
   - **Folio:** Clave de localización o confirmación.
   - **Tarifa Proveedor:** Costo neto total a pagar a la operadora.
   - **Fecha de Pago a Proveedor:** Fecha límite crítica (el módulo de **Alertas** te avisará antes de esta fecha).
   - **Estado:** Por defecto **`Activo`**.

---

## Paso 3: Guardar el Grupo
1. Revisa que el nombre del grupo y las fechas sean correctos.
2. Haz clic en **`Guardar Grupo ✓`**.
3. El nuevo grupo aparecerá inmediatamente en la tabla principal de **Grupos y Habitaciones** listo para agregarle habitaciones.

---

## Solución a problemas comunes
- **No veo el campo de Operadora o Tarifa Proveedor:** Esos campos están restringidos al rol **Administrador**. Si entraste como **Asesor**, solicita al administrador que registre los datos del proveedor.
- **El grupo no aparece después de guardar:** Haz clic en el botón de refrescar (**↻**) en la esquina superior de la vista para recargar la tabla.
