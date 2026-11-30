# auth_manager.py
import os
import sys
import json
import time
import uuid
import hmac
import base64
import hashlib
import secrets
import sqlite3
import getpass
import platform
import threading
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw

from estilos import COLORES, GestorFuentes
from base_datos import supabase
from cache_manager import CacheManager
from db_config import obtener_master_key, cargar_config_conexion

try:
    from cryptography.fernet import Fernet
    HAS_FERNET = True
except ImportError:
    HAS_FERNET = False


def _obtener_ruta_persistente(nombre_archivo: str) -> str:
    """Obtiene la ruta persistente usando Utilidades o fallback seguro al directorio raíz."""
    try:
        from utilidades import Utilidades
        return Utilidades.ruta_datos_persistentes(nombre_archivo)
    except Exception:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_dir, nombre_archivo)


# =====================================================================
# 1. MOTOR CRIPTOGRÁFICO (OWASP PBKDF2-HMAC-SHA256 & HARDWARE BINDING)
# =====================================================================
class CriptoSegura:
    ITERACIONES_PBKDF2 = 600_000
    LONGITUD_SAL = 32  # 256 bits
    ALFABETO_SEGURO = (
        "ABCDEFGHJKLMNPQRSTUVWXYZ"
        "abcdefghijkmnopqrstuvwxyz"
        "23456789"
        "!@#$%^&*-_=+?"
    )
    _CLAVE_FIRMA_RBAC = hashlib.sha256(obtener_master_key()).digest()

    @classmethod
    def generar_salt(cls) -> str:
        return os.urandom(cls.LONGITUD_SAL).hex()

    @classmethod
    def hashear_password(cls, password: str, salt_hex: str) -> str:
        salt_bytes = bytes.fromhex(salt_hex)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt_bytes,
            cls.ITERACIONES_PBKDF2,
            dklen=32
        )
        return dk.hex()

    @classmethod
    def verificar_password(cls, password_plana: str, hash_esperado: str, salt_hex: str) -> bool:
        try:
            hash_calculado = cls.hashear_password(password_plana, salt_hex)
            return hmac.compare_digest(hash_calculado, hash_esperado)
        except Exception:
            return False

    @classmethod
    def firmar_rol(cls, username: str, rol: str, password_hash: str) -> str:
        mensaje = f"{username.strip().lower()}|{rol.strip().lower()}|{password_hash}".encode("utf-8")
        return hmac.new(cls._CLAVE_FIRMA_RBAC, mensaje, hashlib.sha256).hexdigest()

    @classmethod
    def verificar_firma_rol(cls, registro: dict) -> bool:
        try:
            username = str(registro.get("username") or "").strip().lower()
            rol = str(registro.get("rol") or "").strip().lower()
            password_hash = str(registro.get("password_hash") or "")
            firma_guardada = str(registro.get("rol_hmac") or "")

            if not username or rol not in ("admin", "asesor") or not password_hash or not firma_guardada:
                return False

            firma_esperada = cls.firmar_rol(username, rol, password_hash)
            return hmac.compare_digest(firma_guardada, firma_esperada)
        except Exception:
            return False

    @classmethod
    def generar_password_robusta(cls, longitud: int = 16) -> str:
        longitud = max(16, longitud)
        mayus = "ABCDEFGHJKLMNPQRSTUVWXYZ"
        minus = "abcdefghijkmnopqrstuvwxyz"
        digitos = "23456789"
        simbolos = "!@#$%^&*-_=+?"

        while True:
            pwd = [
                secrets.choice(mayus),
                secrets.choice(mayus),
                secrets.choice(minus),
                secrets.choice(minus),
                secrets.choice(digitos),
                secrets.choice(digitos),
                secrets.choice(simbolos),
                secrets.choice(simbolos),
            ]
            pwd += [secrets.choice(cls.ALFABETO_SEGURO) for _ in range(longitud - len(pwd))]
            secrets.SystemRandom().shuffle(pwd)
            candidata = "".join(pwd)
            if (any(c in mayus for c in candidata)
                    and any(c in minus for c in candidata)
                    and any(c in digitos for c in candidata)
                    and any(c in simbolos for c in candidata)):
                return candidata

    @classmethod
    def generar_token_sesion(cls) -> tuple[str, str]:
        token_raw = secrets.token_urlsafe(64)
        token_hash = hashlib.sha256(token_raw.encode("utf-8")).hexdigest()
        return token_raw, token_hash

    @classmethod
    def hashear_token(cls, token_raw: str) -> str:
        return hashlib.sha256(token_raw.encode("utf-8")).hexdigest()

    @classmethod
    def _derivar_clave_maquina(cls) -> bytes:
        try:
            usuario_so = getpass.getuser()
        except Exception:
            usuario_so = os.environ.get("USERNAME", "opentrip_user")

        nodo_hw = f"{uuid.getnode()}|{platform.node()}|{usuario_so}|OpenTrip_ERP_v1"
        salt_fija_maquina = hashlib.sha256(obtener_master_key()).digest()
        return hashlib.pbkdf2_hmac("sha256", nodo_hw.encode("utf-8"), salt_fija_maquina, 150_000, dklen=32)

    @classmethod
    def cifrar_payload_local(cls, datos: dict) -> bytes:
        raw_bytes = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        clave_32 = cls._derivar_clave_maquina()

        if HAS_FERNET:
            f = Fernet(base64.urlsafe_b64encode(clave_32))
            return f.encrypt(raw_bytes)
        else:
            nonce = os.urandom(16)
            keystream = hashlib.pbkdf2_hmac("sha256", clave_32, nonce, 10_000, dklen=len(raw_bytes))
            cifrado = bytes(a ^ b for a, b in zip(raw_bytes, keystream))
            mac = hmac.new(clave_32, nonce + cifrado, hashlib.sha256).digest()
            return base64.urlsafe_b64encode(nonce + mac + cifrado)

    @classmethod
    def descifrar_payload_local(cls, token_cifrado: bytes) -> dict | None:
        try:
            clave_32 = cls._derivar_clave_maquina()
            if HAS_FERNET:
                f = Fernet(base64.urlsafe_b64encode(clave_32))
                plano = f.decrypt(token_cifrado)
                return json.loads(plano.decode("utf-8"))
            else:
                raw = base64.urlsafe_b64decode(token_cifrado)
                nonce, mac_guardado, cifrado = raw[:16], raw[16:48], raw[48:]
                mac_calculado = hmac.new(clave_32, nonce + cifrado, hashlib.sha256).digest()
                if not hmac.compare_digest(mac_guardado, mac_calculado):
                    return None
                keystream = hashlib.pbkdf2_hmac("sha256", clave_32, nonce, 10_000, dklen=len(cifrado))
                plano = bytes(a ^ b for a, b in zip(cifrado, keystream))
                return json.loads(plano.decode("utf-8"))
        except Exception:
            return None


# =====================================================================
# 2. GESTOR GLOBAL DE SESIÓN Y RBAC (SessionManager)
# =====================================================================
class SessionManager:
    usuario_id: int | None = None
    username: str | None = None
    nombre_asesor: str | None = None
    rol: str | None = None  # 'admin' o 'asesor'
    autenticado: bool = False
    usando_password_default: bool = False

    PASSWORDS_PREDETERMINADAS = {
        "admin": "adminroot",
        "asesor_1": "asesor_1",
        "asesor_2": "asesor_2",
    }

    @classmethod
    def iniciar_sesion(cls, registro_usuario: dict):
        if not CriptoSegura.verificar_firma_rol(registro_usuario):
            raise PermissionError("Integridad de rol comprometida (firma HMAC inválida).")

        cls.usuario_id = registro_usuario.get("id")
        cls.username = registro_usuario.get("username")
        cls.nombre_asesor = registro_usuario.get("nombre_asesor")
        cls.rol = registro_usuario.get("rol")
        cls.autenticado = True

    @classmethod
    def es_admin(cls) -> bool:
        return cls.autenticado and cls.rol == "admin"

    @classmethod
    def es_asesor(cls) -> bool:
        return cls.autenticado and cls.rol == "asesor"

    @classmethod
    def ruta_session_lock(cls) -> str:
        return _obtener_ruta_persistente("session.lock")

    @classmethod
    def guardar_sesion_persistente(cls, usuario_id: int, username: str, dias_validez: int = 30):
        """Genera token criptográfico, guarda su hash mediante RPC y cifra session.lock."""
        token_raw, token_hash = CriptoSegura.generar_token_sesion()
        expiracion_dt = datetime.now() + timedelta(days=dias_validez)
        expiracion_str = expiracion_dt.strftime("%Y-%m-%d %H:%M:%S")

        try:
            supabase.rpc("gestionar_token_sesion_rpc", {
                "p_username": username,
                "p_operacion": "guardar",
                "p_token_hash": token_hash,
                "p_expiracion": expiracion_str,
            }).execute()
        except Exception as e:
            print(f"Aviso actualizando token vía RPC en Supabase: {e}")

        try:
            db_path = GestorUsuariosBD.obtener_ruta_sqlite()
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "UPDATE usuarios SET session_token_hash = ?, session_expiration = ? WHERE username = ?",
                    (token_hash, expiracion_str, username)
                )
                conn.commit()
        except Exception as e:
            print(f"Aviso actualizando token en SQLite: {e}")

        payload = {
            "usuario_id": usuario_id,
            "username": username,
            "token": token_raw,
            "expiracion": expiracion_str
        }
        bytes_cifrados = CriptoSegura.cifrar_payload_local(payload)
        ruta_lock = cls.ruta_session_lock()
        with open(ruta_lock, "wb") as f:
            f.write(bytes_cifrados)

    @classmethod
    def validar_sesion_persistente(cls) -> bool:
        """Verifica al arrancar si existe session.lock válido mediante RPC SECURITY DEFINER."""
        ruta_lock = cls.ruta_session_lock()
        if not os.path.exists(ruta_lock):
            return False

        try:
            with open(ruta_lock, "rb") as f:
                contenido = f.read()

            datos = CriptoSegura.descifrar_payload_local(contenido)
            if not datos:
                cls.eliminar_lock_local()
                return False

            username = str(datos.get("username") or "").strip().lower()
            token_raw = datos.get("token")
            if not username or not token_raw:
                cls.eliminar_lock_local()
                return False

            token_hash_local = CriptoSegura.hashear_token(token_raw)
            registro_bd = None

            try:
                res_rpc = supabase.rpc("gestionar_token_sesion_rpc", {
                    "p_username": username,
                    "p_operacion": "validar",
                    "p_token_hash": token_hash_local,
                }).execute()
                data_rpc = res_rpc.data or {}
                if data_rpc.get("ok"):
                    consulta_u = GestorUsuariosBD.consultar_login_remoto(username)
                    if consulta_u.get("status") == "ok":
                        registro_bd = consulta_u
                        registro_bd["session_token_hash"] = data_rpc.get("session_token_hash")
                        registro_bd["session_expiration"] = data_rpc.get("session_expiration")
            except Exception:
                registro_bd = GestorUsuariosBD.obtener_usuario_sqlite_firmado(username)

            if not registro_bd or int(registro_bd.get("activo", 0)) != 1:
                cls.eliminar_lock_local()
                return False

            if not CriptoSegura.verificar_firma_rol(registro_bd):
                cls.eliminar_lock_local()
                return False

            hash_bd = registro_bd.get("session_token_hash")
            exp_bd_str = registro_bd.get("session_expiration") or datos.get("expiracion")
            if not hash_bd or not exp_bd_str:
                cls.eliminar_lock_local()
                return False

            if not hmac.compare_digest(token_hash_local, hash_bd):
                cls.eliminar_lock_local()
                return False

            exp_dt = datetime.strptime(exp_bd_str[:19], "%Y-%m-%d %H:%M:%S")
            if datetime.now() >= exp_dt:
                cls.cerrar_sesion()
                return False

            cls.iniciar_sesion(registro_bd)
            return True
        except Exception as e:
            print(f"Sesión persistente inválida o expirada: {e}")
            cls.eliminar_lock_local()
            return False

    @classmethod
    def eliminar_lock_local(cls):
        ruta_lock = cls.ruta_session_lock()
        try:
            if os.path.exists(ruta_lock):
                os.remove(ruta_lock)
        except Exception:
            pass

    @classmethod
    def cerrar_sesion(cls):
        """Revoca el token vía RPC, borra session.lock, limpia memoria e invalida cachés."""
        username_actual = cls.username
        cls.eliminar_lock_local()

        if username_actual:
            try:
                supabase.rpc("gestionar_token_sesion_rpc", {
                    "p_username": username_actual,
                    "p_operacion": "revocar",
                }).execute()
            except Exception:
                pass

            try:
                db_path = GestorUsuariosBD.obtener_ruta_sqlite()
                with sqlite3.connect(db_path) as conn:
                    conn.execute(
                        "UPDATE usuarios SET session_token_hash = NULL, session_expiration = NULL WHERE username = ?",
                        (username_actual,)
                    )
                    conn.commit()
            except Exception:
                pass

        cls.usuario_id = None
        cls.username = None
        cls.nombre_asesor = None
        cls.rol = None
        cls.autenticado = False

        for clave in ["clientes", "finanzas", "grupos", "metas", "alertas", "reportes"]:
            CacheManager.invalidar(clave)
        CacheManager._memoria_cache.clear()
        CacheManager._firmas_remotas.clear()


# =====================================================================
# 3. GESTIÓN DE BASE DE DATOS E INICIALIZACIÓN DE CREDENCIALES (VÍA RPC)
# =====================================================================
class GestorUsuariosBD:
    MAX_INTENTOS_FALLIDOS = 5
    SEGUNDOS_BLOQUEO = 30

    @staticmethod
    def obtener_ruta_sqlite() -> str:
        cfg_path = cargar_config_conexion().get("local_db_path")
        if cfg_path:
            return cfg_path
        return _obtener_ruta_persistente("opentrip_local.db")

    @classmethod
    def asegurar_esquema_sqlite(cls):
        """Crea la tabla usuarios en SQLite con rol_hmac, intentos_fallidos y bloqueado_hasta."""
        db_path = cls.obtener_ruta_sqlite()
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                nombre_asesor TEXT NOT NULL,
                rol TEXT NOT NULL CHECK (rol IN ('admin', 'asesor')),
                rol_hmac TEXT,
                activo INTEGER DEFAULT 1,
                fecha_creacion TEXT,
                session_token_hash TEXT,
                session_expiration TEXT,
                intentos_fallidos INTEGER DEFAULT 0,
                bloqueado_hasta TEXT
            );
            """)
            cursor.execute("PRAGMA table_info(usuarios)")
            columnas = {fila[1] for fila in cursor.fetchall()}
            if "session_token_hash" not in columnas:
                cursor.execute("ALTER TABLE usuarios ADD COLUMN session_token_hash TEXT")
            if "session_expiration" not in columnas:
                cursor.execute("ALTER TABLE usuarios ADD COLUMN session_expiration TEXT")
            if "rol_hmac" not in columnas:
                cursor.execute("ALTER TABLE usuarios ADD COLUMN rol_hmac TEXT")
            if "intentos_fallidos" not in columnas:
                cursor.execute("ALTER TABLE usuarios ADD COLUMN intentos_fallidos INTEGER DEFAULT 0")
            if "bloqueado_hasta" not in columnas:
                cursor.execute("ALTER TABLE usuarios ADD COLUMN bloqueado_hasta TEXT")

            cursor.execute("SELECT id, username, rol, password_hash, rol_hmac FROM usuarios")
            for uid, uname, rol, pwd_hash, firma_actual in cursor.fetchall():
                if not firma_actual and uname and rol and pwd_hash:
                    firma_nueva = CriptoSegura.firmar_rol(uname, rol, pwd_hash)
                    cursor.execute(
                        "UPDATE usuarios SET rol_hmac = ? WHERE id = ?",
                        (firma_nueva, uid)
                    )
            conn.commit()

    @classmethod
    def consultar_login_remoto(cls, username: str) -> dict:
        """Invoca verificar_login_rpc('consultar') en Supabase (SECURITY DEFINER)."""
        username_clean = username.strip().lower()
        res = supabase.rpc("verificar_login_rpc", {
            "p_username": username_clean,
            "p_accion": "consultar",
            "p_max_intentos": cls.MAX_INTENTOS_FALLIDOS,
            "p_segundos_bloqueo": cls.SEGUNDOS_BLOQUEO,
        }).execute()
        data = res.data or {}
        if data.get("status") == "ok":
            data["rol_hmac"] = CriptoSegura.firmar_rol(
                data["username"], data["rol"], data["password_hash"]
            )
        return data

    @classmethod
    def registrar_intento_fallido_bd(cls, username: str) -> dict:
        """Incrementa intentos_fallidos en Supabase (vía RPC) y SQLite."""
        username_clean = username.strip().lower()
        resultado_remoto = None

        try:
            res = supabase.rpc("verificar_login_rpc", {
                "p_username": username_clean,
                "p_accion": "fallo",
                "p_max_intentos": cls.MAX_INTENTOS_FALLIDOS,
                "p_segundos_bloqueo": cls.SEGUNDOS_BLOQUEO,
            }).execute()
            resultado_remoto = res.data
        except Exception as e:
            print(f"Aviso registrando fallo en RPC Supabase: {e}")

        from base_datos import obtener_modo_bd
        if obtener_modo_bd() == "local" and resultado_remoto is not None:
            return resultado_remoto

        resultado_local = cls._registrar_fallo_sqlite(username_clean)
        return resultado_remoto if resultado_remoto else resultado_local

    @classmethod
    def limpiar_intentos_fallidos_bd(cls, username: str):
        """Resetea intentos_fallidos y bloqueado_hasta tras autenticación exitosa."""
        username_clean = username.strip().lower()
        try:
            supabase.rpc("verificar_login_rpc", {
                "p_username": username_clean,
                "p_accion": "exito",
                "p_max_intentos": cls.MAX_INTENTOS_FALLIDOS,
                "p_segundos_bloqueo": cls.SEGUNDOS_BLOQUEO,
            }).execute()
        except Exception:
            pass

        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                conn.execute(
                    "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE lower(username) = ?",
                    (username_clean,)
                )
                conn.commit()
        except Exception:
            pass

    @classmethod
    def listar_usuarios_admin(cls) -> list[dict]:
        """Obtiene la lista de usuarios (username, nombre_asesor, rol, activo) para gestión por admin."""
        if not SessionManager.es_admin():
            return []

        usuarios = []
        try:
            res = supabase.rpc("listar_usuarios_rpc", {}).execute()
            if isinstance(res.data, list) and res.data:
                return res.data
        except Exception:
            pass

        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute("SELECT id, username, nombre_asesor, rol, activo FROM usuarios ORDER BY id ASC")
                usuarios = [dict(r) for r in cur.fetchall()]
        except Exception as e:
            print(f"Error listando usuarios locales: {e}")
        return usuarios

    @classmethod
    def cambiar_password_admin(cls, target_username: str, nueva_password: str) -> tuple[bool, str]:
        """
        Cambia la contraseña de un usuario (solo ejecutable por un administrador autenticado):
        1. Genera nueva salt (32B) y deriva nuevo hash PBKDF2-HMAC-SHA256 (600,000 iteraciones).
        2. Recalcula la firma criptográfica rol_hmac en SQLite para mantener integridad RBAC.
        3. Actualiza Supabase vía RPC SECURITY DEFINER (revoca sesiones activas del usuario).
        """
        if not SessionManager.es_admin():
            return False, "Acceso denegado: Solo los administradores pueden cambiar contraseñas."

        uname = target_username.strip().lower()
        if not uname:
            return False, "Selecciona un usuario válido."

        if len(nueva_password) < 8:
            return False, "La nueva contraseña debe tener al menos 8 caracteres."

        salt_hex = CriptoSegura.generar_salt()
        pwd_hash = CriptoSegura.hashear_password(nueva_password, salt_hex)

        remoto_ok = False
        try:
            res = supabase.rpc("cambiar_password_admin_rpc", {
                "p_admin_username": SessionManager.username,
                "p_target_username": uname,
                "p_nuevo_hash": pwd_hash,
                "p_nueva_salt": salt_hex,
            }).execute()
            data_res = res.data or {}
            if data_res.get("ok"):
                remoto_ok = True
            elif data_res.get("error"):
                return False, str(data_res.get("error"))
        except Exception as e:
            print(f"Aviso actualizando contraseña vía RPC en Supabase: {e}")

        local_ok = False
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                cur = conn.cursor()
                cur.execute("SELECT id, rol FROM usuarios WHERE lower(username) = ?", (uname,))
                row = cur.fetchone()
                if row:
                    uid, rol_actual = row
                    nueva_firma = CriptoSegura.firmar_rol(uname, rol_actual, pwd_hash)
                    cur.execute("""
                        UPDATE usuarios
                        SET password_hash = ?,
                            salt = ?,
                            rol_hmac = ?,
                            session_token_hash = NULL,
                            session_expiration = NULL,
                            intentos_fallidos = 0,
                            bloqueado_hasta = NULL
                        WHERE id = ?
                    """, (pwd_hash, salt_hex, nueva_firma, uid))
                    conn.commit()
                    local_ok = True
        except Exception as e:
            print(f"Error actualizando contraseña en SQLite: {e}")

        if remoto_ok or local_ok:
            if uname == (SessionManager.username or "").lower() and SessionManager.usuario_id:
                try:
                    SessionManager.guardar_sesion_persistente(SessionManager.usuario_id, uname)
                except Exception:
                    pass
            return True, f"Contraseña actualizada correctamente para '@{uname}'."

        return False, "No se pudo actualizar la contraseña en la base de datos."

    @classmethod
    def cambiar_rol_usuario_admin(cls, target_username: str, nuevo_rol: str) -> tuple[bool, str]:
        """Cambia el rol ('admin' o 'asesor') en Supabase vía RPC y recalcula la firma HMAC en SQLite."""
        if not SessionManager.es_admin():
            return False, "Acceso denegado: Solo los administradores pueden cambiar roles."

        uname = target_username.strip().lower()
        rol_norm = nuevo_rol.strip().lower()
        if rol_norm not in ("admin", "asesor"):
            return False, "Rol inválido. Usa 'admin' o 'asesor'."

        if uname == (SessionManager.username or "").lower() and rol_norm != "admin":
            return False, "No puedes degradar tu propio rol de administrador."

        remoto_ok = False
        try:
            res = supabase.rpc("cambiar_rol_usuario_rpc", {
                "p_admin_username": SessionManager.username,
                "p_target_username": uname,
                "p_nuevo_rol": rol_norm,
            }).execute()
            data_res = res.data or {}
            if data_res.get("ok"):
                remoto_ok = True
            elif data_res.get("error"):
                return False, str(data_res.get("error"))
        except Exception as e:
            print(f"Aviso cambiando rol vía RPC en Supabase: {e}")

        local_ok = False
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                cur = conn.cursor()
                cur.execute("SELECT id, password_hash FROM usuarios WHERE lower(username) = ?", (uname,))
                row = cur.fetchone()
                if row:
                    uid, pwd_hash = row
                    nueva_firma = CriptoSegura.firmar_rol(uname, rol_norm, pwd_hash)
                    cur.execute("""
                        UPDATE usuarios
                        SET rol = ?,
                            rol_hmac = ?,
                            session_token_hash = NULL,
                            session_expiration = NULL
                        WHERE id = ?
                    """, (rol_norm, nueva_firma, uid))
                    conn.commit()
                    local_ok = True
        except Exception as e:
            print(f"Error cambiando rol en SQLite: {e}")

        if remoto_ok or local_ok:
            return True, f"Rol de '@{uname}' actualizado a '{rol_norm.upper()}'."
        return False, "No se pudo actualizar el rol del usuario."

    @classmethod
    def crear_usuario_admin(cls, username: str, nombre_asesor: str, rol: str, password_plana: str) -> tuple[bool, str]:
        """Crea un nuevo usuario con hash PBKDF2-HMAC-SHA256 (600k) y firma HMAC de rol."""
        if not SessionManager.es_admin():
            return False, "Acceso denegado: Solo los administradores pueden crear usuarios."

        uname = username.strip().lower().replace(" ", "_")
        nom = nombre_asesor.strip()
        rol_norm = rol.strip().lower()

        if not uname or not nom:
            return False, "El usuario y el nombre completo son obligatorios."
        if rol_norm not in ("admin", "asesor"):
            return False, "Rol inválido."
        if len(password_plana) < 8:
            return False, "La contraseña debe tener al menos 8 caracteres."

        salt_hex = CriptoSegura.generar_salt()
        pwd_hash = CriptoSegura.hashear_password(password_plana, salt_hex)
        firma_rol = CriptoSegura.firmar_rol(uname, rol_norm, pwd_hash)
        ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        remoto_ok = False
        try:
            res = supabase.rpc("crear_usuario_admin_rpc", {
                "p_admin_username": SessionManager.username,
                "p_username": uname,
                "p_password_hash": pwd_hash,
                "p_salt": salt_hex,
                "p_nombre_asesor": nom,
                "p_rol": rol_norm,
                "p_fecha_creacion": ahora_str,
            }).execute()
            data_res = res.data or {}
            if data_res.get("ok"):
                remoto_ok = True
            elif data_res.get("error"):
                return False, str(data_res.get("error"))
        except Exception as e:
            print(f"Aviso creando usuario vía RPC en Supabase: {e}")

        local_ok = False
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                conn.execute("""
                    INSERT INTO usuarios
                    (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """, (uname, pwd_hash, salt_hex, nom, rol_norm, firma_rol, ahora_str))
                conn.commit()
                local_ok = True
        except sqlite3.IntegrityError:
            if not remoto_ok:
                return False, f"El usuario '@{uname}' ya existe."
        except Exception as e:
            print(f"Error insertando usuario en SQLite: {e}")

        if remoto_ok or local_ok:
            return True, f"Usuario '@{uname}' ({rol_norm.upper()}) creado exitosamente."
        return False, "No se pudo registrar el nuevo usuario."

    @classmethod
    def eliminar_usuario_admin(cls, target_username: str) -> tuple[bool, str]:
        """Elimina un usuario en Supabase (vía RPC) y SQLite."""
        if not SessionManager.es_admin():
            return False, "Acceso denegado: Solo los administradores pueden eliminar usuarios."

        uname = target_username.strip().lower()
        if not uname:
            return False, "Selecciona un usuario válido."
        if uname == (SessionManager.username or "").lower():
            return False, "No puedes eliminar tu propia cuenta activa."

        remoto_ok = False
        try:
            res = supabase.rpc("eliminar_usuario_admin_rpc", {
                "p_admin_username": SessionManager.username,
                "p_target_username": uname,
            }).execute()
            data_res = res.data or {}
            if data_res.get("ok"):
                remoto_ok = True
            elif data_res.get("error"):
                return False, str(data_res.get("error"))
        except Exception as e:
            print(f"Aviso eliminando usuario vía RPC en Supabase: {e}")

        local_ok = False
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                cur = conn.cursor()
                cur.execute("DELETE FROM usuarios WHERE lower(username) = ?", (uname,))
                conn.commit()
                local_ok = cur.rowcount > 0
        except Exception as e:
            print(f"Error eliminando usuario en SQLite: {e}")

        if remoto_ok or local_ok:
            return True, f"Usuario '@{uname}' eliminado permanentemente."
        return False, "No se pudo eliminar el usuario."

    @classmethod
    def _registrar_fallo_sqlite(cls, username_clean: str) -> dict:
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute(
                    "SELECT id, COALESCE(intentos_fallidos, 0) AS intentos FROM usuarios WHERE lower(username) = ?",
                    (username_clean,)
                )
                row = cur.fetchone()
                if not row:
                    return {"status": "no_encontrado"}

                nuevos = int(row["intentos"]) + 1
                if nuevos >= cls.MAX_INTENTOS_FALLIDOS:
                    bloq_dt = datetime.now() + timedelta(seconds=cls.SEGUNDOS_BLOQUEO)
                    conn.execute(
                        "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = ? WHERE id = ?",
                        (bloq_dt.strftime("%Y-%m-%d %H:%M:%S"), row["id"])
                    )
                    conn.commit()
                    return {"status": "bloqueado", "segundos_restantes": cls.SEGUNDOS_BLOQUEO}
                else:
                    conn.execute(
                        "UPDATE usuarios SET intentos_fallidos = ? WHERE id = ?",
                        (nuevos, row["id"])
                    )
                    conn.commit()
                    return {
                        "status": "fallo_registrado",
                        "intentos_restantes": max(0, cls.MAX_INTENTOS_FALLIDOS - nuevos),
                    }
        except Exception:
            return {"status": "no_encontrado"}

    @classmethod
    def obtener_usuario_sqlite_firmado(cls, username: str) -> dict | None:
        """Fallback offline estricto: valida firma HMAC de rol y bloqueo local en SQLite."""
        username_clean = username.strip().lower()
        try:
            cls.asegurar_esquema_sqlite()
            with sqlite3.connect(cls.obtener_ruta_sqlite()) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute("SELECT * FROM usuarios WHERE lower(username) = ?", (username_clean,))
                row = cur.fetchone()
                if not row:
                    return None

                registro = dict(row)
                if not CriptoSegura.verificar_firma_rol(registro):
                    print(f"[SEGURIDAD] Alteración de rol detectada en SQLite para '{username_clean}'.")
                    return None

                bloq_str = registro.get("bloqueado_hasta")
                if bloq_str:
                    bloq_dt = datetime.strptime(bloq_str[:19], "%Y-%m-%d %H:%M:%S")
                    if datetime.now() < bloq_dt:
                        restante = max(1, int((bloq_dt - datetime.now()).total_seconds()))
                        return {"status": "bloqueado", "segundos_restantes": restante}
                    else:
                        conn.execute(
                            "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id = ?",
                            (registro["id"],)
                        )
                        conn.commit()

                registro["status"] = "ok"
                return registro
        except Exception:
            return None


def inicializar_usuarios():
    """
    Inicializa credenciales iniciales usando registrar_usuario_inicial_rpc (SECURITY DEFINER)
    en Supabase sin realizar consultas SELECT/INSERT directas sobre la tabla usuarios.
    """
    GestorUsuariosBD.asegurar_esquema_sqlite()
    db_path = GestorUsuariosBD.obtener_ruta_sqlite()
    ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    nombres_asesores = []
    try:
        res_ase = supabase.table("asesores").select("nombre").execute()
        if res_ase.data:
            nombres_asesores.extend([a["nombre"].strip() for a in res_ase.data if a.get("nombre")])
    except Exception:
        pass

    try:
        with sqlite3.connect(db_path) as conn:
            cur = conn.cursor()
            cur.execute("SELECT nombre FROM asesores")
            for (nom,) in cur.fetchall():
                if nom and nom.strip() not in nombres_asesores:
                    nombres_asesores.append(nom.strip())
    except Exception:
        pass

    for requerido in ["Asesor 1", "Asesor 2"]:
        if requerido not in nombres_asesores:
            nombres_asesores.append(requerido)

    cuentas_objetivo = [
        {"username": "admin", "nombre_asesor": "Administrador", "rol": "admin"}
    ]
    for nombre in nombres_asesores:
        uname = nombre.lower().replace(" ", "_").strip()
        if uname and uname != "admin":
            cuentas_objetivo.append({
                "username": uname,
                "nombre_asesor": nombre,
                "rol": "asesor"
            })

    usuarios_existentes_local = set()
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT username FROM usuarios")
        for (u_local,) in cur.fetchall():
            usuarios_existentes_local.add(u_local.lower())

    nuevas_credenciales = []

    for cuenta in cuentas_objetivo:
        uname = cuenta["username"]
        if uname in usuarios_existentes_local:
            continue

        try:
            check_remoto = GestorUsuariosBD.consultar_login_remoto(uname)
            if check_remoto.get("status") in ("ok", "inactivo", "bloqueado"):
                continue
        except Exception:
            pass

        pwd_plana = SessionManager.PASSWORDS_PREDETERMINADAS.get(uname) or CriptoSegura.generar_password_robusta(16)
        salt_hex = CriptoSegura.generar_salt()
        pwd_hash = CriptoSegura.hashear_password(pwd_plana, salt_hex)
        firma_rol = CriptoSegura.firmar_rol(uname, cuenta["rol"], pwd_hash)

        try:
            with sqlite3.connect(db_path) as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO usuarios
                    (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    uname, pwd_hash, salt_hex,
                    cuenta["nombre_asesor"], cuenta["rol"], firma_rol, 1, ahora_str
                ))
                conn.commit()
        except Exception as e:
            print(f"Error insertando usuario {uname} en SQLite: {e}")

        try:
            supabase.rpc("registrar_usuario_inicial_rpc", {
                "p_username": uname,
                "p_password_hash": pwd_hash,
                "p_salt": salt_hex,
                "p_nombre_asesor": cuenta["nombre_asesor"],
                "p_rol": cuenta["rol"],
                "p_fecha_creacion": ahora_str,
            }).execute()
        except Exception as e:
            print(f"Nota sincronizando usuario '{uname}' vía RPC en Supabase: {e}")

        nuevas_credenciales.append({
            "username": uname,
            "password": pwd_plana,
            "nombre_asesor": cuenta["nombre_asesor"],
            "rol": cuenta["rol"]
        })

    if nuevas_credenciales:
        ruta_txt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "credenciales_iniciales.txt")
        lineas = [
            "==========================================================================",
            "              OPENTRIP ERP - CREDENCIALES INICIALES DE ACCESO             ",
            "==========================================================================",
            f"Fecha de generacion : {ahora_str}",
            "Algoritmo de Hash   : PBKDF2-HMAC-SHA256 (600,000 iteraciones + Salt 32B)",
            "",
            "ADVERTENCIA CRITICA DE SEGURIDAD (OWASP):",
            "Este archivo contiene las contrasenas generadas por unica ocasion.",
            "Resguardelas inmediatamente en un gestor de contrasenas seguro (ej. Bitwarden/1Password)",
            "y ELIMINE DEFINITIVAMENTE este archivo del disco duro.",
            "==========================================================================",
            ""
        ]
        for cred in nuevas_credenciales:
            lineas.append(f"Perfil / Asesor : {cred['nombre_asesor']} ({cred['rol'].upper()})")
            lineas.append(f"Usuario         : {cred['username']}")
            lineas.append(f"Contrasena      : {cred['password']}")
            lineas.append("--------------------------------------------------------------------------")

        try:
            with open(ruta_txt, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas))
            print(f"[SEGURIDAD] Credenciales iniciales exportadas en: {ruta_txt}")
        except Exception as e:
            print(f"Error escribiendo credenciales_iniciales.txt: {e}")


# =====================================================================
# 4. ICONOS VECTORIALES Y MODALES DE AUTENTICACIÓN / ADMINISTRACIÓN RBAC
# =====================================================================
def dibujar_icono_logout(size=22, color="#FFFFFF") -> ctk.CTkImage:
    escala = 4
    s = size * escala
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    w = int(2 * escala)

    draw.line([(10 * escala, 3 * escala), (4 * escala, 3 * escala)], fill=color, width=w)
    draw.line([(4 * escala, 3 * escala), (4 * escala, (size - 3) * escala)], fill=color, width=w)
    draw.line([(4 * escala, (size - 3) * escala), (10 * escala, (size - 3) * escala)], fill=color, width=w)

    mid_y = (size // 2) * escala
    draw.line([(8 * escala, mid_y), ((size - 3) * escala, mid_y)], fill=color, width=w)
    draw.polygon([
        ((size - 2) * escala, mid_y),
        ((size - 7) * escala, mid_y - 4 * escala),
        ((size - 7) * escala, mid_y + 4 * escala)
    ], fill=color)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def dibujar_icono_llave(size=18, color="#FBBF24") -> ctk.CTkImage:
    """Genera un icono vectorial de llave para la gestión de usuarios y contraseñas."""
    escala = 4
    s = size * escala
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    w = int(2 * escala)

    draw.ellipse([3 * escala, 5 * escala, 10 * escala, 12 * escala], outline=color, width=w)
    mid_y = int(8.5 * escala)
    draw.line([(10 * escala, mid_y), ((size - 3) * escala, mid_y)], fill=color, width=w)
    draw.line([((size - 5) * escala, mid_y), ((size - 5) * escala, mid_y + 3.5 * escala)], fill=color, width=w)
    draw.line([((size - 3) * escala, mid_y), ((size - 3) * escala, mid_y + 4.5 * escala)], fill=color, width=w)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


class ModalCambiarPasswordAdmin(ctk.CTkToplevel):
    """Panel completo de Administración de Usuarios, Roles y Contraseñas (Solo Admin)."""

    def __init__(self, parent):
        super().__init__(parent)
        if not SessionManager.es_admin():
            self.destroy()
            return

        self.title("Seguridad · Gestión de Usuarios, Roles y Contraseñas")
        ancho, alto = 500, 560
        x = (self.winfo_screenwidth() // 2) - (ancho // 2)
        y = (self.winfo_screenheight() // 2) - (alto // 2)
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.resizable(False, False)
        self.configure(fg_color=COLORES["main_bg"])
        self.attributes("-topmost", True)
        self.grab_set()
        self.focus_force()

        self._mostrar_pwd = False
        self._mapa_usuarios = {}
        self._lista_usuarios_raw = []
        self._construir_ui()
        self._cargar_usuarios()

    def _construir_ui(self):
        card = ctk.CTkFrame(
            self,
            fg_color=COLORES["card_bg"],
            corner_radius=12,
            border_width=1,
            border_color=COLORES["header_tabla_bg"]
        )
        card.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            card,
            text="Administración de Cuentas RBAC",
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=19, weight="bold")
        ).pack(pady=(16, 2))

        ctk.CTkLabel(
            card,
            text="Gestión de Contraseñas, Roles, Altas y Bajas",
            text_color=COLORES["texto_gris"],
            font=GestorFuentes.fuente_texto(size=12)
        ).pack(pady=(0, 10))

        self.tabs = ctk.CTkTabview(
            card,
            fg_color=COLORES["main_bg"],
            segmented_button_fg_color=COLORES["topbar_bg"],
            segmented_button_selected_color=COLORES["sidebar_activo"],
            segmented_button_selected_hover_color=COLORES["btn_nuevo_hover"],
            segmented_button_unselected_color=COLORES["header_tabla_bg"],
            text_color=COLORES["texto_blanco"],
        )
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        self.tab_editar = self.tabs.add("Clave y Rol")
        self.tab_crear = self.tabs.add("+ Añadir Usuario")
        self.tab_eliminar = self.tabs.add("Eliminar")

        self._construir_tab_editar()
        self._construir_tab_crear()
        self._construir_tab_eliminar()

        ctk.CTkButton(
            card,
            text="Cerrar Panel",
            height=34,
            fg_color=COLORES["btn_refresh_bg"],
            hover_color=COLORES["btn_refresh_hover"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self.destroy
        ).pack(pady=(0, 14))

    # -----------------------------------------------------------------
    # PESTAÑA 1: CAMBIAR CONTRASEÑA Y CAMBIAR ROL
    # -----------------------------------------------------------------
    def _construir_tab_editar(self):
        t = self.tab_editar
        ctk.CTkLabel(t, text="Seleccionar Usuario:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").pack(fill="x", padx=20, pady=(10, 2))

        self.cmb_usuario_edit = ctk.CTkOptionMenu(
            t,
            values=["Cargando..."],
            height=36,
            fg_color=COLORES["input_bg"],
            button_color=COLORES["btn_nuevo_bg"],
            font=GestorFuentes.fuente_texto(size=13),
            command=self._al_seleccionar_usuario_edit
        )
        self.cmb_usuario_edit.pack(fill="x", padx=20, pady=(0, 10))

        frame_rol = ctk.CTkFrame(t, fg_color=COLORES["card_bg"], corner_radius=8)
        frame_rol.pack(fill="x", padx=20, pady=(0, 12))
        frame_rol.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame_rol, text="Rol del Sistema:", font=GestorFuentes.fuente_titulo(size=12, weight="bold")).grid(row=0, column=0, padx=12, pady=10, sticky="w")

        self.cmb_rol_edit = ctk.CTkOptionMenu(
            frame_rol,
            values=["asesor", "admin"],
            width=115,
            height=32,
            fg_color=COLORES["input_bg"],
            button_color=COLORES["header_tabla_bg"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold")
        )
        self.cmb_rol_edit.grid(row=0, column=1, padx=6, pady=10)

        self.btn_guardar_rol = ctk.CTkButton(
            frame_rol,
            text="Guardar Rol",
            width=105,
            height=32,
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self._ejecutar_cambio_rol
        )
        self.btn_guardar_rol.grid(row=0, column=2, padx=(4, 12), pady=10)

        ctk.CTkLabel(t, text="Nueva Contraseña (Mín. 8 caracteres):", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").pack(fill="x", padx=20, pady=(2, 2))

        frame_p1 = ctk.CTkFrame(t, fg_color="transparent")
        frame_p1.pack(fill="x", padx=20, pady=(0, 8))
        frame_p1.grid_columnconfigure(0, weight=1)

        self.entry_nueva_pwd = ctk.CTkEntry(
            frame_p1,
            height=36,
            show="*",
            placeholder_text="Nueva contraseña...",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["header_tabla_bg"],
            font=GestorFuentes.fuente_texto(size=13)
        )
        self.entry_nueva_pwd.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.btn_ver = ctk.CTkButton(
            frame_p1, text="Ver", width=50, height=36,
            fg_color=COLORES["header_tabla_bg"], command=self._toggle_ver
        )
        self.btn_ver.grid(row=0, column=1, padx=(0, 6))

        ctk.CTkButton(
            frame_p1, text="Generar", width=68, height=36,
            fg_color="#065F46", hover_color="#047857", text_color="#D1FAE5",
            command=self._generar_clave_edit
        ).grid(row=0, column=2)

        self.entry_confirmar_pwd = ctk.CTkEntry(
            t,
            height=36,
            show="*",
            placeholder_text="Confirmar nueva contraseña...",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["header_tabla_bg"],
            font=GestorFuentes.fuente_texto(size=13)
        )
        self.entry_confirmar_pwd.pack(fill="x", padx=20, pady=(0, 8))

        self.lbl_fb_edit = ctk.CTkLabel(t, text="", text_color=COLORES["alerta_mostaza"], font=GestorFuentes.fuente_texto(size=12), wraplength=380)
        self.lbl_fb_edit.pack(pady=(0, 6))

        self.btn_guardar_pwd = ctk.CTkButton(
            t,
            text="Actualizar Contraseña ✓",
            height=38,
            fg_color=COLORES["btn_nuevo_bg"],
            hover_color=COLORES["btn_nuevo_hover"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._ejecutar_cambio_pwd
        )
        self.btn_guardar_pwd.pack(fill="x", padx=20, pady=(2, 8))

    # -----------------------------------------------------------------
    # PESTAÑA 2: AÑADIR NUEVO USUARIO
    # -----------------------------------------------------------------
    def _construir_tab_crear(self):
        t = self.tab_crear
        ctk.CTkLabel(t, text="Nombre Completo / Perfil del Asesor:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").pack(fill="x", padx=20, pady=(10, 2))
        self.entry_new_nombre = ctk.CTkEntry(t, height=36, placeholder_text="Ej. Sofía Ramírez", fg_color=COLORES["input_bg"], border_color=COLORES["header_tabla_bg"])
        self.entry_new_nombre.pack(fill="x", padx=20, pady=(0, 8))

        frame_ur = ctk.CTkFrame(t, fg_color="transparent")
        frame_ur.pack(fill="x", padx=20, pady=(0, 8))
        frame_ur.grid_columnconfigure(0, weight=2)
        frame_ur.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(frame_ur, text="Usuario de Acceso:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(frame_ur, text="Rol Inicial:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").grid(row=0, column=1, sticky="w", padx=(6, 0))

        self.entry_new_username = ctk.CTkEntry(frame_ur, height=36, placeholder_text="Ej. sofia", fg_color=COLORES["input_bg"], border_color=COLORES["header_tabla_bg"])
        self.entry_new_username.grid(row=1, column=0, sticky="ew", padx=(0, 6))

        self.cmb_new_rol = ctk.CTkOptionMenu(frame_ur, values=["asesor", "admin"], height=36, fg_color=COLORES["input_bg"], button_color=COLORES["header_tabla_bg"])
        self.cmb_new_rol.set("asesor")
        self.cmb_new_rol.grid(row=1, column=1, sticky="ew", padx=(6, 0))

        ctk.CTkLabel(t, text="Contraseña Inicial (Mín. 8 caracteres):", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), anchor="w").pack(fill="x", padx=20, pady=(2, 2))

        frame_np = ctk.CTkFrame(t, fg_color="transparent")
        frame_np.pack(fill="x", padx=20, pady=(0, 8))
        frame_np.grid_columnconfigure(0, weight=1)

        self.entry_new_pwd = ctk.CTkEntry(frame_np, height=36, placeholder_text="Contraseña...", fg_color=COLORES["input_bg"], border_color=COLORES["header_tabla_bg"])
        self.entry_new_pwd.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            frame_np, text="Generar Clave", width=110, height=36,
            fg_color="#065F46", hover_color="#047857", text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self._generar_clave_nuevo
        ).grid(row=0, column=1)

        self.lbl_fb_crear = ctk.CTkLabel(t, text="", text_color=COLORES["alerta_mostaza"], font=GestorFuentes.fuente_texto(size=12), wraplength=380)
        self.lbl_fb_crear.pack(pady=(4, 8))

        self.btn_crear_usuario = ctk.CTkButton(
            t,
            text="+ Crear Usuario en Sistema",
            height=40,
            fg_color=COLORES["btn_nuevo_bg"],
            hover_color=COLORES["btn_nuevo_hover"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._ejecutar_crear_usuario
        )
        self.btn_crear_usuario.pack(fill="x", padx=20, pady=(4, 10))

    # -----------------------------------------------------------------
    # PESTAÑA 3: ELIMINAR USUARIO
    # -----------------------------------------------------------------
    def _construir_tab_eliminar(self):
        t = self.tab_eliminar
        ctk.CTkLabel(
            t,
            text="Selecciona el usuario que deseas eliminar permanentemente:",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            anchor="w",
            wraplength=390
        ).pack(fill="x", padx=20, pady=(16, 6))

        self.cmb_usuario_del = ctk.CTkOptionMenu(
            t,
            values=["Cargando..."],
            height=38,
            fg_color=COLORES["input_bg"],
            button_color=COLORES["danger_bg"],
            font=GestorFuentes.fuente_texto(size=13)
        )
        self.cmb_usuario_del.pack(fill="x", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            t,
            text="Nota: Sus clientes y reservas históricas permanecerán intactos en la base de datos.",
            text_color=COLORES["texto_gris"],
            font=GestorFuentes.fuente_texto(size=12),
            wraplength=390
        ).pack(fill="x", padx=20, pady=(0, 14))

        self.lbl_fb_del = ctk.CTkLabel(t, text="", text_color=COLORES["alerta_mostaza"], font=GestorFuentes.fuente_texto(size=12), wraplength=380)
        self.lbl_fb_del.pack(pady=(0, 8))

        self.btn_eliminar_usuario = ctk.CTkButton(
            t,
            text="Eliminar Usuario Definitivamente",
            height=40,
            fg_color=COLORES["danger_bg"],
            hover_color=COLORES["danger_hover"],
            text_color="#FEE2E2",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._ejecutar_eliminar_usuario
        )
        self.btn_eliminar_usuario.pack(fill="x", padx=20, pady=(4, 10))

    # -----------------------------------------------------------------
    # LÓGICA DE CARGA Y ACCIONES
    # -----------------------------------------------------------------
    def _cargar_usuarios(self):
        def _bg():
            lista = GestorUsuariosBD.listar_usuarios_admin()
            self.after(0, lambda: self._poblar_combos(lista))

        threading.Thread(target=_bg, daemon=True).start()

    def _poblar_combos(self, lista: list[dict]):
        if not self.winfo_exists():
            return
        self._lista_usuarios_raw = lista or []
        self._mapa_usuarios.clear()

        if not lista:
            self.cmb_usuario_edit.configure(values=["admin"])
            self.cmb_usuario_edit.set("admin")
            self.cmb_usuario_del.configure(values=["Sin otros usuarios"])
            self.cmb_usuario_del.set("Sin otros usuarios")
            self._mapa_usuarios["admin"] = {"username": "admin", "rol": "admin"}
            return

        etiquetas_todas = []
        etiquetas_eliminables = []
        usuario_actual = (SessionManager.username or "").lower()

        for u in lista:
            uname = str(u.get("username", "")).lower()
            nom = u.get("nombre_asesor", uname)
            rol = str(u.get("rol", "asesor")).lower()
            et = f"{nom} (@{uname}) — {rol.upper()}"
            etiquetas_todas.append(et)
            self._mapa_usuarios[et] = u
            if uname != usuario_actual:
                etiquetas_eliminables.append(et)

        self.cmb_usuario_edit.configure(values=etiquetas_todas)
        self.cmb_usuario_edit.set(etiquetas_todas[0])
        self._al_seleccionar_usuario_edit(etiquetas_todas[0])

        if etiquetas_eliminables:
            self.cmb_usuario_del.configure(values=etiquetas_eliminables)
            self.cmb_usuario_del.set(etiquetas_eliminables[0])
            self.btn_eliminar_usuario.configure(state="normal")
        else:
            self.cmb_usuario_del.configure(values=["No hay otros usuarios para eliminar"])
            self.cmb_usuario_del.set("No hay otros usuarios para eliminar")
            self.btn_eliminar_usuario.configure(state="disabled")

    def _al_seleccionar_usuario_edit(self, etiqueta: str):
        info = self._mapa_usuarios.get(etiqueta, {})
        rol_u = str(info.get("rol", "asesor")).lower()
        if rol_u in ("admin", "asesor"):
            self.cmb_rol_edit.set(rol_u)

    def _toggle_ver(self):
        self._mostrar_pwd = not self._mostrar_pwd
        c = "" if self._mostrar_pwd else "*"
        self.entry_nueva_pwd.configure(show=c)
        self.entry_confirmar_pwd.configure(show=c)
        self.btn_ver.configure(text="Ocultar" if self._mostrar_pwd else "Ver")

    def _generar_clave_edit(self):
        clave = CriptoSegura.generar_password_robusta(16)
        self._mostrar_pwd = True
        self.entry_nueva_pwd.configure(show="")
        self.entry_confirmar_pwd.configure(show="")
        self.btn_ver.configure(text="Ocultar")
        self.entry_nueva_pwd.delete(0, "end")
        self.entry_nueva_pwd.insert(0, clave)
        self.entry_confirmar_pwd.delete(0, "end")
        self.entry_confirmar_pwd.insert(0, clave)
        try:
            self.clipboard_clear()
            self.clipboard_append(clave)
            self.lbl_fb_edit.configure(text="Clave generada y copiada al portapapeles.", text_color="#34D399")
        except Exception:
            pass

    def _generar_clave_nuevo(self):
        clave = CriptoSegura.generar_password_robusta(16)
        self.entry_new_pwd.delete(0, "end")
        self.entry_new_pwd.insert(0, clave)
        try:
            self.clipboard_clear()
            self.clipboard_append(clave)
            self.lbl_fb_crear.configure(text="Clave generada y copiada al portapapeles.", text_color="#34D399")
        except Exception:
            pass

    def _ejecutar_cambio_rol(self):
        sel = self.cmb_usuario_edit.get()
        info = self._mapa_usuarios.get(sel, {})
        uname = info.get("username", sel)
        nuevo_rol = self.cmb_rol_edit.get()

        self.btn_guardar_rol.configure(state="disabled", text="Guardando...")
        self.lbl_fb_edit.configure(text="")

        def _bg():
            ok, msg = GestorUsuariosBD.cambiar_rol_usuario_admin(uname, nuevo_rol)
            self.after(0, lambda: self._post_accion_edit(ok, msg, es_rol=True))

        threading.Thread(target=_bg, daemon=True).start()

    def _ejecutar_cambio_pwd(self):
        sel = self.cmb_usuario_edit.get()
        info = self._mapa_usuarios.get(sel, {})
        uname = info.get("username", sel)
        p1 = self.entry_nueva_pwd.get()
        p2 = self.entry_confirmar_pwd.get()

        if len(p1) < 8:
            self.lbl_fb_edit.configure(text="La contraseña debe tener al menos 8 caracteres.", text_color=COLORES["alerta_mostaza"])
            return
        if p1 != p2:
            self.lbl_fb_edit.configure(text="Las contraseñas no coinciden.", text_color=COLORES["alerta_mostaza"])
            return

        self.btn_guardar_pwd.configure(state="disabled", text="Actualizando...")
        self.lbl_fb_edit.configure(text="")

        def _bg():
            ok, msg = GestorUsuariosBD.cambiar_password_admin(uname, p1)
            self.after(0, lambda: self._post_accion_edit(ok, msg, es_rol=False))

        threading.Thread(target=_bg, daemon=True).start()

    def _post_accion_edit(self, ok: bool, msg: str, es_rol: bool):
        if not self.winfo_exists():
            return
        self.btn_guardar_rol.configure(state="normal", text="Guardar Rol")
        self.btn_guardar_pwd.configure(state="normal", text="Actualizar Contraseña ✓")
        if ok:
            self.lbl_fb_edit.configure(text=msg, text_color="#34D399")
            if not es_rol:
                self.entry_nueva_pwd.delete(0, "end")
                self.entry_confirmar_pwd.delete(0, "end")
            self._cargar_usuarios()
        else:
            self.lbl_fb_edit.configure(text=msg, text_color="#F87171")

    def _ejecutar_crear_usuario(self):
        nom = self.entry_new_nombre.get().strip()
        uname = self.entry_new_username.get().strip().lower()
        rol = self.cmb_new_rol.get()
        pwd = self.entry_new_pwd.get()

        if not nom or not uname:
            self.lbl_fb_crear.configure(text="Completa el nombre y el usuario.", text_color=COLORES["alerta_mostaza"])
            return
        if len(pwd) < 8:
            self.lbl_fb_crear.configure(text="La contraseña debe tener al menos 8 caracteres.", text_color=COLORES["alerta_mostaza"])
            return

        self.btn_crear_usuario.configure(state="disabled", text="Creando usuario...")
        self.lbl_fb_crear.configure(text="")

        def _bg():
            ok, msg = GestorUsuariosBD.crear_usuario_admin(uname, nom, rol, pwd)
            self.after(0, lambda: self._post_crear(ok, msg))

        threading.Thread(target=_bg, daemon=True).start()

    def _post_crear(self, ok: bool, msg: str):
        if not self.winfo_exists():
            return
        self.btn_crear_usuario.configure(state="normal", text="+ Crear Usuario en Sistema")
        if ok:
            self.lbl_fb_crear.configure(text=msg, text_color="#34D399")
            self.entry_new_nombre.delete(0, "end")
            self.entry_new_username.delete(0, "end")
            self.entry_new_pwd.delete(0, "end")
            self._cargar_usuarios()
        else:
            self.lbl_fb_crear.configure(text=msg, text_color="#F87171")

    def _ejecutar_eliminar_usuario(self):
        sel = self.cmb_usuario_del.get()
        info = self._mapa_usuarios.get(sel)
        if not info:
            return
        uname = info.get("username", "")

        self.attributes("-topmost", False)
        confirmar = messagebox.askyesno(
            "Confirmar Eliminación de Usuario",
            f"¿Estás seguro de eliminar permanentemente la cuenta '@{uname}'?\nEsta acción revocará su acceso de inmediato.",
            parent=self
        )
        self.attributes("-topmost", True)
        if not confirmar:
            return

        self.btn_eliminar_usuario.configure(state="disabled", text="Eliminando...")
        self.lbl_fb_del.configure(text="")

        def _bg():
            ok, msg = GestorUsuariosBD.eliminar_usuario_admin(uname)
            self.after(0, lambda: self._post_eliminar(ok, msg))

        threading.Thread(target=_bg, daemon=True).start()

    def _post_eliminar(self, ok: bool, msg: str):
        if not self.winfo_exists():
            return
        self.btn_eliminar_usuario.configure(state="normal", text="Eliminar Usuario Definitivamente")
        if ok:
            self.lbl_fb_del.configure(text=msg, text_color="#34D399")
            self._cargar_usuarios()
        else:
            self.lbl_fb_del.configure(text=msg, text_color="#F87171")


class ModalLogin(ctk.CTkToplevel):
    def __init__(self, parent, on_login_success):
        super().__init__(parent)
        self.parent = parent
        self.on_login_success = on_login_success
        self.bloqueado_hasta = 0.0
        self._mostrar_pwd = False

        self.title("OpenTrip ERP - Autenticación de Seguridad")
        ancho, alto = 450, 560
        x = (self.winfo_screenwidth() // 2) - (ancho // 2)
        y = (self.winfo_screenheight() // 2) - (alto // 2)
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.resizable(False, False)
        self.configure(fg_color=COLORES["main_bg"])

        self.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))
        self.attributes("-topmost", True)
        self.grab_set()
        self.focus_force()

        self._construir_interfaz()

    def _construir_interfaz(self):
        self.card = ctk.CTkFrame(
            self,
            fg_color=COLORES["card_bg"],
            corner_radius=14,
            border_width=1,
            border_color=COLORES["header_tabla_bg"]
        )
        self.card.pack(fill="both", expand=True, padx=28, pady=28)

        ctk.CTkLabel(
            self.card,
            text="OpenTrip ERP",
            text_color=COLORES["flecha_amarilla"],
            font=GestorFuentes.fuente_texto(size=36, weight="bold")
        ).pack(pady=(22, 2))

        ctk.CTkLabel(
            self.card,
            text="Sistema Open Source para Agencias de Viajes",
            text_color=COLORES["texto_gris"],
            font=GestorFuentes.fuente_texto(size=13)
        ).pack(pady=(0, 18))

        ctk.CTkLabel(
            self.card,
            text="Usuario",
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(4, 4))

        self.entry_usuario = ctk.CTkEntry(
            self.card,
            height=42,
            placeholder_text="Ej. admin, asesor_1...",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["header_tabla_bg"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=14)
        )
        self.entry_usuario.pack(fill="x", padx=32, pady=(0, 14))

        ctk.CTkLabel(
            self.card,
            text="Contraseña",
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(2, 4))

        frame_pwd = ctk.CTkFrame(self.card, fg_color="transparent")
        frame_pwd.pack(fill="x", padx=32, pady=(0, 14))
        frame_pwd.grid_columnconfigure(0, weight=1)

        self.entry_password = ctk.CTkEntry(
            frame_pwd,
            height=42,
            show="*",
            placeholder_text="••••••••••••",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["header_tabla_bg"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=14)
        )
        self.entry_password.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.btn_toggle_pwd = ctk.CTkButton(
            frame_pwd,
            text="Ver",
            width=54,
            height=42,
            fg_color=COLORES["header_tabla_bg"],
            hover_color=COLORES["btn_refresh_hover"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self._alternar_visibilidad_password
        )
        self.btn_toggle_pwd.grid(row=0, column=1)

        self.var_recordar = ctk.BooleanVar(value=True)
        self.chk_recordar = ctk.CTkCheckBox(
            self.card,
            text="Mantener sesión iniciada en este equipo",
            variable=self.var_recordar,
            fg_color=COLORES["sidebar_activo"],
            hover_color=COLORES["btn_nuevo_hover"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13)
        )
        self.chk_recordar.pack(anchor="w", padx=32, pady=(2, 12))

        self.lbl_estado = ctk.CTkLabel(
            self.card,
            text="",
            text_color=COLORES["alerta_mostaza"],
            font=GestorFuentes.fuente_texto(size=12),
            wraplength=320
        )
        self.lbl_estado.pack(pady=(0, 8))

        self.btn_login = ctk.CTkButton(
            self.card,
            text="Iniciar Sesión",
            height=44,
            fg_color=COLORES["btn_nuevo_bg"],
            hover_color=COLORES["btn_nuevo_hover"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=15, weight="bold"),
            command=self._intentar_login
        )
        self.btn_login.pack(fill="x", padx=32, pady=(4, 10))

        self.btn_config_bd = ctk.CTkButton(
            self.card,
            text="🔌 Configurar BD (Local / Servidor)",
            height=32,
            fg_color="transparent",
            border_width=1,
            border_color=COLORES["btn_outline_borde"],
            hover_color=COLORES["btn_outline_hover"],
            text_color=COLORES["alerta_mostaza"],
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            command=self._abrir_config_conexion
        )
        self.btn_config_bd.pack(fill="x", padx=32, pady=(0, 6))

        self.btn_salir_app = ctk.CTkButton(
            self.card,
            text="Salir de OpenTrip ERP",
            height=30,
            fg_color="transparent",
            hover_color=COLORES["danger_bg"],
            text_color=COLORES["texto_gris"],
            font=GestorFuentes.fuente_texto(size=12),
            command=lambda: os._exit(0)
        )
        self.btn_salir_app.pack(pady=(0, 10))

        self.entry_usuario.bind("<Return>", lambda _: self.entry_password.focus_set())
        self.entry_password.bind("<Return>", lambda _: self._intentar_login())
        self.after(150, lambda: self.entry_usuario.focus_set())

    def _abrir_config_conexion(self):
        from ui_conexion import DialogoConexionBD
        DialogoConexionBD(self)

    def _alternar_visibilidad_password(self):
        self._mostrar_pwd = not self._mostrar_pwd
        self.entry_password.configure(show="" if self._mostrar_pwd else "*")
        self.btn_toggle_pwd.configure(text="Ocultar" if self._mostrar_pwd else "Ver")

    def _intentar_login(self):
        ahora = time.time()
        if ahora < self.bloqueado_hasta:
            restante = int(self.bloqueado_hasta - ahora)
            self.lbl_estado.configure(
                text=f"Cuenta bloqueada en servidor. Espera {restante}s para volver a intentar."
            )
            return

        username = self.entry_usuario.get().strip().lower()
        password = self.entry_password.get()

        if not username or not password:
            self.lbl_estado.configure(text="Ingresa tu usuario y contraseña.")
            return

        self.btn_login.configure(state="disabled", text="Verificando credenciales...")
        self.lbl_estado.configure(text="")
        self.update_idletasks()

        def _proceso_verificacion():
            try:
                registro = GestorUsuariosBD.consultar_login_remoto(username)
            except Exception as e:
                print(f"Aviso RPC login (validando fallback SQLite firmado): {e}")
                registro = GestorUsuariosBD.obtener_usuario_sqlite_firmado(username)

            if not registro or registro.get("status") == "no_encontrado":
                self.after(0, lambda: self._mostrar_error_simple("Usuario o contraseña incorrectos."))
                return

            if registro.get("status") == "bloqueado":
                seg_rest = int(registro.get("segundos_restantes") or GestorUsuariosBD.SEGUNDOS_BLOQUEO)
                self.after(0, lambda: self._activar_bloqueo_bd(seg_rest))
                return

            if registro.get("status") == "inactivo":
                self.after(0, lambda: self._mostrar_error_simple("Esta cuenta de usuario se encuentra desactivada."))
                return

            if not CriptoSegura.verificar_firma_rol(registro):
                self.after(0, lambda: self._mostrar_error_simple("Error de integridad de permisos. Contacta al administrador."))
                return

            if CriptoSegura.verificar_password(
                password,
                registro.get("password_hash", ""),
                registro.get("salt", "")
            ):
                try:
                    GestorUsuariosBD.limpiar_intentos_fallidos_bd(username)
                    SessionManager.iniciar_sesion(registro)
                    SessionManager.usando_password_default = (
                        password == SessionManager.PASSWORDS_PREDETERMINADAS.get(username)
                    )
                    if self.var_recordar.get():
                        SessionManager.guardar_sesion_persistente(
                            registro.get("id", 0),
                            registro["username"]
                        )
                    else:
                        SessionManager.eliminar_lock_local()
                    self.after(0, self._finalizar_exito)
                except PermissionError:
                    self.after(0, lambda: self._mostrar_error_simple("Integridad de rol rechazada."))
            else:
                res_fallo = GestorUsuariosBD.registrar_intento_fallido_bd(username)
                if res_fallo.get("status") == "bloqueado":
                    seg_rest = int(res_fallo.get("segundos_restantes") or GestorUsuariosBD.SEGUNDOS_BLOQUEO)
                    self.after(0, lambda: self._activar_bloqueo_bd(seg_rest))
                else:
                    restantes = res_fallo.get("intentos_restantes")
                    msg = (
                        f"Usuario o contraseña incorrectos. ({restantes} intentos restantes)"
                        if restantes is not None
                        else "Usuario o contraseña incorrectos."
                    )
                    self.after(0, lambda: self._mostrar_error_simple(msg))

        threading.Thread(target=_proceso_verificacion, daemon=True).start()

    def _mostrar_error_simple(self, mensaje: str):
        if self.winfo_exists():
            self.btn_login.configure(state="normal", text="Iniciar Sesión")
            self.lbl_estado.configure(text=mensaje)

    def _activar_bloqueo_bd(self, segundos: int):
        self.bloqueado_hasta = time.time() + max(1, segundos)
        self._iniciar_cuenta_regresiva_bloqueo()

    def _iniciar_cuenta_regresiva_bloqueo(self):
        restante = int(self.bloqueado_hasta - time.time())
        if restante > 0 and self.winfo_exists():
            self.btn_login.configure(state="disabled", text=f"Bloqueado ({restante}s)")
            self.lbl_estado.configure(
                text=f"Cuenta bloqueada por múltiples intentos fallidos. Espera {restante}s."
            )
            self.after(1000, self._iniciar_cuenta_regresiva_bloqueo)
        elif self.winfo_exists():
            self.btn_login.configure(state="normal", text="Iniciar Sesión")
            self.lbl_estado.configure(text="Puedes intentar iniciar sesión nuevamente.")

    def _finalizar_exito(self):
        self.grab_release()
        self.destroy()
        if callable(self.on_login_success):
            self.on_login_success()