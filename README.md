# OpenTrip ERP

Sistema de gestión integral **Open Source** (licencia MIT) para agencias de viajes, desarrollado en Python con **CustomTkinter**.

Diseñado con una interfaz ergonómica en **modo oscuro (paleta Verde Esmeralda & Amarillo Dorado)** y arquitectura de base de datos dual: funciona **100% local con SQLite** (sin internet ni configuración externa) o conectado a un **servidor remoto Supabase / PostgreSQL**.

---

## Características Principales

- **Base de Datos Dual (Local o Servidor):**
  - **Modo Local (SQLite):** Cero configuración externa; ideal para pruebas, uso individual o trabajo sin conexión.
  - **Modo Servidor (Supabase / PostgreSQL):** Operación multiusuario en tiempo real en la nube.
  - Selector visual integrado desde la pantalla de inicio de sesión o en **Configuración → Configurar BD (Local / Servidor)**, además de soporte para variables de entorno (`.env`).
- **Módulos Operativos:**
  - **Clientes y Reservas Individuales:** Directorio de viajeros, programa de lealtad (puntos y niveles), monedero de saldo a favor y referidos.
  - **Grupos y Bloqueos:** Control de salidas grupales, tarifas por rango de edad, cortesías y pagos a operadoras mayoristas.
  - **Finanzas y Caja:** Registro transaccional de ingresos/egresos, abonos consolidados, estados de cuenta y emisión de recibos PDF con código QR.
  - **Alertas y Cobranza:** Seguimiento de pagos a operadoras, cobros a clientes, salidas/retornos y alarmas personalizadas.
  - **Metas y Reportes:** Proyecciones comerciales por asesor y exportación a Excel (`.xlsx`).
  - **Seguridad RBAC:** Roles de Administrador y Asesor con hash PBKDF2-HMAC-SHA256 (600,000 iteraciones).

---

## Instalación y Uso Rápido

1. **Clona o descarga el repositorio:**
   ```bash
   git clone <url-del-repositorio>
   cd OpenTrip-ERP
   ```

2. **Crea un entorno virtual e instala dependencias:**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate  # Windows
   pip install -r requirements.txt
   ```

3. **(Opcional) Configura `.env`:**
   Copia `.env.example` a `.env` si deseas definir `DB_MODE=server` con tu propio proyecto Supabase, o déjalo en modo `local` por defecto.
   ```bash
   copy .env.example .env
   ```

4. **Ejecuta la aplicación:**
   ```bash
   python main.py
   ```
   *(O `python splash.py` para iniciar con la pantalla de carga).*

---

## Credenciales Iniciales Predeterminadas

La primera vez que se ejecuta la aplicación se crean automáticamente los siguientes usuarios para facilitar el acceso inicial:

| Rol | Usuario | Contraseña inicial |
| :--- | :--- | :--- |
| **Administrador** | `admin` | `adminroot` |
| **Asesor 1** | `asesor_1` | `asesor_1` |
| **Asesor 2** | `asesor_2` | `asesor_2` |

> **Aviso de Seguridad:** Al iniciar sesión por primera vez con una contraseña predeterminada, el sistema mostrará un mensaje recordatorio para cambiarla. Es **responsabilidad personal de cada usuario o administrador** modificar estas credenciales iniciales antes de usar la aplicación en producción.

---

## Sistema de Puntos de Lealtad y Referidos

OpenTrip ERP integra un motor automático de lealtad y comisiones por recomendación (sin autorreferidos):

- **Puntos de Lealtad:**
  - Acumula **1 punto por cada `$1,000` MXN** en costo de habitación y **`+10 puntos`** por cada habitación referida válida.
  - Calcula automáticamente el nivel del cliente según su histórico: **Bronce** (`0–60`), **Plata** (`61–130`), **Oro** (`131–320`), **Platino** (`321–700`) y **Diamante** (`>700`).
- **Motor de Referidos (2 modalidades):**
  - **Descuento Interno Grupal (organizador que viaja):** Si el promotor también tiene habitación en el mismo grupo, recibe **15%** (`3–5` habs.), **50%** (`6–10` habs.), **75%** (`11–14` habs.) o **100%** (`≥15` habs.) sobre 1 adulto neto.
  - **Monedero de Saldo a Favor (promotor externo / individual):** Acredita comisiones en dinero real por tramos móviles de 365 días (**2.00%** hasta `$50k`, **2.75%** de `$50k` a `$200k` y **3.50%** `>$200k`), utilizable en pagos con un tope máximo del **80%** por reserva.

---

## Manuales de Usuario

Consulta las guías paso a paso en `docs/manuales/`:
- [01 — Agregar un Grupo](docs/manuales/01-agregar-grupo.md)
- [02 — Agregar una Habitación en Grupo](docs/manuales/02-agregar-habitacion-en-grupo.md)
- [03 — Agregar un Cliente Nuevo](docs/manuales/03-agregar-cliente.md)
- [04 — Agregar una Reserva Individual](docs/manuales/04-agregar-reserva-individual.md)
- [05 — Conectar con Supabase o Servidor Web](docs/manuales/05-conectar-bd-supabase-servidor.md)
- [06 — Crear y Usar Base de Datos Local (SQLite)](docs/manuales/06-crear-bd-local.md)
- [07 — Respaldos Automáticos, Google Drive y Restauración](docs/manuales/07-respaldos-y-restauracion.md)
- [08 — Sistema de Puntos de Lealtad y Referidos](docs/manuales/08-puntos-y-referidos.md)

---

## Requisitos Opcionales

- **Recibos PDF:** Requiere `wkhtmltopdf` instalado en el sistema (para convertir `plantilla_recibo.html` a PDF mediante `pdfkit`).
- **Respaldos en Google Drive:** Coloca tu propio `credentials.json` de Google Cloud OAuth2 en la raíz y define `GOOGLE_DRIVE_FOLDER_ID` en `.env` si deseas subir respaldos a Drive.

---

## Licencia

Distribuido bajo la licencia **MIT**. Consulta [LICENSE](LICENSE) para más información.
