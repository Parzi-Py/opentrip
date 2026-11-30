# Manual: Cómo Crear y Usar la Base de Datos Local (SQLite)

Este manual explica cómo configurar **OpenTrip ERP** para trabajar en modo **100% local (sin internet)** usando **SQLite**.

---

## ¿Cuándo usar la Base de Datos Local?
- Cuando trabajas en una sola computadora.
- Cuando no necesitas conexión a internet ni configurar un servidor externo.
- Para pruebas o demostraciones rápidas.

---

## Paso 1: Seleccionar el Modo Local
1. Abre la aplicación. En la ventana de inicio de sesión haz clic en **`🔌 Configurar BD (Local / Servidor)`** *(o dentro de la app ve a **`☰ MENÚ` → `Ajustes` → `🔌 Configurar BD (Local / Servidor)`**)*.
2. Selecciona **`Base de Datos Local (SQLite - Sin internet)`**.

---

## Paso 2: Elegir dónde guardar el archivo `.db`
- Por defecto, el sistema guarda tu base de datos en una carpeta persistente segura de Windows:
  `C:\Users\<TuUsuario>\AppData\Roaming\OpenTripERP\opentrip_local.db`
- Si deseas guardarla en otra carpeta (por ejemplo, una carpeta sincronizada o un disco externo), haz clic en **`Examinar...`**, elige la ubicación y el nombre del archivo `.db`.

---

## Paso 3: Generar las Tablas Locales
1. Haz clic en **`🛠️ Generar Tablas BD`** para crear automáticamente las **14 tablas** necesarias (`clientes`, `grupos`, `habitaciones`, `pagos`, `usuarios`, etc.) y los datos iniciales.
2. Haz clic en **`Guardar y Aplicar`**.
3. ¡Listo! Ya puedes iniciar sesión con las credenciales predeterminadas (`admin` / `adminroot`) y recordar cambiarlas al entrar.

---

## Solución a problemas comunes
- **Cambié de archivo `.db` y no aparecen mis usuarios:** Si creaste un archivo `.db` nuevo y vacío, haz clic en **`🛠️ Generar Tablas BD`** y reinicia la aplicación para que se creen los usuarios iniciales (`admin`, `asesor_1`, `asesor_2`).
- **Error de permisos al guardar `.db`:** Evita guardar la base de datos dentro de `C:\Program Files\`. Usa `AppData`, `Documentos` o una carpeta de usuario con permisos de escritura.
