# db_config.py
import os
import json
import secrets
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


APP_NAME = "OpenTrip ERP"
DEFAULT_AGENCY_NAME = "Mi Agencia de Viajes"
DEFAULT_AGENCY_ADDRESS = "Dirección de tu agencia"
DEFAULT_AGENCY_RNT = "RNT-000000"


def _directorio_datos_usuario() -> Path:
    """Retorna el directorio persistente de configuración del usuario."""
    appdata = os.getenv("APPDATA")
    if appdata:
        base = Path(appdata) / "OpenTripERP"
    else:
        base = Path.home() / ".opentrip_erp"
    base.mkdir(parents=True, exist_ok=True)
    return base


def ruta_config_conexion() -> Path:
    return _directorio_datos_usuario() / "config_conexion.json"


def obtener_master_key() -> bytes:
    """
    Obtiene o genera una clave maestra única por instalación para HMAC local.
    Nunca usa una clave hardcodeada en el código fuente.
    """
    env_key = os.getenv("OPENTRIP_MASTER_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")

    cfg = cargar_config_conexion()
    master_hex = cfg.get("master_key_hex")
    if not master_hex:
        master_hex = secrets.token_hex(32)
        cfg["master_key_hex"] = master_hex
        guardar_config_conexion(cfg)
    return bytes.fromhex(master_hex)


def cargar_config_conexion() -> dict:
    """Carga la configuración de conexión (Local SQLite vs Servidor Remoto)."""
    config_por_defecto = {
        "db_mode": os.getenv("DB_MODE", "local").strip().lower() or "local",
        "local_db_path": os.getenv("LOCAL_DB_PATH", str(_directorio_datos_usuario() / "opentrip_local.db")),
        "supabase_url": os.getenv("SUPABASE_URL", "").strip(),
        "supabase_key": os.getenv("SUPABASE_KEY", "").strip(),
        "database_url": os.getenv("DATABASE_URL", "").strip(),
        "google_drive_folder_id": os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip(),
        "configurado": False,
    }

    ruta = ruta_config_conexion()
    if ruta.exists():
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                datos = json.load(f)
            if isinstance(datos, dict):
                config_por_defecto.update({k: v for k, v in datos.items() if v is not None})
        except Exception:
            pass

    # Las variables de entorno tienen prioridad si están definidas explícitamente
    if os.getenv("DB_MODE"):
        config_por_defecto["db_mode"] = os.getenv("DB_MODE", "local").strip().lower()
    if os.getenv("LOCAL_DB_PATH"):
        config_por_defecto["local_db_path"] = os.getenv("LOCAL_DB_PATH", "").strip()
    if os.getenv("SUPABASE_URL"):
        config_por_defecto["supabase_url"] = os.getenv("SUPABASE_URL", "").strip()
    if os.getenv("SUPABASE_KEY"):
        config_por_defecto["supabase_key"] = os.getenv("SUPABASE_KEY", "").strip()
    if os.getenv("DATABASE_URL"):
        config_por_defecto["database_url"] = os.getenv("DATABASE_URL", "").strip()

    if config_por_defecto["db_mode"] not in ("local", "server"):
        config_por_defecto["db_mode"] = "local"

    return config_por_defecto


def guardar_config_conexion(nueva_config: dict) -> dict:
    """Guarda de forma persistente la configuración de conexión."""
    actual = cargar_config_conexion()
    actual.update(nueva_config)
    ruta = ruta_config_conexion()
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(actual, f, indent=2, ensure_ascii=False)
    return actual


def probar_conexion_servidor(url: str, key: str) -> tuple[bool, str]:
    """Prueba conectividad básica contra un servidor Supabase remoto."""
    url = (url or "").strip()
    key = (key or "").strip()
    if not url or not key:
        return False, "Ingresa la URL y la Key del servidor."
    try:
        from supabase import create_client
        cliente = create_client(url, key)
        cliente.table("configuracion").select("id").limit(1).execute()
        return True, "Conexión exitosa con el servidor Supabase."
    except Exception as e:
        return False, f"No se pudo conectar al servidor:\n{e}"


def ruta_schema_sql() -> Path:
    return Path(__file__).resolve().parent / "supabase_schema.sql"


def generar_tablas_bd(database_url_override: str = "") -> tuple[bool, str]:
    """
    Crea automáticamente todas las tablas necesarias si no existen:
    - En modo 'local': ejecuta DDL en SQLite e inicializa datos base.
    - En modo 'server': si hay DATABASE_URL (PostgreSQL) y driver psycopg/psycopg2,
      ejecuta supabase_schema.sql; si no, verifica si ya existen vía REST.
    """
    cfg = cargar_config_conexion()
    modo = cfg.get("db_mode", "local")

    if modo == "local":
        try:
            from local_db_adapter import asegurar_esquema_local
            from base_datos import reiniciar_conexion, inicializar_bd
            db_path = cfg.get("local_db_path") or str(_directorio_datos_usuario() / "opentrip_local.db")
            asegurar_esquema_local(db_path)
            reiniciar_conexion()
            inicializar_bd()
            return True, f"Tablas locales verificadas y creadas correctamente en:\n{db_path}"
        except Exception as e:
            return False, f"Error creando tablas locales:\n{e}"

    pg_uri = (database_url_override or cfg.get("database_url") or "").strip()
    sql_path = ruta_schema_sql()
    if pg_uri and sql_path.exists():
        sql_text = sql_path.read_text(encoding="utf-8")
        for mod_name in ("psycopg", "psycopg2"):
            try:
                mod = __import__(mod_name)
                with mod.connect(pg_uri) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql_text)
                    conn.commit()
                from base_datos import reiniciar_conexion, inicializar_bd
                reiniciar_conexion()
                inicializar_bd()
                return True, "Tablas y funciones RPC creadas exitosamente en el servidor PostgreSQL."
            except ImportError:
                continue
            except Exception as e:
                return False, f"Error ejecutando esquema SQL en el servidor:\n{e}"

    # Fallback: verificar si ya existen tablas en Supabase REST
    url = (cfg.get("supabase_url") or "").strip()
    key = (cfg.get("supabase_key") or "").strip()
    if url and key:
        ok, msg = probar_conexion_servidor(url, key)
        if ok:
            from base_datos import inicializar_bd
            inicializar_bd()
            return True, "Las tablas ya existen en el servidor y la base de datos fue inicializada."

    return (
        False,
        f"Para crear tablas automáticamente en servidor remoto, ingresa la URI de PostgreSQL (DATABASE_URL) "
        f"o ejecuta el archivo:\n{sql_path}\nen el SQL Editor de tu servidor.",
    )
