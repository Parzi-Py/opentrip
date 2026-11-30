# -*- coding: utf-8 -*-
"""
Propuesta 1: Suite de Estrés, Concurrencia e Invariantes Financieros
Ubicación: codigo de mantenimiento/test_estres_finanzas.py
Genera:    codigo de mantenimiento/reporte_errores_estres_finanzas.txt
"""

import os
import sys
import sqlite3
import tempfile
import traceback
from decimal import Decimal
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import MagicMock

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_estres_finanzas.txt")


def _escribir_reporte(titulo: str, inicio: datetime, resultados: list, errores: list):
    dur = (datetime.now() - inicio).total_seconds()
    lineas = [
        "=" * 78,
        titulo,
        "=" * 78,
        f"Fecha de ejecución : {inicio.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Duración           : {dur:.2f} s",
        f"Pruebas totales    : {len(resultados)}",
        f"Exitosas           : {len(resultados) - len(errores)}",
        f"Con errores        : {len(errores)}",
        "=" * 78,
        "",
        "RESUMEN:",
        "-" * 78,
    ]
    for estado, nombre, detalle in resultados:
        lineas.append(f"[{estado:5}] {nombre} :: {detalle}")
    lineas.extend(["", "DETALLE DE ERRORES:", "-" * 78])
    if not errores:
        lineas.append("0 errores detectados.")
    else:
        for i, err in enumerate(errores, 1):
            lineas.append(f"ERROR #{i}: {err['prueba']}")
            lineas.append(f"Mensaje : {err['error']}")
            lineas.append(err["traceback"].rstrip())
            lineas.append("-" * 78)
    with open(REPORTE_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


def main():
    inicio = datetime.now()
    resultados = []
    errores = []

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_stress_")
    db_path = os.path.join(tmp_dir, "stress.db")
    os.environ["APPDATA"] = tmp_dir
    os.environ["DB_MODE"] = "local"
    os.environ["LOCAL_DB_PATH"] = db_path

    def correr(nombre, fn):
        try:
            det = fn()
            resultados.append(("OK", nombre, det or "OK"))
            print(f"  [OK]   {nombre}")
        except Exception as e:
            resultados.append(("ERROR", nombre, str(e)))
            errores.append({"prueba": nombre, "error": str(e), "traceback": traceback.format_exc()})
            print(f"  [FAIL] {nombre} -> {e}")

    import db_config
    import base_datos
    import auth_manager
    from servicios.finanzas_service import FinanzasService

    db_config.generar_tablas_bd()
    pwd_hash = "stress_hash"
    firma = auth_manager.CriptoSegura.firmar_rol("admin", "admin", pwd_hash)
    auth_manager.SessionManager.iniciar_sesion({
        "id": 1, "username": "admin", "nombre_asesor": "Administrador",
        "rol": "admin", "password_hash": pwd_hash, "rol_hmac": firma,
    })

    # 1. Concurrencia multi-hilo sobre habitaciones compartidas
    def test_concurrencia_abonos():
        cli = base_datos.supabase.table("clientes").insert({"nombre": "Cliente Estrés"}).execute().data[0]
        habs_ids = []
        for idx in range(3):
            h = base_datos.supabase.table("habitaciones").insert({
                "id_cliente": cli["id"],
                "titular": f"Titular {idx}",
                "costo_habitacion": 5000.00,
                "costo_transporte": 0.00,
                "descuento_referidos": 0.00,
                "monto_abonado": 0.00,
                "saldo_pendiente": 5000.00,
                "asesor": "Asesor 1",
            }).execute().data[0]
            habs_ids.append(h["id"])

        def _worker(n):
            hid = habs_ids[n % 3]
            folio = f"ING-STRESS-{n:03d}"
            base_datos.supabase.rpc("rpc_registrar_ingreso", {
                "p_folio": folio,
                "p_monto": "250.00",
                "p_forma_pago": "Transferencia",
                "p_fecha": "2026-11-30",
                "p_concepto": f"Abono concurrente {n}",
                "p_es_extraordinario": False,
                "p_id_hab_principal": hid,
                "p_ids_habitaciones": [hid],
                "p_id_cliente_payer": cli["id"],
            }).execute()
            return folio

        folios = []
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = [pool.submit(_worker, i) for i in range(18)]
            for f in as_completed(futs):
                folios.append(f.result())

        # Cada habitación recibió 6 abonos de $250 = $1,500
        for hid in habs_ids:
            h = base_datos.supabase.table("habitaciones").select("*").eq("id", hid).single().execute().data
            pagos_h = base_datos.supabase.table("pagos").select("cantidad").eq("id_habitacion", hid).execute().data
            suma_pagos = sum(Decimal(str(p["cantidad"])) for p in pagos_h)
            assert suma_pagos == Decimal("1500.00"), f"Hab {hid} suma_pagos={suma_pagos}"
            assert Decimal(str(h["monto_abonado"])) == Decimal("1500.00")
            assert Decimal(str(h["saldo_pendiente"])) == Decimal("3500.00")
        return "18 abonos en 12 hilos paralelos sin descuadres ni bloqueos"

    correr("1. Concurrencia multi-hilo en abonos", test_concurrencia_abonos)

    # 2. Aritmética decimal con centavos y cascada multi-habitación
    def test_decimales_y_cascada():
        cli = base_datos.supabase.table("clientes").insert({"nombre": "Cliente Centavos"}).execute().data[0]
        h1 = base_datos.supabase.table("habitaciones").insert({
            "id_cliente": cli["id"], "titular": "Hab A",
            "costo_habitacion": 1000.00, "costo_transporte": 333.33,
            "descuento_referidos": 0.00, "monto_abonado": 0.00,
            "saldo_pendiente": 1333.33, "asesor": "Asesor 1",
        }).execute().data[0]
        h2 = base_datos.supabase.table("habitaciones").insert({
            "id_cliente": cli["id"], "titular": "Hab B",
            "costo_habitacion": 500.00, "costo_transporte": 0.00,
            "descuento_referidos": 0.00, "monto_abonado": 0.00,
            "saldo_pendiente": 500.00, "asesor": "Asesor 1",
        }).execute().data[0]

        folio = FinanzasService.registrar_ingreso_transaccional(
            monto=1500.00, forma_pago="Efectivo", fecha_db="2026-11-30",
            concepto="Cascada centavos", es_extraordinario=False,
            viaje_data={
                "aplicar_consolidado": True,
                "id_hab_principal": h1["id"],
                "habitaciones_del_viaje": [h1, h2],
                "id_cliente_pagador": cli["id"],
                "nombre_pagador_real": "Cliente Centavos",
            },
        )
        h1_p = base_datos.supabase.table("habitaciones").select("*").eq("id", h1["id"]).single().execute().data
        h2_p = base_datos.supabase.table("habitaciones").select("*").eq("id", h2["id"]).single().execute().data
        assert abs(float(h1_p["saldo_pendiente"])) <= 0.01 and h1_p["estado_pago"] == "Liquidado"
        assert abs(float(h2_p["monto_abonado"]) - 166.67) <= 0.01
        assert abs(float(h2_p["saldo_pendiente"]) - 333.33) <= 0.01

        # Reversión total
        FinanzasService.eliminar_movimiento_transaccional(folio)
        h1_r = base_datos.supabase.table("habitaciones").select("*").eq("id", h1["id"]).single().execute().data
        h2_r = base_datos.supabase.table("habitaciones").select("*").eq("id", h2["id"]).single().execute().data
        assert abs(float(h1_r["saldo_pendiente"]) - 1333.33) <= 0.01
        assert abs(float(h2_r["saldo_pendiente"]) - 500.00) <= 0.01
        return "Centavos ($333.33), cascada y reversión exactas"

    correr("2. Aritmética decimal, cascada y reversión", test_decimales_y_cascada)

    # 3. Validación global de invariantes contables en toda la BD
    def test_invariantes_contables():
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            habs = conn.execute("SELECT * FROM habitaciones").fetchall()
            for h in habs:
                costo_neto = (
                    Decimal(str(h["costo_habitacion"] or 0))
                    + Decimal(str(h["costo_transporte"] or 0))
                    - Decimal(str(h["descuento_referidos"] or 0))
                )
                row_sum = conn.execute(
                    "SELECT COALESCE(SUM(cantidad), 0) FROM pagos WHERE id_habitacion = ? AND tipo = 'Ingreso'",
                    (h["id"],),
                ).fetchone()[0]
                abonado_real = Decimal(str(row_sum))
                saldo_esperado = max(Decimal("0.00"), costo_neto - abonado_real)
                assert abs(Decimal(str(h["monto_abonado"])) - abonado_real) <= Decimal("0.01")
                assert abs(Decimal(str(h["saldo_pendiente"])) - saldo_esperado) <= Decimal("0.01")
        return f"{len(habs)} habitaciones verificadas contra el libro mayor de pagos"

    correr("3. Invariantes contables globales (habitaciones vs pagos)", test_invariantes_contables)

    # 4. Rollback atómico ante fallo en RPC local
    def test_rollback_rpc():
        antes = len(base_datos.supabase.table("pagos").select("id").execute().data)
        try:
            base_datos.supabase.rpc("rpc_inexistente_fallo", {}).execute()
            raise AssertionError("Debía fallar RPC inexistente")
        except RuntimeError:
            pass
        despues = len(base_datos.supabase.table("pagos").select("id").execute().data)
        assert antes == despues
        return "Manejo de fallo RPC sin corrupción de registros"

    correr("4. Aislamiento y rollback ante fallo RPC", test_rollback_rpc)

    _escribir_reporte("REPORTE DE ESTRÉS Y FINANZAS — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
