# ui_conexion.py
import os
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

from estilos import COLORES, GestorFuentes
from db_config import (
    cargar_config_conexion,
    guardar_config_conexion,
    probar_conexion_servidor,
    generar_tablas_bd,
    ruta_schema_sql,
)
from base_datos import reiniciar_conexion, inicializar_bd


class DialogoConexionBD(ctk.CTkToplevel):
    """Modal para configurar el modo de base de datos: Local (SQLite) o Servidor Web (Supabase/PostgreSQL)."""

    def __init__(self, master, on_saved=None):
        super().__init__(master)
        self.on_saved = on_saved
        self.title("Configuración de Base de Datos — OpenTrip ERP")
        self.geometry("600x610")
        self.resizable(False, False)
        self.configure(fg_color=COLORES["main_bg"])
        self.transient(master)
        self.grab_set()

        cfg = cargar_config_conexion()
        self.var_modo = tk.StringVar(value=cfg.get("db_mode", "local"))
        self.var_local_path = tk.StringVar(value=cfg.get("local_db_path", "opentrip_local.db"))
        self.var_url = tk.StringVar(value=cfg.get("supabase_url", ""))
        self.var_key = tk.StringVar(value=cfg.get("supabase_key", ""))
        self.var_pg_uri = tk.StringVar(value=cfg.get("database_url", ""))
        self._mostrar_token = False

        self._construir_ui()
        self._actualizar_estado_campos()

    def _construir_ui(self):
        cont = ctk.CTkFrame(
            self,
            fg_color=COLORES["card_bg"],
            border_width=1,
            border_color=COLORES["card_border"],
            corner_radius=12,
        )
        cont.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            cont,
            text="🔌 Origen de Datos (Local o Servidor Web)",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color=COLORES["flecha_amarilla"],
        ).pack(anchor="w", padx=20, pady=(16, 4))

        ctk.CTkLabel(
            cont,
            text="Elige una base de datos local SQLite o conecta mediante URL y Token a un servidor web.",
            font=GestorFuentes.fuente_texto(size=12),
            text_color=COLORES["texto_gris"],
            wraplength=520,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # Selector de modo
        frame_modo = ctk.CTkFrame(cont, fg_color=COLORES["header_tabla_bg"], corner_radius=8)
        frame_modo.pack(fill="x", padx=20, pady=(0, 12))

        ctk.CTkRadioButton(
            frame_modo,
            text="Base de Datos Local (SQLite - Sin internet)",
            variable=self.var_modo,
            value="local",
            command=self._actualizar_estado_campos,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=COLORES["texto_blanco"],
            fg_color=COLORES["exito_verde"],
            hover_color=COLORES["btn_nuevo_hover"],
        ).pack(anchor="w", padx=14, pady=(10, 6))

        ctk.CTkRadioButton(
            frame_modo,
            text="Servidor Web Remoto (URL + Token / Supabase / PostgreSQL)",
            variable=self.var_modo,
            value="server",
            command=self._actualizar_estado_campos,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=COLORES["texto_blanco"],
            fg_color=COLORES["alerta_mostaza"],
            hover_color=COLORES["btn_amarillo_hover"],
        ).pack(anchor="w", padx=14, pady=(0, 10))

        # Panel Local
        self.frame_local = ctk.CTkFrame(
            cont, fg_color=COLORES["topbar_bg"], corner_radius=8,
            border_width=1, border_color=COLORES["card_border"]
        )
        self.frame_local.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(
            self.frame_local,
            text="Archivo de Base de Datos Local (.db):",
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            text_color=COLORES["texto_gris"],
        ).pack(anchor="w", padx=12, pady=(10, 4))

        fila_local = ctk.CTkFrame(self.frame_local, fg_color="transparent")
        fila_local.pack(fill="x", padx=12, pady=(0, 12))

        self.entry_local = ctk.CTkEntry(
            fila_local,
            textvariable=self.var_local_path,
            fg_color=COLORES["input_bg"],
            border_color=COLORES["input_border"],
            text_color=COLORES["texto_blanco"],
        )
        self.entry_local.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_examinar = ctk.CTkButton(
            fila_local,
            text="Examinar...",
            width=100,
            fg_color=COLORES["btn_refresh_bg"],
            hover_color=COLORES["btn_refresh_hover"],
            text_color=COLORES["texto_blanco"],
            command=self._seleccionar_archivo_db,
        )
        self.btn_examinar.pack(side="right")

        # Panel Servidor Web
        self.frame_server = ctk.CTkFrame(
            cont, fg_color=COLORES["topbar_bg"], corner_radius=8,
            border_width=1, border_color=COLORES["card_border"]
        )
        self.frame_server.pack(fill="x", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            self.frame_server,
            text="URL del Servidor Web (ej. https://tu-proyecto.supabase.co):",
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            text_color=COLORES["texto_gris"],
        ).pack(anchor="w", padx=12, pady=(10, 4))

        self.entry_url = ctk.CTkEntry(
            self.frame_server,
            textvariable=self.var_url,
            placeholder_text="https://tu-proyecto.supabase.co",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["input_border"],
            text_color=COLORES["texto_blanco"],
        )
        self.entry_url.pack(fill="x", padx=12, pady=(0, 8))

        ctk.CTkLabel(
            self.frame_server,
            text="Token / API Key del Servidor:",
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            text_color=COLORES["texto_gris"],
        ).pack(anchor="w", padx=12, pady=(2, 4))

        fila_token = ctk.CTkFrame(self.frame_server, fg_color="transparent")
        fila_token.pack(fill="x", padx=12, pady=(0, 8))

        self.entry_key = ctk.CTkEntry(
            fila_token,
            textvariable=self.var_key,
            placeholder_text="Pega aquí tu Token o API Key...",
            show="*",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["input_border"],
            text_color=COLORES["texto_blanco"],
        )
        self.entry_key.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_ver_token = ctk.CTkButton(
            fila_token,
            text="Ver",
            width=60,
            fg_color=COLORES["btn_refresh_bg"],
            hover_color=COLORES["btn_refresh_hover"],
            text_color=COLORES["texto_blanco"],
            command=self._toggle_token,
        )
        self.btn_ver_token.pack(side="right")

        ctk.CTkLabel(
            self.frame_server,
            text="URI PostgreSQL (Opcional - para crear tablas remotas con 1 clic):",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=COLORES["texto_muted"],
        ).pack(anchor="w", padx=12, pady=(2, 4))

        self.entry_pg_uri = ctk.CTkEntry(
            self.frame_server,
            textvariable=self.var_pg_uri,
            placeholder_text="postgresql://postgres:password@host:5432/postgres",
            show="*",
            fg_color=COLORES["input_bg"],
            border_color=COLORES["input_border"],
            text_color=COLORES["texto_blanco"],
        )
        self.entry_pg_uri.pack(fill="x", padx=12, pady=(0, 12))

        # Botones de acción rápida (Probar + Generar Tablas)
        fila_tools = ctk.CTkFrame(cont, fg_color="transparent")
        fila_tools.pack(fill="x", padx=20, pady=(2, 8))

        self.btn_probar = ctk.CTkButton(
            fila_tools,
            text="Probar Servidor",
            fg_color=COLORES["btn_amarillo_bg"],
            hover_color=COLORES["btn_amarillo_hover"],
            text_color="#080E0B",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._probar,
        )
        self.btn_probar.pack(side="left", padx=(0, 8))

        self.btn_generar_tablas = ctk.CTkButton(
            fila_tools,
            text="🛠️ Generar Tablas BD",
            fg_color=COLORES["pill_verde_bg"],
            hover_color=COLORES["pill_verde_hover"],
            text_color=COLORES["flecha_amarilla"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._generar_tablas,
        )
        self.btn_generar_tablas.pack(side="left")

        # Botones inferiores
        fila_btns = ctk.CTkFrame(cont, fg_color="transparent")
        fila_btns.pack(fill="x", padx=20, pady=(8, 16))

        ctk.CTkButton(
            fila_btns,
            text="Cancelar",
            fg_color="transparent",
            border_width=1,
            border_color=COLORES["btn_outline_borde"],
            hover_color=COLORES["btn_outline_hover"],
            text_color=COLORES["texto_gris"],
            width=95,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            fila_btns,
            text="Guardar y Aplicar",
            fg_color=COLORES["btn_nuevo_bg"],
            hover_color=COLORES["btn_nuevo_hover"],
            text_color=COLORES["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            width=160,
            command=self._guardar,
        ).pack(side="right")

    def _toggle_token(self):
        self._mostrar_token = not self._mostrar_token
        self.entry_key.configure(show="" if self._mostrar_token else "*")
        self.btn_ver_token.configure(text="Ocultar" if self._mostrar_token else "Ver")

    def _actualizar_estado_campos(self):
        es_local = self.var_modo.get() == "local"
        estado_local = "normal" if es_local else "disabled"
        estado_srv = "disabled" if es_local else "normal"

        self.entry_local.configure(state=estado_local)
        self.btn_examinar.configure(state=estado_local)
        self.entry_url.configure(state=estado_srv)
        self.entry_key.configure(state=estado_srv)
        self.btn_ver_token.configure(state=estado_srv)
        self.entry_pg_uri.configure(state=estado_srv)
        self.btn_probar.configure(state=estado_srv)

    def _seleccionar_archivo_db(self):
        ruta = filedialog.asksaveasfilename(
            title="Seleccionar o crear base de datos SQLite",
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db"), ("Todos los archivos", "*.*")],
            initialfile=os.path.basename(self.var_local_path.get() or "opentrip_local.db"),
        )
        if ruta:
            self.var_local_path.set(ruta)

    def _probar(self):
        ok, msg = probar_conexion_servidor(self.var_url.get(), self.var_key.get())
        if ok:
            messagebox.showinfo("Conexión Exitosa", msg, parent=self)
        else:
            messagebox.showerror("Error de Conexión", msg, parent=self)

    def _persistir_campos(self):
        modo = self.var_modo.get()
        guardar_config_conexion({
            "db_mode": modo,
            "local_db_path": self.var_local_path.get().strip() or "opentrip_local.db",
            "supabase_url": self.var_url.get().strip(),
            "supabase_key": self.var_key.get().strip(),
            "database_url": self.var_pg_uri.get().strip(),
            "configurado": True,
        })
        reiniciar_conexion()

    def _generar_tablas(self):
        self._persistir_campos()
        ok, msg = generar_tablas_bd(self.var_pg_uri.get().strip())
        if ok:
            messagebox.showinfo("Tablas Generadas", msg, parent=self)
        else:
            sql_path = ruta_schema_sql()
            if sql_path.exists():
                try:
                    self.clipboard_clear()
                    self.clipboard_append(sql_path.read_text(encoding="utf-8"))
                    msg += "\n\n📋 El contenido de 'supabase_schema.sql' fue copiado al portapapeles para pegarlo en tu SQL Editor."
                except Exception:
                    pass
            messagebox.showwarning("Generación de Tablas", msg, parent=self)

    def _guardar(self):
        modo = self.var_modo.get()
        if modo == "server":
            if not self.var_url.get().strip() or not self.var_key.get().strip():
                messagebox.showwarning(
                    "Campos Incompletos",
                    "Ingresa la URL y el Token / API Key del servidor.",
                    parent=self,
                )
                return

        self._persistir_campos()
        ok = inicializar_bd()
        if not ok:
            messagebox.showerror(
                "Error al Inicializar",
                "Se guardó la configuración, pero no se pudo inicializar la base de datos.\n"
                "Si es un servidor nuevo, usa '🛠️ Generar Tablas BD' primero.",
                parent=self,
            )
            return

        messagebox.showinfo(
            "Configuración Guardada",
            f"Modo activo: {'Base de Datos Local (SQLite)' if modo == 'local' else 'Servidor Web Remoto'}",
            parent=self,
        )
        if callable(self.on_saved):
            self.on_saved()
        self.destroy()
