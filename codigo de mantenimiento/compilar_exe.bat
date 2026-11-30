@echo off
chcp 65001 >nul
echo ============================================================================
echo   Compilando OpenTrip ERP (con wkhtmltopdf incluido para recibos PDF)
echo ============================================================================

cd /d "%~dp0.."

set "WK_BIN=C:\Program Files\wkhtmltopdf\bin"
if not exist "%WK_BIN%\wkhtmltopdf.exe" (
    set "WK_BIN=wkhtmltopdf\bin"
)

if exist "%WK_BIN%\wkhtmltopdf.exe" (
    echo [OK] wkhtmltopdf encontrado en: %WK_BIN%
    set "WK_FLAG=--add-data "%WK_BIN%;wkhtmltopdf\bin""
) else (
    echo [AVISO] No se encontro wkhtmltopdf.exe; se compilara sin el binario integrado.
    set "WK_FLAG="
)

python -m PyInstaller --clean --noconfirm --onedir --windowed ^
  --icon="assets\opentrip_icon.ico" ^
  --name "OpenTrip-ERP" ^
  --collect-all customtkinter ^
  --add-data "assets;assets" ^
  --add-data "plantilla_recibo.html;." ^
  --add-data "supabase_schema.sql;." ^
  %WK_FLAG% ^
  main.py

echo.
if %errorlevel% equ 0 (
    echo [LISTO] Ejecutable generado en: dist\OpenTrip-ERP\OpenTrip-ERP.exe
) else (
    echo [ERROR] Revisa los mensajes anteriores.
)
pause
