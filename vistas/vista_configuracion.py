# vistas/vista_configuracion.py
import time
import threading
import customtkinter as ctk
import tkinter.messagebox as mb
from tkinter import filedialog

from cache_manager import CacheManager
from base_datos import supabase
from ui_alertas import AlertasUX


class VistaConfiguracion(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        ctk.CTkLabel(
            self,
            text="Configuración y Respaldos (Nube)",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(pady=(20, 10))

        # Guardias de idempotencia y secuencia de navegación
        self._cargando = False
        self._ultima_carga_ts = 0.0
        self._nav_seq_esperado = None

        # --- CONTENEDOR PRINCIPAL ---
        self.campos_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.campos_frame.pack(pady=5, padx=40, fill="both", expand=True)
        self.campos_frame.grid_columnconfigure(0, weight=1)
        self.campos_frame.grid_columnconfigure(1, weight=1)

        # =========================================================
        # SECCIÓN IZQUIERDA: DATOS DE LA AGENCIA Y ASESORES
        # =========================================================
        f_izq = ctk.CTkFrame(self.campos_frame, corner_radius=10, fg_color="#182B21")
        f_izq.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ctk.CTkLabel(
            f_izq,
            text="Datos del Negocio (Recibos)",
            font=ctk.CTkFont(weight="bold", size=16),
            text_color="#7DD3FC",
        ).pack(pady=(15, 15))

        f_nom = ctk.CTkFrame(f_izq, fg_color="transparent")
        f_nom.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(f_nom, text="Nombre de Agencia:", anchor="w", width=120).pack(side="left")
        self.ent_nombre = ctk.CTkEntry(f_nom, width=250)
        self.ent_nombre.pack(side="left", fill="x", expand=True)

        f_dir = ctk.CTkFrame(f_izq, fg_color="transparent")
        f_dir.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(f_dir, text="Dirección Física:", anchor="w", width=120).pack(side="left")
        self.ent_direccion = ctk.CTkEntry(f_dir, width=250)
        self.ent_direccion.pack(side="left", fill="x", expand=True)

        f_rnt = ctk.CTkFrame(f_izq, fg_color="transparent")
        f_rnt.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(f_rnt, text="RNT:", anchor="w", width=120).pack(side="left")
        self.ent_rnt = ctk.CTkEntry(f_rnt, width=250)
        self.ent_rnt.pack(side="left", fill="x", expand=True)

        self.btn_guardar_agencia = ctk.CTkButton(
            f_izq,
            text="Guardar Datos de Agencia",
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.guardar_datos_agencia,
        )
        self.btn_guardar_agencia.pack(pady=15)

        # --- ASESORES ---
        ctk.CTkLabel(
            f_izq,
            text="Gestión de Asesores",
            font=ctk.CTkFont(weight="bold", size=16),
            text_color="#FACC15",
        ).pack(pady=(20, 5))

        self.frame_nuevo_asesor = ctk.CTkFrame(f_izq, fg_color="transparent")
        self.frame_nuevo_asesor.pack(fill="x", padx=20, pady=5)

        self.ent_nuevo_asesor_nombre = ctk.CTkEntry(
            self.frame_nuevo_asesor, placeholder_text="Nombre asesor", width=150
        )
        self.ent_nuevo_asesor_nombre.pack(side="left", padx=(0, 5), expand=True, fill="x")

        self.ent_nuevo_asesor_tel = ctk.CTkEntry(
            self.frame_nuevo_asesor, placeholder_text="WhatsApp", width=120
        )
        self.ent_nuevo_asesor_tel.pack(side="left", padx=(0, 5))

        self.btn_agregar_asesor = ctk.CTkButton(
            self.frame_nuevo_asesor,
            text="+ Agregar",
            width=80,
            fg_color="green",
            hover_color="darkgreen",
            command=self.agregar_asesor,
        )
        self.btn_agregar_asesor.pack(side="left")

        self.frame_lista_asesores = ctk.CTkScrollableFrame(f_izq, height=120)
        self.frame_lista_asesores.pack(fill="x", padx=20, pady=(5, 20))

        # =========================================================
        # SECCIÓN DERECHA: RESPALDOS Y CONEXIÓN BD
        # =========================================================
        f_der = ctk.CTkFrame(self.campos_frame, corner_radius=10, fg_color="#101C16")
        f_der.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        ctk.CTkLabel(
            f_der,
            text="Base de Datos y Respaldos",
            font=ctk.CTkFont(weight="bold", size=16),
            text_color="#22C55E",
        ).pack(pady=(15, 15))

        texto_info = (
            "Puedes operar con una base de datos local (SQLite) o conectar a un\n"
            "servidor remoto (Supabase). Usa estas opciones para configurar\n"
            "tu conexión o generar respaldos en JSON / Google Drive."
        )
        ctk.CTkLabel(f_der, text=texto_info, text_color="#A7C4B5", justify="center").pack(pady=(0, 15))

        self.btn_conexion_bd = ctk.CTkButton(
            f_der,
            text="🔌 Configurar BD (Local / Servidor)",
            fg_color="#CA8A04",
            hover_color="#EAB308",
            text_color="#080E0B",
            height=40,
            font=ctk.CTkFont(weight="bold", size=14),
            command=self._abrir_dialogo_conexion,
        )
        self.btn_conexion_bd.pack(fill="x", padx=40, pady=(4, 8))

        self.btn_generar_tablas = ctk.CTkButton(
            f_der,
            text="🛠️ Generar Tablas de BD (si no existen)",
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#FACC15",
            height=40,
            font=ctk.CTkFont(weight="bold", size=13),
            command=self._generar_tablas_bd,
        )
        self.btn_generar_tablas.pack(fill="x", padx=40, pady=(0, 12))

        self.lbl_estado_google = ctk.CTkLabel(
            f_der,
            text="Google Drive: Verificando...",
            text_color="#A7C4B5",
            font=ctk.CTkFont(size=12),
        )
        self.lbl_estado_google.pack(pady=(2, 4))

        self.btn_conectar_google = ctk.CTkButton(
            f_der,
            text="🔗 Conectar Cuenta de Google (Drive)",
            fg_color="#182B21",
            hover_color="#233E30",
            border_width=1,
            border_color="#22C55E",
            text_color="#F0FDF4",
            height=40,
            font=ctk.CTkFont(weight="bold", size=13),
            command=self._conectar_google_drive,
        )
        self.btn_conectar_google.pack(fill="x", padx=40, pady=(0, 12))

        self.btn_exportar = ctk.CTkButton(
            f_der,
            text="☁️ Realizar Respaldo Manual",
            fg_color="#16A34A",
            hover_color="#15803D",
            height=42,
            font=ctk.CTkFont(weight="bold", size=14),
            command=self.accion_respaldo_manual,
        )
        self.btn_exportar.pack(fill="x", padx=40, pady=(0, 10))

        self.btn_importar = ctk.CTkButton(
            f_der,
            text="➕ Restaurar / Subir Respaldo",
            fg_color="#8e44ad",
            hover_color="#732d91",
            height=42,
            font=ctk.CTkFont(weight="bold", size=14),
            command=self.accion_restaurar_bd,
        )
        self.btn_importar.pack(fill="x", padx=40, pady=(0, 14))

        self._refrescar_estado_google()

        # Carga inicial protegida por guardia de idempotencia
        self.cargar_datos_inteligente()

    def cargar_datos_inteligente(self, forzar: bool = False, nav_seq: int = None):
        """Carga los datos de agencia y asesores con guardia de idempotencia de 500 ms."""
        ahora = time.monotonic()
        if not forzar:
            if self._cargando or (ahora - self._ultima_carga_ts) < 0.5:
                return

        self._cargando = True
        self._ultima_carga_ts = ahora
        seq_local = nav_seq if nav_seq is not None else self._nav_seq_esperado

        def _hilo_cargar_todo():
            datos_agencia = None
            lista_asesores = None
            try:
                res_conf = supabase.table("configuracion").select("*").limit(1).execute()
                if res_conf.data:
                    datos_agencia = res_conf.data[0]
            except Exception as e:
                print(f"Error al cargar agencia: {e}")

            try:
                res_as = supabase.table("asesores").select("*").order("id").execute()
                lista_asesores = res_as.data or []
            except Exception as e:
                print(f"Error al cargar asesores: {e}")

            def _aplicar_ui():
                self._cargando = False
                if not self.winfo_exists():
                    return
                if seq_local is not None and self._nav_seq_esperado is not None and seq_local != self._nav_seq_esperado:
                    return
                if datos_agencia is not None:
                    self._poblar_datos_agencia(datos_agencia)
                if lista_asesores is not None:
                    self._poblar_lista_asesores(lista_asesores)

            if self.winfo_exists():
                self.after(0, _aplicar_ui)
            else:
                self._cargando = False

        threading.Thread(target=_hilo_cargar_todo, daemon=True).start()

    # ==================== LÓGICA DE AGENCIA (SUPABASE) ====================
    def _poblar_datos_agencia(self, datos: dict):
        if not self.winfo_exists():
            return
        self.ent_nombre.delete(0, 'end')
        self.ent_nombre.insert(0, datos.get("nombre_agencia", "") or "")
        self.ent_direccion.delete(0, 'end')
        self.ent_direccion.insert(0, datos.get("direccion", "") or "")
        self.ent_rnt.delete(0, 'end')
        self.ent_rnt.insert(0, datos.get("rnt", "") or "")

    def cargar_datos_agencia(self):
        self.cargar_datos_inteligente()

    def guardar_datos_agencia(self):
        nombre = self.ent_nombre.get().strip()
        direccion = self.ent_direccion.get().strip()
        rnt = self.ent_rnt.get().strip()

        def procesar_guardado():
            try:
                res = supabase.table("configuracion").select("id").execute()
                if res.data:
                    id_conf = res.data[0]['id']
                    supabase.table("configuracion").update({
                        "nombre_agencia": nombre,
                        "direccion": direccion,
                        "rnt": rnt,
                    }).eq("id", id_conf).execute()
                else:
                    supabase.table("configuracion").insert({
                        "nombre_agencia": nombre,
                        "direccion": direccion,
                        "rnt": rnt,
                    }).execute()
                if self.winfo_exists():
                    mb.showinfo("Éxito", "Datos de la agencia actualizados en la Nube.", parent=self.winfo_toplevel())
            except Exception as e:
                if self.winfo_exists():
                    mb.showerror("Error", f"Fallo al conectar con la Nube:\n{e}", parent=self.winfo_toplevel())

        AlertasUX.confirmar_accion_critica(
            self,
            "Guardar Configuración",
            "¿Confirmas los cambios?\nEstos aparecerán en los recibos generados.",
            procesar_guardado,
        )

    # ==================== LÓGICA DE ASESORES (SUPABASE) ====================
    def _poblar_lista_asesores(self, asesores: list):
        if not self.winfo_exists():
            return
        for widget in self.frame_lista_asesores.winfo_children():
            widget.destroy()

        if not asesores:
            ctk.CTkLabel(
                self.frame_lista_asesores,
                text="No hay asesores en la Nube.",
                text_color="gray50",
                font=ctk.CTkFont(slant="italic"),
            ).pack(pady=10)
            return

        for asesor in asesores:
            id_asesor = asesor['id']
            nombre = asesor['nombre']
            telefono = asesor['telefono']

            fila = ctk.CTkFrame(self.frame_lista_asesores, fg_color="transparent")
            fila.pack(fill="x", pady=4)

            ctk.CTkLabel(fila, text=f"{nombre} - {telefono}", anchor="w").pack(side="left", padx=5)
            btn_eliminar = ctk.CTkButton(
                fila,
                text="X",
                width=30,
                fg_color="#c0392b",
                hover_color="#922b21",
                command=lambda i=id_asesor: AlertasUX.confirmar_accion_critica(
                    self,
                    "Eliminar Asesor",
                    "¿Seguro que deseas eliminar este asesor?",
                    lambda: self.eliminar_asesor(i),
                    es_peligroso=True,
                ),
            )
            btn_eliminar.pack(side="right", padx=5)

    def refrescar_asesores(self):
        def _hilo_asesores():
            try:
                res = supabase.table("asesores").select("*").order("id").execute()
                datos = res.data or []
                if self.winfo_exists():
                    self.after(0, lambda: self._poblar_lista_asesores(datos) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error al cargar asesores: {e}")

        threading.Thread(target=_hilo_asesores, daemon=True).start()

    def agregar_asesor(self):
        nombre = self.ent_nuevo_asesor_nombre.get().strip()
        telefono = self.ent_nuevo_asesor_tel.get().strip()
        if nombre and telefono:
            try:
                supabase.table("asesores").insert({"nombre": nombre, "telefono": telefono}).execute()
                self.ent_nuevo_asesor_nombre.delete(0, 'end')
                self.ent_nuevo_asesor_tel.delete(0, 'end')
                self.refrescar_asesores()
            except Exception as e:
                mb.showerror("Error", f"Fallo al agregar:\n{e}", parent=self.winfo_toplevel())

    def eliminar_asesor(self, id_asesor):
        try:
            supabase.table("asesores").delete().eq("id", id_asesor).execute()
            self.refrescar_asesores()
        except Exception as e:
            mb.showerror("Error", f"Fallo al eliminar:\n{e}", parent=self.winfo_toplevel())

    # ==================== LÓGICA DE BOTONES DE RESPALDO ====================
    def accion_respaldo_manual(self):
        self.btn_exportar.configure(text="⏳ Extrayendo y Subiendo a Drive...", state="disabled", fg_color="gray40")

        def tarea_hilo():
            from respaldos_manager import RespaldosManager
            exito, msj = RespaldosManager.subir_respaldo()

            def actualizar_ui():
                if not self.winfo_exists():
                    return
                self.btn_exportar.configure(text="☁️ Realizar Respaldo Manual", state="normal", fg_color="#2980b9")
                if exito:
                    mb.showinfo("Respaldo Exitoso", msj, parent=self.winfo_toplevel())
                else:
                    mb.showerror("Error al Respaldar", msj, parent=self.winfo_toplevel())

            if self.winfo_exists():
                self.after(0, actualizar_ui)

        threading.Thread(target=tarea_hilo, daemon=True).start()

    def accion_restaurar_bd(self):
        ruta_origen = filedialog.askopenfilename(
            filetypes=[("Respaldo JSON", "*.json")],
            title="Seleccionar archivo de respaldo (.json)",
        )
        if not ruta_origen:
            return

        confirmacion = mb.askyesno(
            "⚠️ ¡Peligro: Sobrescribir Nube!",
            "Estás a punto de inyectar un respaldo local en Supabase.\n"
            "Esto actualizará y podría sobrescribir los datos actuales en vivo.\n"
            "¿Estás completamente seguro?",
            parent=self.winfo_toplevel(),
        )

        if confirmacion:
            self.btn_importar.configure(text="⏳ Inyectando a Supabase...", state="disabled", fg_color="gray40")

            def proceso_inyeccion():
                from utilidades import Utilidades
                exito, mensaje = Utilidades.inyectar_json_a_supabase(ruta_origen)
                if exito:
                    CacheManager.invalidar_todo_operativo()

                def actualizar_ui():
                    if not self.winfo_exists():
                        return
                    self.btn_importar.configure(text="➕ Restaurar / Subir Respaldo", state="normal", fg_color="#8e44ad")
                    if exito:
                        self.cargar_datos_inteligente(forzar=True)
                        mb.showinfo("☁️ Nube Restaurada", mensaje, parent=self.winfo_toplevel())
                    else:
                        mb.showerror("❌ Error Crítico", mensaje, parent=self.winfo_toplevel())

                if self.winfo_exists():
                    self.after(0, actualizar_ui)

            threading.Thread(target=proceso_inyeccion, daemon=True).start()

    def _abrir_dialogo_conexion(self):
        from ui_conexion import DialogoConexionBD
        DialogoConexionBD(self.winfo_toplevel(), on_saved=lambda: self.cargar_datos_inteligente(forzar=True))

    def _refrescar_estado_google(self):
        try:
            conectado, texto = RespaldosManager.estado_google_drive()
            color = "#22C55E" if conectado else "#A7C4B5"
            self.lbl_estado_google.configure(text=f"Google Drive: {texto}", text_color=color)
        except Exception:
            pass

    def _conectar_google_drive(self):
        ruta_creds = RespaldosManager._obtener_ruta_credentials()
        ruta_custom = None
        if not os.path.exists(ruta_creds):
            seleccion = filedialog.askopenfilename(
                title="Selecciona tu archivo credentials.json de Google OAuth2",
                filetypes=[("Credenciales Google JSON", "*.json")],
            )
            if not seleccion:
                return
            ruta_custom = seleccion

        self.btn_conectar_google.configure(text="⏳ Conectando con Google...", state="disabled")

        def _hilo():
            ok, msg = RespaldosManager.conectar_cuenta_google(ruta_credentials_custom=ruta_custom)

            def _ui():
                if not self.winfo_exists():
                    return
                self.btn_conectar_google.configure(text="🔗 Conectar Cuenta de Google (Drive)", state="normal")
                self._refrescar_estado_google()
                if ok:
                    mb.showinfo("Google Drive Conectado", msg, parent=self.winfo_toplevel())
                else:
                    mb.showerror("Error de Conexión Google", msg, parent=self.winfo_toplevel())

            if self.winfo_exists():
                self.after(0, _ui)

        threading.Thread(target=_hilo, daemon=True).start()

    def _generar_tablas_bd(self):
        from db_config import generar_tablas_bd, ruta_schema_sql
        ok, msg = generar_tablas_bd()
        if ok:
            self.cargar_datos_inteligente(forzar=True)
            mb.showinfo("Tablas Generadas", msg, parent=self.winfo_toplevel())
        else:
            sql_path = ruta_schema_sql()
            if sql_path.exists():
                try:
                    self.clipboard_clear()
                    self.clipboard_append(sql_path.read_text(encoding="utf-8"))
                    msg += "\n\n📋 El contenido de 'supabase_schema.sql' se copió al portapapeles."
                except Exception:
                    pass
            mb.showwarning("Generación de Tablas", msg, parent=self.winfo_toplevel())


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaConfiguracion OpenTrip")
    root.geometry("1200x680")
    vista = VistaConfiguracion(root)
    vista.pack(fill="both", expand=True)
    root.mainloop()