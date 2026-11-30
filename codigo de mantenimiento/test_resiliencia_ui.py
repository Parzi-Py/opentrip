# -*- coding: utf-8 -*-
"""
Propuesta 3: Suite de Resiliencia UI, Callbacks Diferidos e Inyección de Errores
Ubicación: codigo de mantenimiento/test_resiliencia_ui.py
Genera:    codigo de mantenimiento/reporte_errores_ui.txt
"""

import os
import sys
import time
import tempfile
import traceback
from datetime import datetime
from unittest.mock import patch

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_ui.txt")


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


def _pump_ui(root, segundos: float = 0.25):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            root.update()
        except Exception:
            break
        time.sleep(0.02)


def main():
    inicio = datetime.now()
    resultados = []
    errores = []

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_ui_")
    db_path = os.path.join(tmp_dir, "ui.db")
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

    import customtkinter as ctk
    from tkinter import messagebox
    import db_config
    import base_datos
    import auth_manager
    import estilos
    from ui_conexion import DialogoConexionBD
    from vistas.vista_grupos import VistaGrupos
    from vistas.vista_clientes import VistaClientes
    from vistas.vista_finanzas import VistaFinanzas
    from vistas.vista_alertas import VistaAlertas
    from vistas.vista_metas import VistaMetas
    from vistas.vista_reportes import VistaReportes
    from vistas.vista_configuracion import VistaConfiguracion

    db_config.generar_tablas_bd()
    pwd_hash = "ui_hash"
    firma = auth_manager.CriptoSegura.firmar_rol("admin", "admin", pwd_hash)
    auth_manager.SessionManager.iniciar_sesion({
        "id": 1, "username": "admin", "nombre_asesor": "Administrador",
        "rol": "admin", "password_hash": pwd_hash, "rol_hmac": firma,
    })

    # Capturador global de excepciones en callbacks Tkinter
    callback_errors = []

    def _crear_root_seguro():
        callback_errors.clear()
        root = ctk.CTk()
        root.withdraw()

        def _hook(exc, val, tb):
            callback_errors.append("".join(traceback.format_exception(exc, val, tb)))

        root.report_callback_exception = _hook
        return root

    # 1. Instanciación, scroll y destrucción limpia de las 7 vistas
    def test_ciclo_vida_vistas():
        root = _crear_root_seguro()
        vistas_clases = [
            VistaGrupos, VistaClientes, VistaFinanzas,
            VistaAlertas, VistaMetas, VistaReportes, VistaConfiguracion
        ]
        try:
            for cls in vistas_clases:
                v = cls(root)
                v.pack(fill="both", expand=True)
                _pump_ui(root, 0.25)
                # Probar scroll si tiene CTkScrollableFrame
                for attr in ("scroll_tabla", "scroll_principal", "contenedor_scroll", "scroll_pagos"):
                    sf = getattr(v, attr, None)
                    if sf is not None and hasattr(sf, "_parent_canvas"):
                        sf._parent_canvas.yview("scroll", 5, "units")
                        sf._parent_canvas.yview("scroll", -5, "units")
                v.destroy()
                _pump_ui(root, 0.05)
        finally:
            root.destroy()

        assert not callback_errors, f"Excepciones en callbacks UI:\n{callback_errors[0]}"
        return f"{len(vistas_clases)} vistas instanciadas, desplazadas y destruidas sin errores"

    correr("1. Ciclo de vida y scroll en las 7 vistas", test_ciclo_vida_vistas)

    # 2. Inyección de fallos en carga asíncrona (atrapar NameError / TclError en _post_err)
    def test_inyeccion_fallos_callbacks():
        root = _crear_root_seguro()
        try:
            with patch.object(messagebox, "showerror", return_value="ok"), \
                 patch.object(messagebox, "showwarning", return_value="ok"), \
                 patch.object(base_datos.supabase, "table", side_effect=RuntimeError("Fallo de red simulado")):
                for cls in (VistaFinanzas, VistaAlertas, VistaGrupos, VistaClientes):
                    v = cls(root)
                    v.pack(fill="both", expand=True)
                    _pump_ui(root, 0.30)
                    v.destroy()
                    _pump_ui(root, 0.05)
        finally:
            root.destroy()

        assert not callback_errors, f"Excepción no controlada en callback de error:\n{callback_errors[0]}"
        return "Callbacks de error (_post_err) resistieron fallos simulados sin NameError/TclError"

    correr("2. Inyección de fallos de red en callbacks asíncronos", test_inyeccion_fallos_callbacks)

    # 3. Modales de Conexión y Login (apertura + cierre seguro)
    def test_modales_conexion_y_login():
        root = _crear_root_seguro()
        try:
            dlg = DialogoConexionBD(root)
            _pump_ui(root, 0.15)
            dlg.destroy()

            login = auth_manager.ModalLogin(root, on_login_success=lambda: None)
            _pump_ui(root, 0.15)
            login.destroy()
        finally:
            root.destroy()

        assert not callback_errors, f"Excepciones en modales:\n{callback_errors[0]}"
        return "DialogoConexionBD y ModalLogin abiertos y cerrados limpiamente"

    correr("3. Apertura y cierre seguro de modales de Conexión y Login", test_modales_conexion_y_login)

    _escribir_reporte("REPORTE DE RESILIENCIA UI — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
