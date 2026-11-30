# -*- coding: utf-8 -*-
"""
Simulador Integral de Uso y Detección de Errores — OpenTrip ERP
Ubicación: codigo de mantenimiento/simular_uso_completo.py

Ejecuta pruebas end-to-end sobre todas las funcionalidades principales
en una base de datos SQLite temporal y genera un reporte TXT con los
errores encontrados (reporte_errores_simulacion.txt).
"""

import os
import sys
import json
import sqlite3
import tempfile
import traceback
from datetime import datetime, timedelta
from unittest.mock import MagicMock

# Asegurar que la raíz del proyecto esté en sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_simulacion.txt")


class SimuladorOpenTrip:
    def __init__(self):
        self.resultados = []
        self.errores = []
        self.inicio = datetime.now()

    def ejecutar_paso(self, nombre: str, fn):
        try:
            detalle = fn()
            self.resultados.append(("OK", nombre, detalle or "Completado"))
            print(f"  [OK]   {nombre}")
        except Exception as e:
            tb = traceback.format_exc()
            self.resultados.append(("ERROR", nombre, str(e)))
            self.errores.append({
                "prueba": nombre,
                "error": str(e),
                "traceback": tb,
            })
            print(f"  [FAIL] {nombre} -> {e}")

    def generar_reporte_txt(self) -> str:
        fin = datetime.now()
        duracion = (fin - self.inicio).total_seconds()
        total = len(self.resultados)
        fallidos = len(self.errores)
        exitosos = total - fallidos

        lineas = [
            "=" * 78,
            "REPORTE DE SIMULACIÓN Y ERRORES — OPENTRIP ERP",
            "=" * 78,
            f"Fecha de ejecución : {self.inicio.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Duración total     : {duracion:.2f} s",
            f"Pruebas totales    : {total}",
            f"Exitosas           : {exitosos}",
            f"Con errores        : {fallidos}",
            "=" * 78,
            "",
            "RESUMEN POR MÓDULO:",
            "-" * 78,
        ]

        for estado, nombre, detalle in self.resultados:
            lineas.append(f"[{estado:5}] {nombre} :: {detalle}")

        lineas.append("")
        lineas.append("DETALLE DE ERRORES:")
        lineas.append("-" * 78)
        if not self.errores:
            lineas.append("0 errores detectados. Todas las funcionalidades simuladas pasaron correctamente.")
        else:
            for idx, err in enumerate(self.errores, start=1):
                lineas.append(f"ERROR #{idx}: {err['prueba']}")
                lineas.append(f"Mensaje : {err['error']}")
                lineas.append("Traceback:")
                lineas.append(err["traceback"].rstrip())
                lineas.append("-" * 78)

        contenido = "\n".join(lineas) + "\n"
        with open(REPORTE_TXT, "w", encoding="utf-8") as f:
            f.write(contenido)
        return REPORTE_TXT


def correr_simulacion():
    sim = SimuladorOpenTrip()
    print("Iniciando simulación integral de OpenTrip ERP...\n")

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_sim_")
    db_path = os.path.join(tmp_dir, "sim_opentrip.db")
    os.environ["APPDATA"] = tmp_dir
    os.environ["DB_MODE"] = "local"
    os.environ["LOCAL_DB_PATH"] = db_path

    # Estado compartido entre pasos de la simulación
    ctx = {}

    # 1. Configuración y Generación de Tablas
    def test_generar_tablas():
        import db_config
        import base_datos
        ok, msg = db_config.generar_tablas_bd()
        assert ok, f"Fallo al generar tablas: {msg}"
        assert base_datos.obtener_modo_bd() == "local"
        with sqlite3.connect(db_path) as conn:
            tablas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        esperadas = {
            "configuracion", "asesores", "usuarios", "clientes", "historial_puntos",
            "historial_saldo_favor", "operadoras", "grupos", "tarifas_extra",
            "habitaciones", "pagos", "referidos_ledger", "metas_asesores", "alarmas_personalizadas"
        }
        faltantes = esperadas - tablas
        assert not faltantes, f"Tablas faltantes: {faltantes}"
        return f"{len(esperadas)} tablas creadas y verificadas"

    sim.ejecutar_paso("1. Generación automática de tablas SQLite", test_generar_tablas)

    def _activar_sesion(auth_manager, username: str, nombre_asesor: str, rol: str):
        login_res = auth_manager.GestorUsuariosBD.consultar_login_remoto(username)
        if login_res.get("status") == "ok":
            auth_manager.SessionManager.iniciar_sesion(login_res)
            return
        pwd_hash = "sim_hash"
        firma = auth_manager.CriptoSegura.firmar_rol(username, rol, pwd_hash)
        auth_manager.SessionManager.iniciar_sesion({
            "id": 999,
            "username": username,
            "nombre_asesor": nombre_asesor,
            "rol": rol,
            "password_hash": pwd_hash,
            "rol_hmac": firma,
        })

    # 2. Autenticación, Usuarios RBAC y Tokens de Sesión
    def test_auth_rbac():
        import auth_manager
        from base_datos import supabase

        auth_manager.inicializar_usuarios()
        # Eliminar credenciales_iniciales.txt generado en la simulación para mantener limpio el repo
        ruta_cred_txt = os.path.join(ROOT_DIR, "credenciales_iniciales.txt")
        if os.path.exists(ruta_cred_txt):
            os.remove(ruta_cred_txt)

        # Establecer sesión admin simulada
        _activar_sesion(auth_manager, "admin", "Administrador", "admin")
        assert auth_manager.SessionManager.es_admin() is True

        # Crear un asesor nuevo vía RPC
        ok_crea, msg_crea = auth_manager.GestorUsuariosBD.crear_usuario_admin(
            "asesor_demo", "Asesor Demo", "asesor", "ClaveSegura#2026"
        )
        assert ok_crea, f"No se pudo crear usuario: {msg_crea}"

        # Verificar login RPC
        login_res = auth_manager.GestorUsuariosBD.consultar_login_remoto("asesor_demo")
        assert login_res.get("status") == "ok", f"Login falló: {login_res}"
        assert auth_manager.CriptoSegura.verificar_password(
            "ClaveSegura#2026", login_res["password_hash"], login_res["salt"]
        )

        # Verificar token de sesión RPC
        _, tok_hash = auth_manager.CriptoSegura.generar_token_sesion()
        exp = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        supabase.rpc("gestionar_token_sesion_rpc", {
            "p_username": "asesor_demo",
            "p_operacion": "guardar",
            "p_token_hash": tok_hash,
            "p_expiracion": exp,
        }).execute()
        val = supabase.rpc("gestionar_token_sesion_rpc", {
            "p_username": "asesor_demo",
            "p_operacion": "validar",
            "p_token_hash": tok_hash,
        }).execute()
        assert val.data.get("ok") is True

        # Cambiar contraseña y eliminar usuario de prueba
        ok_pwd, _ = auth_manager.GestorUsuariosBD.cambiar_password_admin("asesor_demo", "NuevaClave#2026")
        assert ok_pwd
        ok_del, _ = auth_manager.GestorUsuariosBD.eliminar_usuario_admin("asesor_demo")
        assert ok_del
        return "Creación, login, token de sesión, cambio de clave y eliminación OK"

    sim.ejecutar_paso("2. Autenticación, RBAC y RPCs de usuarios", test_auth_rbac)

    # 3. Clientes, Puntos y Saldo a Favor
    def test_clientes_lealtad():
        from base_datos import supabase
        hoy = datetime.now().strftime("%Y-%m-%d")
        res_ref = supabase.table("clientes").insert({
            "nombre": "María Referente",
            "telefono": "555-1001",
            "correo": "maria@ejemplo.com",
            "fecha_registro": hoy,
            "asesor_asignado": "Asesor 1",
        }).execute()
        res_cli = supabase.table("clientes").insert({
            "nombre": "Carlos Viajero",
            "telefono": "555-1002",
            "correo": "carlos@ejemplo.com",
            "fecha_registro": hoy,
            "asesor_asignado": "Asesor 1",
        }).execute()
        ctx["id_referente"] = res_ref.data[0]["id"]
        ctx["id_cliente"] = res_cli.data[0]["id"]

        # Registrar puntos en historial y actualizar cliente
        supabase.table("historial_puntos").insert({
            "id_cliente": ctx["id_cliente"],
            "cantidad": 80,
            "motivo": "Reserva Simulada",
            "fecha": hoy,
            "fecha_registro": hoy,
        }).execute()
        supabase.table("clientes").update({
            "puntos": 80,
            "puntos_historicos": 80,
            "nivel_calculado": "Plata",
        }).eq("id", ctx["id_cliente"]).execute()

        cli = supabase.table("clientes").select("*").eq("id", ctx["id_cliente"]).single().execute().data
        assert cli["puntos"] == 80 and cli["nivel_calculado"] == "Plata"
        return f"Clientes creados (ID {ctx['id_cliente']}, {ctx['id_referente']}) y puntos acreditados"

    sim.ejecutar_paso("3. Gestión de clientes y programa de lealtad", test_clientes_lealtad)

    # 4. Grupos, Tarifas Extra y Habitaciones (Individual + Grupal)
    def test_grupos_y_habitaciones():
        from base_datos import supabase
        hoy = datetime.now()
        entrada = (hoy + timedelta(days=45)).strftime("%Y-%m-%d")
        salida = (hoy + timedelta(days=49)).strftime("%Y-%m-%d")
        limite = (hoy + timedelta(days=23)).strftime("%Y-%m-%d")

        op = supabase.table("operadoras").insert({"nombre": "Operadora Mayorista Demo"}).execute()
        ctx["id_operadora"] = op.data[0]["id"]

        grp = supabase.table("grupos").insert({
            "nombre_grupo": "Cancún Verano Demo",
            "hotel": "Hotel Caribe Demo",
            "fecha_entrada": entrada,
            "fecha_salida": salida,
            "total_habitaciones": 10,
            "tarifa_adulto": 5000.0,
            "tarifa_proveedor": 38000.0,
            "fecha_pago_proveedor": limite,
            "estado": "Activo",
            "operadora": "Operadora Mayorista Demo",
            "folio": "GRP-SIM-01",
        }).execute()
        ctx["id_grupo"] = grp.data[0]["id"]

        supabase.table("tarifas_extra").insert({
            "id_grupo": ctx["id_grupo"],
            "nombre_tarifa": "Vista al Mar",
            "tarifa_adulto": 5800.0,
        }).execute()

        hab1 = supabase.table("habitaciones").insert({
            "id_grupo": ctx["id_grupo"],
            "id_cliente": ctx["id_cliente"],
            "id_cliente_responsable": ctx["id_cliente"],
            "id_referente": ctx["id_referente"],
            "tipo_habitacion": "Doble",
            "titular": "Carlos Viajero",
            "acompanantes": "Laura Viajera",
            "fecha_reserva": hoy.strftime("%Y-%m-%d"),
            "fecha_limite_pago": limite,
            "fecha_entrada": entrada,
            "fecha_salida": salida,
            "hotel": "Hotel Caribe Demo",
            "destino": "Cancún",
            "costo_habitacion": 10000.0,
            "costo_transporte": 2000.0,
            "descuento_referidos": 0.0,
            "monto_abonado": 0.0,
            "saldo_pendiente": 12000.0,
            "estado_pago": "$12,000.00 Pdt.",
            "asesor": "Asesor 1",
        }).execute()

        hab2 = supabase.table("habitaciones").insert({
            "id_grupo": None,
            "id_cliente": ctx["id_cliente"],
            "id_cliente_responsable": ctx["id_cliente"],
            "tipo_habitacion": "Sencilla",
            "titular": "Carlos Viajero",
            "fecha_reserva": hoy.strftime("%Y-%m-%d"),
            "fecha_limite_pago": limite,
            "fecha_entrada": entrada,
            "fecha_salida": salida,
            "hotel": "Hotel Urbano Demo",
            "destino": "CDMX",
            "costo_habitacion": 3000.0,
            "costo_transporte": 0.0,
            "descuento_referidos": 0.0,
            "monto_abonado": 0.0,
            "saldo_pendiente": 3000.0,
            "estado_pago": "$3,000.00 Pdt.",
            "asesor": "Asesor 1",
        }).execute()

        ctx["id_hab1"] = hab1.data[0]["id"]
        ctx["id_hab2"] = hab2.data[0]["id"]
        return f"Grupo {ctx['id_grupo']} y habitaciones ({ctx['id_hab1']}, {ctx['id_hab2']}) creados"

    sim.ejecutar_paso("4. Creación de operadoras, grupos, tarifas y habitaciones", test_grupos_y_habitaciones)

    # 5. Finanzas: Abono en cascada, Ingreso Extraordinario, RBAC, Reversión y Plantilla Recibo
    def test_finanzas_completo():
        from base_datos import supabase
        import auth_manager
        from servicios.finanzas_service import FinanzasService, PermisoDenegadoError

        hoy_str = datetime.now().strftime("%Y-%m-%d")

        # 5a. Abono en cascada ($13,500 entre hab1 [$12,000] y hab2 [$3,000])
        habs = supabase.table("habitaciones").select("*").in_("id", [ctx["id_hab1"], ctx["id_hab2"]]).execute().data
        folio_cascada = FinanzasService.registrar_ingreso_transaccional(
            monto=13500.0,
            forma_pago="Transferencia",
            fecha_db=hoy_str,
            concepto="Abono consolidado simulación",
            es_extraordinario=False,
            viaje_data={
                "aplicar_consolidado": True,
                "id_hab_principal": ctx["id_hab1"],
                "id_grupo": ctx["id_grupo"],
                "habitaciones_del_viaje": habs,
                "id_cliente_pagador": ctx["id_cliente"],
                "nombre_pagador_real": "Carlos Viajero",
            },
        )
        ctx["folio_cascada"] = folio_cascada

        h1_post = supabase.table("habitaciones").select("*").eq("id", ctx["id_hab1"]).single().execute().data
        h2_post = supabase.table("habitaciones").select("*").eq("id", ctx["id_hab2"]).single().execute().data
        assert float(h1_post["saldo_pendiente"]) == 0.0 and h1_post["estado_pago"] == "Liquidado"
        assert float(h2_post["monto_abonado"]) == 1500.0 and float(h2_post["saldo_pendiente"]) == 1500.0

        # 5b. Verificar joins embebidos de FinanzasService
        join_res = supabase.table("pagos").select("id, habitaciones!inner(asesor)", count="exact").eq("habitaciones.asesor", "Asesor 1").execute()
        assert join_res.count == 2

        # 5c. Probar RBAC: Asesor NO puede registrar ingreso extraordinario
        _activar_sesion(auth_manager, "asesor1", "Asesor 1", "asesor")
        bloqueado = False
        try:
            FinanzasService.registrar_ingreso_transaccional(
                monto=500.0, forma_pago="Efectivo", fecha_db=hoy_str,
                concepto="Intento no autorizado", es_extraordinario=True
            )
        except PermisoDenegadoError:
            bloqueado = True
        assert bloqueado, "RBAC debía bloquear ingreso extraordinario para rol asesor"

        # Restaurar sesión Admin y registrar extraordinario
        _activar_sesion(auth_manager, "admin", "Administrador", "admin")
        folio_ext = FinanzasService.registrar_ingreso_transaccional(
            monto=500.0, forma_pago="Efectivo", fecha_db=hoy_str,
            concepto="Ingreso extraordinario demo", es_extraordinario=True
        )

        # 5d. Reversión transaccional del abono en cascada
        FinanzasService.eliminar_movimiento_transaccional(folio_cascada)
        h1_rev = supabase.table("habitaciones").select("*").eq("id", ctx["id_hab1"]).single().execute().data
        assert float(h1_rev["monto_abonado"]) == 0.0 and float(h1_rev["saldo_pendiente"]) == 12000.0

        # 5e. Renderizado de plantilla HTML de recibo
        from jinja2 import Environment, FileSystemLoader
        env = Environment(loader=FileSystemLoader(ROOT_DIR))
        tpl = env.get_template("plantilla_recibo.html")
        html_out = tpl.render(
            folio=folio_ext, fecha=hoy_str, titular="Carlos Viajero",
            hotel="Hotel Caribe Demo", viaje="10/01 - 14/01", pax="2 Adultos",
            suma_num="500.00", suma_texto="QUINIENTOS PESOS",
            concepto="Ingreso extraordinario demo", forma_pago="Efectivo",
            saldo_pdt="0.00", asesor="Asesor 1", telefono_asesor="555-0000",
            logo_path="", qr_path="",
        )
        assert folio_ext in html_out and "Jaramillo" not in html_out
        return f"Cascada ({folio_cascada}), RBAC, Reversión y Recibo HTML OK"

    sim.ejecutar_paso("5. Flujo financiero, cascada, RBAC, reversión y recibo", test_finanzas_completo)

    # 6. Alertas, Metas y Borrado en Cascada
    def test_alertas_metas_borrado():
        from base_datos import supabase
        from servicios.finanzas_service import FinanzasService

        hoy_str = datetime.now().strftime("%Y-%m-%d")
        al = supabase.table("alarmas_personalizadas").insert({
            "titulo": "Llamar a cliente demo",
            "tipo": "Recordatorio",
            "fecha_objetivo": hoy_str,
            "hora_turno": "10:00",
            "dias_anticipacion": 1,
            "monto": 1500.0,
            "asesor": "Asesor 1",
            "completada": False,
        }).execute()
        assert len(al.data) == 1

        meta = supabase.table("metas_asesores").insert({
            "nombre_asesor": "Asesor 1",
            "periodo_tipo": "Mensual",
            "fecha_inicio": hoy_str,
            "fecha_fin": hoy_str,
            "meta_individual": 50000.0,
            "meta_grupal": 80000.0,
            "meta_general": 130000.0,
        }).execute()
        assert len(meta.data) == 1

        # Borrado operativo en cascada de una habitación
        FinanzasService.eliminar_entidad_operativa("habitacion", ctx["id_hab2"])
        check_h2 = supabase.table("habitaciones").select("id").eq("id", ctx["id_hab2"]).execute().data
        assert len(check_h2) == 0
        return "Alarmas, metas y borrado operativo en cascada OK"

    sim.ejecutar_paso("6. Alarmas personalizadas, metas y borrado en cascada", test_alertas_metas_borrado)

    # 7. Respaldos Locales JSON y Simulación Google Drive ('Respaldos OpenTrip')
    def test_respaldos_y_drive():
        from respaldos_manager import RespaldosManager
        import db_config

        json_backup = os.path.join(tmp_dir, "respaldo_sim.json")
        RespaldosManager.generar_respaldo_local_unico(json_backup)
        assert os.path.exists(json_backup)
        with open(json_backup, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert "clientes" in data and "habitaciones" in data and "configuracion" in data

        # Simular creación automática de carpeta "Respaldos OpenTrip" en Drive
        db_config.guardar_config_conexion({"google_drive_folder_id": ""})
        mock_svc = MagicMock()
        mock_svc.files.return_value.list.return_value.execute.return_value = {"files": []}
        mock_svc.files.return_value.create.return_value.execute.return_value = {"id": "sim_folder_001"}
        fid = RespaldosManager.asegurar_carpeta_drive(mock_svc)
        assert fid == "sim_folder_001"
        return "Respaldo JSON y creación automática de carpeta 'Respaldos OpenTrip' OK"

    sim.ejecutar_paso("7. Respaldos JSON y carpeta Google Drive", test_respaldos_y_drive)

    # 8. Importación de Vistas, Estilos y Caché
    def test_vistas_y_cache():
        from cache_manager import CacheManager
        import estilos
        import ui_conexion
        import splash
        from vistas import (
            vista_alertas, vista_clientes, vista_configuracion,
            vista_finanzas, vista_grupos, vista_metas, vista_reportes
        )
        CacheManager.guardar_datos("sim_key", {"ok": True}, "firma_sim")
        assert CacheManager.obtener_datos("sim_key") == {"ok": True}
        assert CacheManager.validar_firma("sim_key", "firma_sim") is True
        CacheManager.invalidar("sim_key")
        assert CacheManager.obtener_datos("sim_key") is None
        assert estilos.COLORES["exito_verde"] == "#22C55E"
        assert estilos.COLORES["flecha_amarilla"] == "#FACC15"
        return "Todas las vistas, estilos verde/amarillo y CacheManager OK"

    sim.ejecutar_paso("8. Importación de vistas, paleta verde/amarillo y caché", test_vistas_y_cache)

    ruta_rep = sim.generar_reporte_txt()
    print(f"\nReporte generado en: {ruta_rep}")
    print(f"Errores detectados: {len(sim.errores)}")
    return len(sim.errores)


if __name__ == "__main__":
    sys.exit(correr_simulacion())
