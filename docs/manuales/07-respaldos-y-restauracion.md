# Manual: Respaldos Automáticos, Google Drive y Restauración

Este manual explica **dónde se guardan los respaldos automáticamente**, cómo conectar tu **cuenta de Google Drive** y cómo **restaurar un respaldo** en caso de emergencia o cambio de equipo.

---

## 1. ¿Dónde se guardan los respaldos automáticamente?

Cuando inicias sesión con rol **Administrador**, OpenTrip ERP realiza respaldos de forma automática en **dos ubicaciones**:

### A) Respaldo Local Automático (`respaldo_mas_reciente.json`)
- **Ubicación exacta:** En la **carpeta raíz del programa** (donde está `main.py`, o al lado del `.exe` si está compilado):
  `...\OpenTrip-ERP\respaldo_mas_reciente.json`
- **Cuándo se guarda automáticamente:**
  1. **Al cerrar la aplicación** (cuando cierras la ventana como Administrador, aparece el aviso *"Sincronizando respaldo local..."* y sobrescribe `respaldo_mas_reciente.json` con toda tu base de datos actual).
  2. **De forma programada:**
     - **Lunes a Viernes a las `18:45`**
     - **Sábados a las `13:45`**
     - Si la computadora estuvo apagada a esa hora, al abrir la app después de esa hora ese mismo día, detecta que faltó el respaldo del día (revisando `ultimo_respaldo.txt`) y lo ejecuta automáticamente.

### B) Respaldo Automático en Google Drive (Carpeta `Respaldos OpenTrip`)
- Si conectaste tu cuenta de Google Drive, en los mismos horarios programados (**L–V 18:45** y **Sáb 13:45**) la app sube un archivo con fecha y hora:
  `Respaldo_OpenTrip_AAAA-MM-DD_HH-MM.json`
- **Ubicación en tu Google Drive:** Dentro de una carpeta llamada **`Respaldos OpenTrip`** (la app la crea automáticamente en tu Drive si no existe).

---

## 2. Cómo conectar tu cuenta de Google Drive
1. Inicia sesión como **Administrador**.
2. Ve a **`☰ MENÚ` → `Ajustes`**.
3. Haz clic en **`🔗 Conectar Cuenta de Google (Drive)`**.
4. Si es la primera vez, selecciona tu archivo `credentials.json` (credenciales OAuth2 de tipo *Desktop App* descargadas de Google Cloud Console).
5. Se abrirá tu navegador para iniciar sesión con tu cuenta de Google y autorizar el acceso.
6. Al finalizar, la app buscará la carpeta **`Respaldos OpenTrip`** en tu Drive (o la creará automáticamente si no existe) y mostrará el estado **`Conectado · Carpeta: Respaldos OpenTrip`**.

---

## 3. Cómo hacer un Respaldo Manual
1. Ve a **`☰ MENÚ` → `Ajustes`**.
2. Haz clic en **`☁️ Realizar Respaldo Manual`**.
3. El sistema exportará toda la base de datos y la subirá a la carpeta **`Respaldos OpenTrip`** en Google Drive.

---

## 4. Cómo Cargar / Restaurar un Respaldo (`.json`)
Si necesitas recuperar tu información desde `respaldo_mas_reciente.json` o desde un archivo descargado de Google Drive:

1. Ve a **`☰ MENÚ` → `Ajustes`**.
2. Haz clic en **`➕ Restaurar / Subir Respaldo`**.
3. Selecciona el archivo `.json` de respaldo (por ejemplo, `respaldo_mas_reciente.json` o `Respaldo_OpenTrip_....json`).
4. Confirma la advertencia (**"⚠️ ¡Peligro: Sobrescribir!"**).
5. Espera a que termine el proceso; la app inyectará todas las tablas (`configuracion`, `asesores`, `clientes`, `grupos`, `habitaciones`, `pagos`, `alarmas_personalizadas`, etc.) en tu base de datos activa (Local o Servidor) y actualizará las vistas.

---

## Solución a problemas comunes
- **Falta `credentials.json` al conectar Google Drive:** Debes crear credenciales OAuth2 (*Aplicación de escritorio*) en Google Cloud Console con la API de **Google Drive** habilitada y descargar el JSON.
- **No se hacen respaldos automáticos:** Los respaldos automáticos solo se ejecutan cuando la sesión activa pertenece a un usuario con rol **Administrador**.
