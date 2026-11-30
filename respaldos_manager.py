import os
import sys
import json
import shutil
import datetime
import io
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from utilidades import Utilidades
from base_datos import supabase
from db_config import cargar_config_conexion, guardar_config_conexion

SCOPES = ['https://www.googleapis.com/auth/drive.file']
CARPETA_DRIVE_NOMBRE = "Respaldos OpenTrip"


class RespaldosManager:
    @staticmethod
    def _obtener_ruta_credentials():
        """Busca el archivo credentials.json de forma inteligente en múltiples rutas posibles."""
        candidatos = []

        # 0. Directorio persistente del usuario
        try:
            candidatos.append(Utilidades.ruta_datos_persistentes("credentials.json"))
        except Exception:
            pass

        # 1. Si está empaquetado (ejecutable instalado)
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
            candidatos.append(os.path.join(base_dir, "credentials.json"))

        # 2. Al lado del archivo actual (respaldos_manager.py)
        base_dir_script = os.path.dirname(os.path.abspath(__file__))
        candidatos.append(os.path.join(base_dir_script, "credentials.json"))
        candidatos.append(os.path.join(base_dir_script, "..", "credentials.json"))

        # 3. Usar el método original de Utilidades por compatibilidad
        try:
            candidatos.append(Utilidades.ruta_recurso_estatico("credentials.json"))
        except Exception:
            pass

        # 4. Directorio de trabajo actual
        candidatos.append(os.path.abspath("credentials.json"))

        for ruta in candidatos:
            if ruta and os.path.exists(ruta):
                return ruta

        if getattr(sys, 'frozen', False):
            return os.path.join(os.path.dirname(sys.executable), "credentials.json")
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "credentials.json")

    @staticmethod
    def _obtener_servicio_drive(forzar_login: bool = False, ruta_credentials_custom: str = None):
        """Obtiene el cliente autenticado de Google Drive v3."""
        ruta_token = Utilidades.ruta_datos_persistentes("token.json")

        if ruta_credentials_custom and os.path.exists(ruta_credentials_custom):
            destino_creds = Utilidades.ruta_datos_persistentes("credentials.json")
            if os.path.abspath(ruta_credentials_custom) != os.path.abspath(destino_creds):
                shutil.copy2(ruta_credentials_custom, destino_creds)
            ruta_creds = destino_creds
        else:
            ruta_creds = RespaldosManager._obtener_ruta_credentials()

        creds = None
        if not forzar_login and os.path.exists(ruta_token):
            creds = Credentials.from_authorized_user_file(ruta_token, SCOPES)

        if not creds or not creds.valid:
            if not forzar_login and creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(ruta_creds):
                    raise FileNotFoundError(
                        f"Falta el archivo 'credentials.json' de Google OAuth2.\n"
                        f"Descárgalo desde Google Cloud Console y selecciónalo al conectar.\n"
                        f"Buscado en: {ruta_creds}"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(ruta_creds, SCOPES)
                creds = flow.run_local_server(port=0)

            with open(ruta_token, 'w', encoding='utf-8') as token_file:
                token_file.write(creds.to_json())

        return build('drive', 'v3', credentials=creds)

    @staticmethod
    def asegurar_carpeta_drive(service) -> str:
        """
        Busca la carpeta 'Respaldos OpenTrip' en Google Drive; si no existe, la crea
        automáticamente y guarda su ID en la configuración local.
        """
        cfg = cargar_config_conexion()
        folder_id_guardado = (cfg.get("google_drive_folder_id") or "").strip()

        if folder_id_guardado:
            try:
                meta = service.files().get(fileId=folder_id_guardado, fields="id, name, trashed").execute()
                if meta and not meta.get("trashed", False):
                    return meta["id"]
            except Exception:
                pass

        query = (
            f"mimeType = 'application/vnd.google-apps.folder' "
            f"and name = '{CARPETA_DRIVE_NOMBRE}' and trashed = false"
        )
        res = service.files().list(q=query, spaces='drive', fields='files(id, name)', pageSize=5).execute()
        archivos = res.get('files', [])

        if archivos:
            folder_id = archivos[0]['id']
        else:
            metadata = {
                'name': CARPETA_DRIVE_NOMBRE,
                'mimeType': 'application/vnd.google-apps.folder',
            }
            carpeta = service.files().create(body=metadata, fields='id').execute()
            folder_id = carpeta['id']

        guardar_config_conexion({"google_drive_folder_id": folder_id})
        return folder_id

    @staticmethod
    def conectar_cuenta_google(ruta_credentials_custom: str = None) -> tuple[bool, str]:
        """Conecta la cuenta de Google vía OAuth2 y crea/verifica la carpeta 'Respaldos OpenTrip'."""
        try:
            service = RespaldosManager._obtener_servicio_drive(
                forzar_login=True,
                ruta_credentials_custom=ruta_credentials_custom,
            )
            folder_id = RespaldosManager.asegurar_carpeta_drive(service)

            info_usuario = ""
            try:
                about = service.about().get(fields="user(emailAddress,displayName)").execute()
                user = about.get("user") or {}
                email = user.get("emailAddress") or ""
                if email:
                    info_usuario = f" ({email})"
            except Exception:
                pass

            return True, (
                f"Cuenta de Google conectada{info_usuario}.\n"
                f"Carpeta '{CARPETA_DRIVE_NOMBRE}' lista en Google Drive (ID: {folder_id})."
            )
        except Exception as e:
            return False, f"No se pudo conectar la cuenta de Google:\n{e}"

    @staticmethod
    def estado_google_drive() -> tuple[bool, str]:
        """Retorna si existe una sesión de Google Drive activa."""
        ruta_token = Utilidades.ruta_datos_persistentes("token.json")
        if os.path.exists(ruta_token):
            try:
                creds = Credentials.from_authorized_user_file(ruta_token, SCOPES)
                if creds and (creds.valid or creds.refresh_token):
                    return True, f"Conectado · Carpeta: {CARPETA_DRIVE_NOMBRE}"
            except Exception:
                pass
        return False, "No conectado"

    @staticmethod
    def desconectar_cuenta_google() -> bool:
        """Elimina el token local de Google Drive."""
        ruta_token = Utilidades.ruta_datos_persistentes("token.json")
        try:
            if os.path.exists(ruta_token):
                os.remove(ruta_token)
            guardar_config_conexion({"google_drive_folder_id": ""})
            return True
        except Exception:
            return False

    @staticmethod
    def subir_respaldo():
        try:
            service = RespaldosManager._obtener_servicio_drive(forzar_login=False)
            id_carpeta_drive = RespaldosManager.asegurar_carpeta_drive(service)

            tablas = [
                "configuracion",
                "asesores",
                "clientes",
                "historial_puntos",
                "operadoras",
                "grupos",
                "tarifas_extra",
                "habitaciones",
                "pagos",
                "alarmas_personalizadas",
            ]
            respaldo = {}
            for tabla in tablas:
                try:
                    res = supabase.table(tabla).select("*").execute()
                    respaldo[tabla] = res.data
                except Exception:
                    if tabla == "alarmas_personalizadas":
                        respaldo[tabla] = []
                    else:
                        raise

            fecha_str = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
            nombre_archivo = f"Respaldo_OpenTrip_{fecha_str}.json"

            file_metadata = {
                'name': nombre_archivo,
                'parents': [id_carpeta_drive],
            }

            json_str = json.dumps(respaldo, indent=4, ensure_ascii=False)
            stream = io.BytesIO(json_str.encode('utf-8'))

            media = MediaIoBaseUpload(stream, mimetype='application/json', resumable=True)

            service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id'
            ).execute()

            return True, f"Respaldo '{nombre_archivo}' subido exitosamente a '{CARPETA_DRIVE_NOMBRE}' en Google Drive."

        except Exception as e:
            return False, f"Error al conectar con Drive:\n{str(e)}"

    @staticmethod
    def generar_respaldo_local_unico(ruta_destino):
        """Descarga todo de la BD activa y lo guarda en un archivo JSON local."""
        tablas = [
            "configuracion",
            "asesores",
            "clientes",
            "historial_puntos",
            "operadoras",
            "grupos",
            "tarifas_extra",
            "habitaciones",
            "pagos",
            "alarmas_personalizadas",
        ]
        respaldo = {}
        for tabla in tablas:
            try:
                res = supabase.table(tabla).select("*").execute()
                respaldo[tabla] = res.data
            except Exception:
                if tabla == "alarmas_personalizadas":
                    respaldo[tabla] = []
                else:
                    raise

        with open(ruta_destino, 'w', encoding='utf-8') as f:
            json.dump(respaldo, f, indent=4, ensure_ascii=False)
