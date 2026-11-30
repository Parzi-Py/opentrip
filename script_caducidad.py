# script_caducidad.py
import threading
import time
from datetime import datetime, timedelta
from utilidades import Utilidades
from base_datos import supabase


def ejecutar_con_reintentos(funcion_supabase, *args, **kwargs):
    max_intentos = 3
    intentos = 0
    while intentos < max_intentos:
        try:
            return funcion_supabase(*args, **kwargs)
        except Exception as e:
            intentos += 1
            error_str = str(e)
            if "10035" in error_str or "timeout" in error_str.lower():
                print(f"⚠️ Alerta de red (Intento {intentos}/{max_intentos}): Reintentando conexión...")
                time.sleep(2 * intentos)
                if intentos == max_intentos:
                    print(f"❌ No se pudo restablecer la conexión tras {max_intentos} intentos.")
                    return None
            else:
                print(f"Error en operación de base de datos: {e}")
                raise


def ejecutar_motor_caducidad():
    """Calcula la vigencia de 2 años y ajusta rangos de lealtad en lote (sin N+1)."""
    try:
        hoy = datetime.now()
        hace_dos_anios = (hoy - timedelta(days=730)).strftime("%Y-%m-%d")

        # 1. Obtener todos los clientes en una sola consulta
        res_cli = ejecutar_con_reintentos(
            lambda: supabase.table("clientes")
            .select("id, puntos_historicos, nivel_calculado, nivel_manual")
            .execute()
        )
        if not res_cli or not res_cli.data:
            return

        # 2. Descargar TODO el historial vigente (últimos 730 días) en una sola consulta
        res_puntos = ejecutar_con_reintentos(
            lambda: supabase.table("historial_puntos")
            .select("id_cliente, cantidad")
            .gte("fecha", hace_dos_anios)
            .execute()
        )

        puntos_por_cliente: dict[int, int] = {}
        for reg in (res_puntos.data if res_puntos and res_puntos.data else []):
            cid = reg.get("id_cliente")
            if cid is not None:
                puntos_por_cliente[cid] = puntos_por_cliente.get(cid, 0) + int(reg.get("cantidad") or 0)

        jerarquia = ["Bronce", "Plata", "Oro", "Platino", "Diamante"]

        # 3. Evaluar en memoria y actualizar únicamente los clientes con cambios reales
        for cliente in res_cli.data:
            if cliente.get("nivel_manual"):
                continue

            id_cli = cliente["id"]
            nivel_actual = cliente.get("nivel_calculado") or "Bronce"
            puntos_actuales = int(cliente.get("puntos_historicos") or 0)
            puntos_vigentes = puntos_por_cliente.get(id_cli, 0)

            nivel_merecido = Utilidades.calcular_nivel_lealtad(puntos_vigentes)

            idx_actual = jerarquia.index(nivel_actual) if nivel_actual in jerarquia else 0
            idx_merecido = jerarquia.index(nivel_merecido) if nivel_merecido in jerarquia else 0

            nuevo_nivel = nivel_actual
            if idx_merecido < idx_actual:
                nuevo_nivel = Utilidades.degradar_nivel_vencido(nivel_actual)
            elif idx_merecido > idx_actual:
                nuevo_nivel = nivel_merecido

            if nuevo_nivel != nivel_actual or puntos_vigentes != puntos_actuales:
                ejecutar_con_reintentos(
                    lambda cid=id_cli, pv=puntos_vigentes, nn=nuevo_nivel: supabase.table("clientes")
                    .update({
                        "puntos_historicos": pv,
                        "nivel_calculado": nn,
                    })
                    .eq("id", cid)
                    .execute()
                )

    except Exception as e:
        print(f"Error en el motor de caducidad: {e}")


def iniciar_auditoria_lealtad():
    """Llamar a esta función desde el __init__ de main.py"""
    threading.Thread(target=ejecutar_motor_caducidad, daemon=True).start()