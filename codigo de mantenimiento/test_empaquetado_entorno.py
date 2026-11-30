# -*- coding: utf-8 -*-
"""
Propuesta 6: Portabilidad, Arranque en Frío (Cold Start) y Auditoría de Dependencias
Ubicación: codigo de mantenimiento/test_empaquetado_entorno.py
Genera:    codigo de mantenimiento/reporte_errores_empaquetado.txt
"""

import os
import ast
import sys
import tempfile
import subprocess
import traceback
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

REPORTE_TXT = os.path.join(SCRIPT_DIR, "reporte_errores_empaquetado.txt")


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

    def correr(nombre, fn):
        try:
            det = fn()
            resultados.append(("OK", nombre, det or "OK"))
            print(f"  [OK]   {nombre}")
        except Exception as e:
            resultados.append(("ERROR", nombre, str(e)))
            errores.append({"prueba": nombre, "error": str(e), "traceback": traceback.format_exc()})
            print(f"  [FAIL] {nombre} -> {e}")

    # 1. Auditoría AST de imports de terceros vs requirements.txt
    def test_imports_vs_requirements():
        req_path = os.path.join(ROOT_DIR, "requirements.txt")
        assert os.path.exists(req_path), "Falta requirements.txt"
        req_pkgs = set()
        for line in open(req_path, "r", encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pkg = line.split(">=")[0].split("==")[0].split("<")[0].strip().lower()
            req_pkgs.add(pkg)

        import_a_pip = {
            "pil": "pillow",
            "dotenv": "python-dotenv",
            "google": "google-auth-oauthlib",
            "google_auth_oauthlib": "google-auth-oauthlib",
            "googleapiclient": "google-api-python-client",
        }
        modulos_locales = {
            "auth_manager", "base_datos", "cache_manager", "crear_bd_completa",
            "db_config", "estilos", "local_db_adapter", "main", "respaldos_manager",
            "script_caducidad", "sincronizar_puntos_por_costo", "splash",
            "ui_alertas", "ui_componentes", "ui_conexion", "utilidades",
            "servicios", "vistas",
        }
        stdlib = sys.stdlib_module_names

        imports_encontrados = set()
        for dirpath, _, filenames in os.walk(ROOT_DIR):
            if os.path.basename(dirpath) in ("__pycache__", "codigo de mantenimiento"):
                continue
            for fn in filenames:
                if fn.endswith(".py"):
                    p = os.path.join(dirpath, fn)
                    tree = ast.parse(open(p, "r", encoding="utf-8").read(), filename=p)
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                imports_encontrados.add(alias.name.split(".")[0])
                        elif isinstance(node, ast.ImportFrom) and node.module:
                            imports_encontrados.add(node.module.split(".")[0])

        faltantes = []
        for mod in sorted(imports_encontrados):
            if mod in stdlib or mod in modulos_locales:
                continue
            pip_name = import_a_pip.get(mod.lower(), mod.lower())
            if pip_name not in req_pkgs:
                faltantes.append(f"{mod} (esperado en requirements.txt como '{pip_name}')")

        assert not faltantes, f"Dependencias no declaradas en requirements.txt: {faltantes}"
        return "Todos los imports de terceros están declarados en requirements.txt"

    correr("1. Auditoría AST de imports vs requirements.txt", test_imports_vs_requirements)

    # 2. Integridad de assets, plantillas y archivos Open Source
    def test_assets_y_recursos():
        from PIL import Image
        archivos_clave = [
            "LICENSE", "README.md", ".gitignore", ".env.example",
            "requirements.txt", "plantilla_recibo.html", "supabase_schema.sql",
            os.path.join("assets", "logo.png"),
            os.path.join("assets", "hero.png"),
            os.path.join("assets", "app.ico"),
        ]
        for rel in archivos_clave:
            p = os.path.join(ROOT_DIR, rel)
            assert os.path.exists(p) and os.path.getsize(p) > 0, f"Recurso faltante o vacío: {rel}"

        for img_rel in (os.path.join("assets", "logo.png"), os.path.join("assets", "hero.png"), os.path.join("assets", "app.ico")):
            with Image.open(os.path.join(ROOT_DIR, img_rel)) as im:
                im.verify()

        import main
        import splash
        assert os.path.exists(main.resource_path(os.path.join("assets", "hero.png")))
        assert os.path.exists(splash.resource_path(os.path.join("assets", "logo.png")))
        return f"{len(archivos_clave)} recursos e imágenes verificados"

    correr("2. Integridad de assets y archivos Open Source", test_assets_y_recursos)

    # 3. Arranque en frío (Cold Start) desde un directorio de trabajo externo (TEMP)
    def test_cold_start_cwd_externo():
        tmp_dir = tempfile.mkdtemp(prefix="opentrip_cold_")
        env = os.environ.copy()
        env["APPDATA"] = tmp_dir
        env["DB_MODE"] = "local"
        env["LOCAL_DB_PATH"] = os.path.join(tmp_dir, "cold.db")

        codigo = (
            f"import sys; sys.path.insert(0, r'{ROOT_DIR}'); "
            "import db_config, base_datos, auth_manager, estilos, ui_conexion, respaldos_manager, main; "
            "assert base_datos.inicializar_bd() is True; "
            "print('COLD_START_OK')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=tmp_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0 and "COLD_START_OK" in proc.stdout, (
            f"Fallo en cold start desde CWD externo:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        return "Cold start exitoso desde CWD externo (sin dependencia de ruta actual)"

    correr("3. Arranque en frío (Cold Start) desde CWD externo", test_cold_start_cwd_externo)

    _escribir_reporte("REPORTE DE EMPAQUETADO Y PORTABILIDAD — OPENTRIP ERP", inicio, resultados, errores)
    print(f"\nReporte generado: {REPORTE_TXT} (Errores: {len(errores)})")
    return len(errores)


if __name__ == "__main__":
    sys.exit(main())
