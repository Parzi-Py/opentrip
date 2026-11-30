# -*- coding: utf-8 -*-
"""
Propuesta 4: Paridad de Esquema Dual (SQLite <-> PostgreSQL) y Ciclo de Respaldo/Restauración
Ubicación: codigo de mantenimiento/test_paridad_esquema_respaldo.py
Genera:    codigo de mantenimiento/reporte_errores_paridad_esquema.txt
"""

import os
import re
import sys
import json
import sqlite3
import tempfile
import traceback
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_paridad_esquema.txt")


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


def _parsear_tablas_sql(sql_text: str) -> dict[str, set[str]]:
    tablas = {}
    patron_tabla = re.compile(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)\s*\((.*?)\);",
        re.IGNORECASE | re.DOTALL,
    )
    for m in patron_tabla.finditer(sql_text):
        tname = m.group(1).strip().lower()
        body = m.group(2)
        cols = set()
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("--"):
                continue
            upper = line.upper()
            if upper.startswith(("PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "CHECK", "CONSTRAINT")):
                continue
            col_name = line.split()[0].strip('"`').lower()
            cols.add(col_name)
        tablas[tname] = cols
    return tablas


def main():
    inicio = datetime.now()
    resultados = []
    errores = []

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_paridad_")
    db_path = os.path.join(tmp_dir, "paridad.db")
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
    import local_db_adapter
    from respaldos_manager import RespaldosManager

    # 1. Paridad exacta de tablas y columnas entre SQLite y supabase_schema.sql
    def test_paridad_tablas_columnas():
        local_db_adapter.asegurar_esquema_local(db_path)
        sqlite_tablas = {}
        with sqlite3.connect(db_path) as conn:
            tnames = [
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
                ).fetchall()
            ]
            for t in tnames:
                cols = {r[1].lower() for r in conn.execute(f'PRAGMA table_info("{t}")').fetchall()}
                sqlite_tablas[t.lower()] = cols

        sql_path = db_config.ruta_schema_sql()
        assert sql_path.exists(), "No existe supabase_schema.sql"
        pg_tablas = _parsear_tablas_sql(sql_path.read_text(encoding="utf-8"))

        solo_sqlite = set(sqlite_tablas.keys()) - set(pg_tablas.keys())
        solo_pg = set(pg_tablas.keys()) - set(sqlite_tablas.keys())
        assert not solo_sqlite and not solo_pg, f"Diferencia de tablas: solo_sqlite={solo_sqlite}, solo_pg={solo_pg}"

        diffs_cols = []
        for t in sorted(sqlite_tablas.keys()):
            c_sq = sqlite_tablas[t]
            c_pg = pg_tablas[t]
            if c_sq != c_pg:
                diffs_cols.append(f"{t}: sqlite-pg={c_sq - c_pg}, pg-sqlite={c_pg - c_sq}")
        assert not diffs_cols, f"Diferencias de columnas:\n" + "\n".join(diffs_cols)
        return f"Paridad 100% verificada en {len(sqlite_tablas)} tablas y todas sus columnas"

    correr("1. Paridad de tablas y columnas (SQLite vs PostgreSQL)", test_paridad_tablas_columnas)

    # 2. Paridad de funciones RPC usadas en el código
    def test_paridad_rpcs():
        rpcs_usadas = set()
        pat_rpc = re.compile(r'\.rpc\(\s*["\'](\w+)["\']')
        for dirpath, _, filenames in os.walk(ROOT_DIR):
            if os.path.basename(dirpath) in ("__pycache__", "codigo de mantenimiento"):
                continue
            for fn in filenames:
                if fn.endswith(".py"):
                    txt = open(os.path.join(dirpath, fn), "r", encoding="utf-8", errors="ignore").read()
                    rpcs_usadas.update(pat_rpc.findall(txt))

        sql_txt = db_config.ruta_schema_sql().read_text(encoding="utf-8")
        rpcs_pg = set(re.findall(r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+(\w+)\s*\(", sql_txt, re.IGNORECASE))
        faltantes_local = [r for r in rpcs_usadas if not hasattr(local_db_adapter.LocalSQLiteClient, f"_rpc_{r}")]
        faltantes_pg = [r for r in rpcs_usadas if r not in rpcs_pg]
        assert not faltantes_local, f"RPCs faltantes en LocalSQLiteClient: {faltantes_local}"
        assert not faltantes_pg, f"RPCs faltantes en supabase_schema.sql: {faltantes_pg}"
        return f"{len(rpcs_usadas)} RPCs verificadas en ambos motores"

    correr("2. Paridad de funciones RPC en ambos motores", test_paridad_rpcs)

    # 3. Ciclo completo Exportar JSON -> Borrar BD -> Regenerar -> Restaurar
    def test_ciclo_respaldo_restauracion():
        base_datos.reiniciar_conexion()
        base_datos.inicializar_bd()
        c1 = base_datos.supabase.table("clientes").insert({"nombre": "Viajero Backup", "puntos": 120}).execute().data[0]
        base_datos.supabase.table("habitaciones").insert({
            "id_cliente": c1["id"], "titular": "Viajero Backup", "costo_habitacion": 2500.0,
            "saldo_pendiente": 2500.0, "asesor": "Asesor 1",
        }).execute()

        ruta_json = os.path.join(tmp_dir, "backup_ciclo.json")
        RespaldosManager.generar_respaldo_local_unico(ruta_json)
        data_backup = json.loads(open(ruta_json, "r", encoding="utf-8").read())
        assert len(data_backup["clientes"]) >= 1 and len(data_backup["habitaciones"]) >= 1

        # Simular pérdida de BD y reconstrucción en una BD limpia nueva
        db_restaurada = os.path.join(tmp_dir, "paridad_restaurada.db")
        os.environ["LOCAL_DB_PATH"] = db_restaurada
        db_config.generar_tablas_bd()

        # Restaurar tablas desde el JSON
        for tabla, filas in data_backup.items():
            if not filas:
                continue
            if tabla == "configuracion":
                base_datos.supabase.table(tabla).delete().neq("id", -1).execute()
            if tabla == "asesores":
                base_datos.supabase.table(tabla).delete().neq("id", -1).execute()
            base_datos.supabase.table(tabla).insert(filas).execute()

        cli_rest = base_datos.supabase.table("clientes").select("*").eq("nombre", "Viajero Backup").execute().data
        assert len(cli_rest) == 1 and cli_rest[0]["puntos"] == 120
        return "Ciclo exportar -> destruir BD -> regenerar -> restaurar OK"

    correr("3. Ciclo completo de respaldo y restauración JSON", test_ciclo_respaldo_restauracion)

    _escribir_reporte("REPORTE DE PARIDAD DE ESQUEMA Y RESPALDO — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
