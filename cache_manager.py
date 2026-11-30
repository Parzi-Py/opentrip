import threading


class CacheManager:
    _lock = threading.RLock()
    _memoria_cache = {}
    _firmas_remotas = {}

    PREFIJOS_OPERATIVOS = (
        "clientes",
        "clientes_ui_completo_",
        "grupos",
        "grupos_ui",
        "finanzas",
        "finanzas_cache",
        "alertas",
        "alertas_",
        "metas",
        "metas_cache_",
        "reportes",
    )

    @classmethod
    def obtener_datos(cls, clave):
        """Retorna los datos en caché si existen."""
        with cls._lock:
            return cls._memoria_cache.get(clave, None)

    @classmethod
    def guardar_datos(cls, clave, datos, firma):
        """Guarda datos y su firma digital de validación."""
        with cls._lock:
            cls._memoria_cache[clave] = datos
            cls._firmas_remotas[clave] = firma

    @classmethod
    def validar_firma(cls, clave, nueva_firma):
        """Compara si los datos remotos cambiaron respecto a la caché."""
        with cls._lock:
            return cls._firmas_remotas.get(clave) == nueva_firma

    @classmethod
    def invalidar(cls, clave):
        """Fuerza la recarga borrando la caché de una clave específica."""
        with cls._lock:
            cls._memoria_cache.pop(clave, None)
            cls._firmas_remotas.pop(clave, None)

    @classmethod
    def invalidar_por_prefijo(cls, prefijo: str):
        """Elimina todas las entradas en caché y firmas cuya clave inicie con el prefijo indicado."""
        if not prefijo:
            return
        with cls._lock:
            claves_mem = [k for k in cls._memoria_cache.keys() if str(k).startswith(prefijo)]
            for k in claves_mem:
                del cls._memoria_cache[k]

            claves_sig = [k for k in cls._firmas_remotas.keys() if str(k).startswith(prefijo)]
            for k in claves_sig:
                del cls._firmas_remotas[k]

    @classmethod
    def invalidar_todo_operativo(cls):
        """Limpia todas las variantes operativas y por rol de la sesión."""
        with cls._lock:
            for prefijo in cls.PREFIJOS_OPERATIVOS:
                cls.invalidar_por_prefijo(prefijo)