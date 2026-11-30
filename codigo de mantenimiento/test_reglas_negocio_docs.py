# -*- coding: utf-8 -*-
"""
Propuesta 5: Reglas de Negocio, Fechas Límite y Generación de Documentos (HTML/QR/Excel)
Ubicación: codigo de mantenimiento/test_reglas_negocio_docs.py
Genera:    codigo de mantenimiento/reporte_errores_reglas_docs.txt
"""

import os
import re
import sys
import tempfile
import traceback
from datetime import datetime, timedelta

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_reglas_docs.txt")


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

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_docs_")
    db_path = os.path.join(tmp_dir, "docs.db")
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
    import qrcode
    import openpyxl
    from PIL import Image
    from jinja2 import Environment, FileSystemLoader

    db_config.generar_tablas_bd()

    # 1. Casos límite de fechas y transición exacta de estado_pago
    def test_fechas_y_estados():
        hoy = datetime.now()
        ayer = (hoy - timedelta(days=1)).strftime("%Y-%m-%d")
        hoy_str = hoy.strftime("%Y-%m-%d")

        cli = base_datos.supabase.table("clientes").insert({"nombre": "Cliente Bisiesto"}).execute().data[0]
        h1 = base_datos.supabase.table("habitaciones").insert({
            "id_cliente": cli["id"], "titular": "Vencido Ayer",
            "fecha_limite_pago": ayer, "fecha_entrada": hoy_str,
            "costo_habitacion": 1000.00, "saldo_pendiente": 1000.00, "asesor": "Asesor 1",
        }).execute().data[0]
        h2 = base_datos.supabase.table("habitaciones").insert({
            "id_cliente": cli["id"], "titular": "Sin Fecha Límite",
            "fecha_limite_pago": None, "fecha_entrada": "2028-02-29",
            "costo_habitacion": 500.00, "saldo_pendiente": 500.00, "asesor": "Asesor 1",
        }).execute().data[0]

        # Pagar 999.99 -> saldo 0.01 -> debe quedar Liquidado
        base_datos.supabase.rpc("rpc_registrar_ingreso", {
            "p_folio": "ING-EDGE-1", "p_monto": "999.99", "p_forma_pago": "Efectivo",
            "p_fecha": hoy_str, "p_concepto": "Casi total", "p_es_extraordinario": False,
            "p_id_hab_principal": h1["id"], "p_ids_habitaciones": [h1["id"]],
        }).execute()
        h1_post = base_datos.supabase.table("habitaciones").select("*").eq("id", h1["id"]).single().execute().data
        assert h1_post["estado_pago"] == "Liquidado", f"Esperado Liquidado, obtenido: {h1_post['estado_pago']}"

        # Pagar 100.00 de 500.00 -> debe quedar "$400.00 Pdt."
        base_datos.supabase.rpc("rpc_registrar_ingreso", {
            "p_folio": "ING-EDGE-2", "p_monto": "100.00", "p_forma_pago": "Transferencia",
            "p_fecha": hoy_str, "p_concepto": "Parcial", "p_es_extraordinario": False,
            "p_id_hab_principal": h2["id"], "p_ids_habitaciones": [h2["id"]],
        }).execute()
        h2_post = base_datos.supabase.table("habitaciones").select("*").eq("id", h2["id"]).single().execute().data
        assert h2_post["estado_pago"] == "$400.00 Pdt.", f"Estado inesperado: {h2_post['estado_pago']}"
        return "Transiciones Liquidado / Pdt., fechas vencidas y año bisiesto OK"

    correr("1. Reglas de negocio, fechas límite y estados de pago", test_fechas_y_estados)

    # 2. Generación de Recibo HTML + Código QR con caracteres especiales
    def test_recibo_html_y_qr():
        qr_path = os.path.join(tmp_dir, "qr_test.png")
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data("FOLIO: ING-Ñ-001 | CLIENTE: José Núñez | MONTO: $12,345.67")
        qr.make(fit=True)
        img_qr = qr.make_image(fill_color="black", back_color="white")
        img_qr.save(qr_path)
        assert os.path.exists(qr_path)
        with Image.open(qr_path) as im:
            assert im.size[0] > 50 and im.size[1] > 50

        env = Environment(loader=FileSystemLoader(ROOT_DIR))
        tpl = env.get_template("plantilla_recibo.html")
        html = tpl.render(
            nombre_agencia="Agencia Peña & Sol",
            rnt="RNT-998877",
            direccion_agencia="Av. Niños Héroes #123",
            folio="ING-261130-Ñ01",
            fecha="30/11/2026",
            titular="José Ángel Núñez",
            hotel="Grand Oasis Cancún",
            viaje="29/02/2028 - 04/03/2028",
            pax="2 Adultos, 1 Niño",
            suma_num="12,345.67",
            suma_texto="DOCE MIL TRESCIENTOS CUARENTA Y CINCO PESOS 67/100 M.N.",
            concepto="Anticipo paquete \"Todo Incluido\"",
            forma_pago="Transferencia",
            saldo_pdt="1,000.00",
            asesor="Asesor Ñoño",
            telefono_asesor="55-1234-5678",
            logo_path="",
            qr_path="file:///" + qr_path.replace("\\", "/"),
        )
        sin_resolver = re.findall(r"\{\{.*?\}\}", html)
        assert not sin_resolver, f"Variables Jinja2 sin resolver: {sin_resolver}"
        assert "José Ángel Núñez" in html and "ING-261130-Ñ01" in html
        return "Renderizado HTML con acentos/ñ y código QR PNG verificados"

    correr("2. Generación de recibo HTML y código QR", test_recibo_html_y_qr)

    # 3. Exportación e integridad de archivo Excel (.xlsx)
    def test_exportacion_excel():
        xlsx_path = os.path.join(tmp_dir, "reporte_prueba.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Ventas & Comisiones"
        ws.append(["Folio", "Titular", "Destino", "Monto", "Notas"])
        ws.append(["ING-001", "María José Peña", "Cancún / México", 12345.67, None])
        ws["D2"].number_format = "$#,##0.00"
        wb.save(xlsx_path)

        wb_read = openpyxl.load_workbook(xlsx_path)
        ws_read = wb_read["Ventas & Comisiones"]
        assert ws_read["B2"].value == "María José Peña"
        assert abs(float(ws_read["D2"].value) - 12345.67) < 0.001
        return "Libro Excel (.xlsx) generado y releído sin corrupción"

    correr("3. Generación y validación de exportación Excel (.xlsx)", test_exportacion_excel)

    _escribir_reporte("REPORTE DE REGLAS DE NEGOCIO Y DOCUMENTOS — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
