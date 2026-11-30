# Manual: Cómo Conectar la Base de Datos con Supabase o un Servidor Web

Este manual explica cómo conectar **OpenTrip ERP** a un servidor remoto en la nube (**Supabase / PostgreSQL**) para trabajar en equipo desde múltiples computadoras.

---

## Requisitos previos
1. Crea un proyecto gratuito o de pago en [Supabase](https://supabase.com) (o un servidor PostgreSQL compatible).
2. Obtén en **Project Settings → API**:
   - **Project URL** (ej. `https://tu-proyecto.supabase.co`)
   - **API Key** (`anon` / `publishable`)
3. *(Opcional)* Si deseas que la app cree todas las tablas automáticamente con 1 clic, obtén también tu **URI de PostgreSQL (`DATABASE_URL`)** en **Project Settings → Database**.

---

## Paso 1: Abrir la Configuración de Conexión
Puedes abrirla desde **dos lugares**:
- **Antes de iniciar sesión:** En la ventana de Login, haz clic en **`🔌 Configurar BD (Local / Servidor)`**.
- **Dentro de la aplicación (Admin):** Ve a **`☰ MENÚ` → `Ajustes`** y haz clic en **`🔌 Configurar BD (Local / Servidor)`**.

---

## Paso 2: Ingresar URL y Token del Servidor
1. Selecciona la opción **`Servidor Web Remoto (URL + Token / Supabase / PostgreSQL)`**.
2. Pega tu **URL del Servidor Web** (`https://...`).
3. Pega tu **Token / API Key** (puedes usar el botón **`Ver`** para comprobar que no tenga espacios extra).
4. *(Opcional)* Pega tu **URI PostgreSQL** si quieres crear tablas remotas automáticamente desde la app.
5. Haz clic en **`Probar Servidor`** para verificar la conexión.

---

## Paso 3: Crear las Tablas en el Servidor (solo la primera vez)
Si tu servidor está vacío (no tiene tablas todavía):
- **Opción Automática (si pusiste URI PostgreSQL y tienes `psycopg`/`psycopg2`):** Haz clic en **`🛠️ Generar Tablas BD`**.
- **Opción Manual (SQL Editor de Supabase):**
  1. Haz clic en **`🛠️ Generar Tablas BD`** (la app copiará automáticamente el contenido de `supabase_schema.sql` a tu portapapeles).
  2. Abre el **SQL Editor** en tu panel de Supabase, pega el script y haz clic en **Run**.
  3. Regresa a OpenTrip ERP y haz clic en **`Guardar y Aplicar`**.

---

## Configuración alternativa por archivo `.env`
También puedes copiar `.env.example` a `.env` en la carpeta del proyecto y definir:
```env
DB_MODE=server
SUPABASE_URL=https://tu-proyecto.supabase.co
SUPABASE_KEY=tu-api-key
DATABASE_URL=postgresql://postgres:password@host:5432/postgres
```

---

## Solución a problemas comunes
- **Error `Could not find the table 'public.configuracion'`:** Todavía no se han creado las tablas en Supabase. Ejecuta [supabase_schema.sql](file:///C:/Users/Jaram/.gemini/antigravity/scratch/OpenTrip-ERP/supabase_schema.sql) en el SQL Editor de Supabase.
- **Error `401 / Invalid API Key`:** Verifica que copiaste la key completa sin espacios ni saltos de línea usando el botón **`Ver`**.
