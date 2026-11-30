# base_datos.py
import time
import queue
import httpx
from supabase import create_client, Client

from db_config import (
    cargar_config_conexion,
    DEFAULT_AGENCY_NAME,
    DEFAULT_AGENCY_ADDRESS,
    DEFAULT_AGENCY_RNT,
)
from local_db_adapter import LocalSQLiteClient

POOL_SIZE = 4

_TRANSIENT_ERRORS = (
    "ConnectionTerminated",
    "deque mutated",
    "ServerDisconnected",
    "RemoteProtocolError",
    "ReadTimeout",
    "ConnectError",
    "PoolTimeout",
)


def _configurar_sesion_http1(cliente: Client) -> None:
    """
    Fuerza el uso de HTTP/1.1 con keep-alive dentro de PostgREST.
    Evita errores <ConnectionTerminated error_code:9> y multiplexación inestable.
    """
    try:
        sesion_anterior = cliente.postgrest.session
        headers_actuales = dict(sesion_anterior.headers)
        base_url_actual = str(sesion_anterior.base_url)
        nueva_sesion = httpx.Client(
            base_url=base_url_actual,
            headers=headers_actuales,
            timeout=httpx.Timeout(25.0, connect=10.0),
            http2=False,
            limits=httpx.Limits(
                max_keepalive_connections=4,
                max_connections=8,
                keepalive_expiry=15.0,
            ),
        )
        cliente.postgrest.session = nueva_sesion
        try:
            sesion_anterior.close()
        except Exception:
            pass
    except Exception as e:
        print(f"⚠️ Aviso ajustando sesión HTTP/1.1: {e}")


class _NegatedRequestBuilder:
    """Proxy intermedio para soportar la propiedad `.not_` (ej. `.not_.is_(...)`)."""

    def __init__(self, parent_builder: "_ThreadSafeRequestBuilder"):
        self._parent = parent_builder

    def __getattr__(self, name: str):
        def _recorded_negated(*args, **kwargs):
            nueva_cadena = self._parent._chain + (
                ("not_", None, None),
                (name, args, kwargs),
            )
            return _ThreadSafeRequestBuilder(
                self._parent._pool,
                self._parent._url,
                self._parent._key,
                self._parent._root_call,
                nueva_cadena,
            )

        return _recorded_negated


class _ThreadSafeRequestBuilder:
    """
    Graba de forma inmutable la cadena de llamadas (.table().select().eq()...)
    y la ejecuta en .execute() tomando un cliente exclusivo del pool.
    """

    def __init__(self, pool: queue.Queue, url: str, key: str, root_call: tuple, chain: tuple = ()):
        self._pool = pool
        self._url = url
        self._key = key
        self._root_call = root_call
        self._chain = chain

    def _construir_y_ejecutar(self, cliente: Client):
        root_name, root_args, root_kwargs = self._root_call
        query = getattr(cliente, root_name)(*root_args, **root_kwargs)
        for method_name, args, kwargs in self._chain:
            if args is None and kwargs is None:
                query = getattr(query, method_name)
            else:
                query = getattr(query, method_name)(*args, **kwargs)
        return query.execute()

    def execute(self):
        ultimo_error = None
        for intento in range(4):
            cliente = self._pool.get()
            try:
                return self._construir_y_ejecutar(cliente)
            except Exception as e:
                ultimo_error = e
                if any(msg in str(e) for msg in _TRANSIENT_ERRORS):
                    _configurar_sesion_http1(cliente)
                else:
                    raise
            finally:
                self._pool.put(cliente)

            time.sleep(0.25 * (intento + 1))

        raise ultimo_error

    def __getattr__(self, name: str):
        if name == "not_":
            return _NegatedRequestBuilder(self)

        def _recorded(*args, **kwargs):
            nueva_cadena = self._chain + ((name, args, kwargs),)
            return _ThreadSafeRequestBuilder(
                self._pool, self._url, self._key, self._root_call, nueva_cadena
            )

        return _recorded


class SupabaseThreadSafeClient:
    """Cliente global concurrente respaldado por un pool de clientes Supabase."""

    def __init__(self, url: str, key: str):
        self._url = url
        self._key = key
        self._pool: queue.Queue[Client] = queue.Queue(maxsize=POOL_SIZE)
        for _ in range(POOL_SIZE):
            cliente = create_client(self._url, self._key)
            _configurar_sesion_http1(cliente)
            self._pool.put(cliente)

    def table(self, nombre_tabla: str) -> _ThreadSafeRequestBuilder:
        return _ThreadSafeRequestBuilder(self._pool, self._url, self._key, ("table", (nombre_tabla,), {}))

    def from_(self, nombre_tabla: str) -> _ThreadSafeRequestBuilder:
        return _ThreadSafeRequestBuilder(self._pool, self._url, self._key, ("from_", (nombre_tabla,), {}))

    def rpc(self, fn: str, params: dict = None) -> _ThreadSafeRequestBuilder:
        return _ThreadSafeRequestBuilder(self._pool, self._url, self._key, ("rpc", (fn, params or {}), {}))

    def __getattr__(self, name: str):
        cliente = self._pool.get()
        try:
            return getattr(cliente, name)
        finally:
            self._pool.put(cliente)


class DatabaseClientProxy:
    """
    Proxy dinámico que delega todas las operaciones a:
    - LocalSQLiteClient (modo 'local')
    - SupabaseThreadSafeClient (modo 'server')
    Permite cambiar de modo en tiempo de ejecución sin romper imports existentes.
    """

    def __init__(self):
        self._backend = None
        self.modo_actual = "local"
        self.reiniciar()

    def reiniciar(self):
        cfg = cargar_config_conexion()
        modo = cfg.get("db_mode", "local")
        url = (cfg.get("supabase_url") or "").strip()
        key = (cfg.get("supabase_key") or "").strip()

        if modo == "server" and url and key:
            try:
                self._backend = SupabaseThreadSafeClient(url, key)
                self.modo_actual = "server"
                return
            except Exception as e:
                print(f"⚠️ No se pudo inicializar el servidor remoto, usando BD local: {e}")

        db_path = cfg.get("local_db_path") or "opentrip_local.db"
        self._backend = LocalSQLiteClient(db_path)
        self.modo_actual = "local"

    def table(self, nombre_tabla: str):
        return self._backend.table(nombre_tabla)

    def from_(self, nombre_tabla: str):
        return self._backend.from_(nombre_tabla)

    def rpc(self, fn: str, params: dict = None):
        return self._backend.rpc(fn, params)

    def __getattr__(self, name: str):
        return getattr(self._backend, name)


# Cliente global unificado (Local SQLite o Servidor Supabase según configuración)
supabase = DatabaseClientProxy()


def reiniciar_conexion():
    """Recarga la configuración de conexión y reinicia el backend activo."""
    supabase.reiniciar()


def obtener_modo_bd() -> str:
    """Retorna 'local' o 'server' según el backend activo."""
    return supabase.modo_actual


def inicializar_bd() -> bool:
    """Verifica la conexión y asegura que los datos base existan en la BD activa."""
    try:
        res_config = supabase.table("configuracion").select("*").execute()
        if not res_config.data:
            print("🚀 Inicializando configuración base de la agencia...")
            supabase.table("configuracion").insert({
                "nombre_agencia": DEFAULT_AGENCY_NAME,
                "direccion": DEFAULT_AGENCY_ADDRESS,
                "rnt": DEFAULT_AGENCY_RNT,
            }).execute()
            res_config = supabase.table("configuracion").select("*").execute()

        res_asesores = supabase.table("asesores").select("*").execute()
        if not res_asesores.data:
            print("👥 Creando perfiles de Asesores por defecto...")
            supabase.table("asesores").insert([
                {"nombre": "Asesor 1", "telefono": "Por asignar"},
                {"nombre": "Asesor 2", "telefono": "Por asignar"},
            ]).execute()

        modo_str = "BD Local (SQLite)" if supabase.modo_actual == "local" else "Servidor Remoto (Supabase)"
        print(f"✅ Conexión establecida [{modo_str}] y base de datos lista.")
        if res_config.data:
            print(f"🏢 Agencia activa: {res_config.data[0].get('nombre_agencia')}")
        return True
    except Exception as e:
        print(f"❌ Error al conectar o inicializar base de datos:\n{e}")
        return False


if __name__ == "__main__":
    inicializar_bd()
