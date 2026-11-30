# -*- coding: utf-8 -*-
"""
Propuesta 2: Auditoría de Seguridad, RBAC y Escáner Pre-Release
Ubicación: codigo de mantenimiento/test_seguridad_prerelease.py
Genera:    codigo de mantenimiento/reporte_errores_seguridad.txt
"""

import os
import re
import sys
import tempfile
import traceback
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_seguridad.txt")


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

    tmp_dir = tempfile.mkdtemp(prefix="opentrip_sec_")
    db_path = os.path.join(tmp_dir, "sec.db")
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
    import auth_manager
    from servicios.finanzas_service import FinanzasService, PermisoDenegadoError

    db_config.generar_tablas_bd()
    auth_manager.inicializar_usuarios()
    cred_tmp = os.path.join(ROOT_DIR, "credenciales_iniciales.txt")
    if os.path.exists(cred_tmp):
        os.remove(cred_tmp)

    # 1. Bloqueo RBAC para rol Asesor y Manipulación de HMAC
    def test_rbac_negativo():
        pwd_hash = "h_asesor"
        firma_valida = auth_manager.CriptoSegura.firmar_rol("asesor_1", "asesor", pwd_hash)

        # Intentar escalar rol a admin con firma de asesor -> debe fallar
        escalado_bloqueado = False
        try:
            auth_manager.SessionManager.iniciar_sesion({
                "id": 2, "username": "asesor_1", "nombre_asesor": "Asesor 1",
                "rol": "admin", "password_hash": pwd_hash, "rol_hmac": firma_valida,
            })
        except PermissionError:
            escalado_bloqueado = True
        assert escalado_bloqueado, "HMAC no detectó escalamiento de rol a admin"

        # Iniciar como asesor válido
        auth_manager.SessionManager.iniciar_sesion({
            "id": 2, "username": "asesor_1", "nombre_asesor": "Asesor 1",
            "rol": "asesor", "password_hash": pwd_hash, "rol_hmac": firma_valida,
        })
        assert auth_manager.SessionManager.es_admin() is False

        ok_c, _ = auth_manager.GestorUsuariosBD.crear_usuario_admin("hacker", "Hacker", "admin", "Clave1234!")
        assert ok_c is False
        ok_r, _ = auth_manager.GestorUsuariosBD.cambiar_rol_usuario_admin("asesor_1", "admin")
        assert ok_r is False
        ok_p, _ = auth_manager.GestorUsuariosBD.cambiar_password_admin("admin", "Clave1234!")
        assert ok_p is False
        ok_d, _ = auth_manager.GestorUsuariosBD.eliminar_usuario_admin("admin")
        assert ok_d is False

        ext_bloqueado = False
        try:
            FinanzasService.registrar_ingreso_transaccional(
                monto=100.0, forma_pago="Efectivo", fecha_db="2026-11-30",
                concepto="Bypass", es_extraordinario=True,
            )
        except PermisoDenegadoError:
            ext_bloqueado = True
        assert ext_bloqueado, "Asesor pudo registrar ingreso extraordinario"
        return "Escalamiento HMAC y 5 acciones privilegiadas bloqueadas"

    correr("1. Pruebas negativas de RBAC e integridad HMAC", test_rbac_negativo)

    # 2. Protección contra fuerza bruta (bloqueo tras 5 intentos)
    def test_fuerza_bruta():
        uname = "asesor_2"
        auth_manager.GestorUsuariosBD.limpiar_intentos_fallidos_bd(uname)
        ultimo = {}
        for _ in range(auth_manager.GestorUsuariosBD.MAX_INTENTOS_FALLIDOS):
            ultimo = auth_manager.GestorUsuariosBD.registrar_intento_fallido_bd(uname)
        assert ultimo.get("status") == "bloqueado", f"Esperado bloqueado, obtenido: {ultimo}"

        consulta = auth_manager.GestorUsuariosBD.consultar_login_remoto(uname)
        assert consulta.get("status") == "bloqueado", f"Login no bloqueado: {consulta}"
        auth_manager.GestorUsuariosBD.limpiar_intentos_fallidos_bd(uname)
        return "Bloqueo automático tras 5 intentos fallidos verificado"

    correr("2. Protección contra fuerza bruta en login", test_fuerza_bruta)

    # 3. Escáner Pre-Release de Secretos y Archivos Sensibles
    def test_escaner_secretos():
        archivos_prohibidos = [
            "credentials.json", "token.json", ".env", "agencia_viajes.db",
            "opentrip_local.db", "respaldo_mas_reciente.json", "session.lock",
        ]
        encontrados = [a for a in archivos_prohibidos if os.path.exists(os.path.join(ROOT_DIR, a))]
        assert not encontrados, f"Archivos sensibles en raíz: {encontrados}"

        patrones = [
            re.compile(r"zcheqjxabrwubfexncra"),
            re.compile(r"sb_publishable_"),
            re.compile(r"1a95OK7hErVQH0caUjZvtSOjCTKspphXj"),
            re.compile(r"041403961d65d"),
            re.compile(r"33\s*2615\s*9297"),
            re.compile(r"JaraTrip_RBAC_Integrity_MasterKey"),
        ]
        hallazgos = []
        for dirpath, dirnames, filenames in os.walk(ROOT_DIR):
            if os.path.basename(dirpath) in ("__pycache__", ".git", "codigo de mantenimiento", "docs"):
                continue
            for fn in filenames:
                if fn.endswith((".py", ".html", ".sql", ".md")):
                    p = os.path.join(dirpath, fn)
                    txt = open(p, "r", encoding="utf-8", errors="ignore").read()
                    for pat in patrones:
                        if pat.search(txt):
                            hallazgos.append(f"{fn}: {pat.pattern}")
        assert not hallazgos, f"Posibles secretos/datos privados encontrados: {hallazgos}"
        return "Repositorio limpio de archivos sensibles y credenciales hardcodeadas"

    correr("3. Escáner pre-release de secretos y archivos privados", test_escaner_secretos)

    _escribir_reporte("REPORTE DE SEGURIDAD Y PRE-RELEASE — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
