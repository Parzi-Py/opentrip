# main.py
import os
import sys
import io
import inspect
import threading
import time
import schedule
from datetime import datetime
import tkinter as tk
from PIL import Image, ImageTk

# ==========================================
# IMPORTACIONES DEL PROYECTO
# ==========================================
import customtkinter as ctk
from estilos import COLORES, GestorFuentes, IconosUI, aplicar_tema_jaratrip
from utilidades import Utilidades
from respaldos_manager import RespaldosManager
from cache_manager import CacheManager
from auth_manager import (
    SessionManager,
    ModalLogin,
    ModalCambiarPasswordAdmin,
    inicializar_usuarios,
    dibujar_icono_logout,
    dibujar_icono_llave,
)
from vistas.vista_grupos import VistaGrupos
from vistas.vista_clientes import VistaClientes
from vistas.vista_configuracion import VistaConfiguracion
from vistas.vista_finanzas import VistaFinanzas
from vistas.vista_alertas import VistaAlertas
from vistas.vista_metas import VistaMetas
from vistas.vista_reportes import VistaReportes
from script_caducidad import iniciar_auditoria_lealtad

# Forzar UTF-8 en stdout/stderr para evitar errores en consola Windows
try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    if sys.stdout is not None and hasattr(sys.stdout, 'buffer'):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if sys.stderr is not None and hasattr(sys.stderr, 'buffer'):
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


def resource_path(relative_path):
    """Obtiene la ruta absoluta al recurso (desarrollo y PyInstaller)."""
    try:
        if getattr(sys, 'frozen', False):
            base_path = sys._MEIPASS
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        ruta_completa = os.path.join(base_path, relative_path)
        if os.path.exists(ruta_completa):
            return ruta_completa

        if getattr(sys, 'frozen', False):
            base_externa = os.path.dirname(sys.executable)
            ruta_externa = os.path.join(base_externa, relative_path)
            if os.path.exists(ruta_externa):
                return ruta_externa

        return ruta_completa
    except Exception:
        return os.path.abspath(relative_path)


# ==========================================
# CLASE DE LA APLICACIÓN PRINCIPAL
# ==========================================
class Aplicacion(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("OpenTrip ERP - Consola Operativa Global")
        self.geometry("1366x768")
        self.minsize(1100, 650)
        self.configure(fg_color=COLORES.get("main_bg", "#080E0B"))
        try:
            ico_path = resource_path(os.path.join("assets", "opentrip_icon.ico"))
            if not os.path.exists(ico_path):
                ico_path = resource_path(os.path.join("assets", "app.ico"))
            if os.path.exists(ico_path):
                self.iconbitmap(ico_path)
                self.after(250, lambda p=ico_path: self.iconbitmap(p) if self.winfo_exists() else None)
        except Exception:
            pass

        # Centrar ventana principal en pantalla
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width // 2) - (1366 // 2)
        y = (screen_height // 2) - (768 // 2)
        self.geometry(f"1366x768+{x}+{y}")

        # --- CONTROL DE NAVEGACIÓN, DEBOUNCE Y RETORNO ---
        self._nav_seq = 0
        self._nav_after_id = None
        self._origen_estado_cuenta = None  # Solo primitivos: {"vista": "clientes"|"grupos", "id": int}

        # --- MOTOR DE LEALTAD EN SEGUNDO PLANO ---
        def _iniciar_auditoria_segura():
            for intento in range(5):
                try:
                    iniciar_auditoria_lealtad()
                    break
                except Exception:
                    time.sleep(1 + (intento * 0.5))

        threading.Thread(target=_iniciar_auditoria_segura, daemon=True).start()

        # --- CONTROL DE PLANIFICADOR Y CIERRE ---
        self._planificador_iniciado = False
        if SessionManager.es_admin():
            self.iniciar_planificador_respaldos()
        self.protocol("WM_DELETE_WINDOW", self.cerrar_aplicacion)
        Utilidades.actualizar_bd_dinamica()

        # Inicialización de usuarios RBAC en segundo plano
        threading.Thread(target=inicializar_usuarios, daemon=True).start()

        # =========================================================================
        # 1. CONTENEDOR MAESTRO CENTRAL (PANTALLA COMPLETA)
        # =========================================================================
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.frame_contenedor_central = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=COLORES.get("main_bg", "#080E0B")
        )
        self.frame_contenedor_central.grid(row=0, column=0, sticky="nsew")
        self.frame_contenedor_central.grid_rowconfigure(0, weight=1)
        self.frame_contenedor_central.grid_columnconfigure(0, weight=1)

        # =========================================================================
        # 2. BOTÓN DE MENÚ FLOTANTE (ABRIR SIDEBAR EMERGENTE)
        # =========================================================================
        self.btn_abrir_menu = ctk.CTkButton(
            self,
            text="☰  MENÚ",
            width=118,
            height=38,
            corner_radius=8,
            fg_color=COLORES.get("header_tabla_bg", "#13241C"),
            hover_color=COLORES.get("fila_hover", "#192F24"),
            border_width=1,
            border_color=COLORES.get("btn_outline_borde", "#284737"),
            text_color=COLORES.get("flecha_amarilla", "#FACC15"),
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self.abrir_sidebar_emergente
        )
        self.btn_abrir_menu.place(x=14, y=9)

        # =========================================================================
        # 3. SIDEBAR LATERAL SOBREPUESTO (DRAWER FLOTANTE)
        # =========================================================================
        self.ancho_sidebar = 275
        self.sidebar_abierto = False
        self._animando_sidebar = False

        self.backdrop_emergente = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color="#000000"
        )
        self.backdrop_emergente.bind("<Button-1>", lambda e: self.cerrar_sidebar_emergente())

        self.frame_lateral = ctk.CTkFrame(
            self,
            width=self.ancho_sidebar,
            corner_radius=0,
            border_width=1,
            border_color=COLORES.get("sidebar_borde", "#1E293B"),
            fg_color=COLORES.get("sidebar_bg", "#040E1F")
        )
        self.frame_lateral.place(x=-self.ancho_sidebar, y=0, relheight=1.0)
        self.frame_lateral.grid_propagate(False)

        self.frame_lateral.grid_rowconfigure(10, weight=1)
        self.frame_lateral.grid_columnconfigure(0, weight=1)

        # Encabezado del Drawer
        self.frame_top_drawer = ctk.CTkFrame(self.frame_lateral, fg_color="transparent")
        self.frame_top_drawer.grid(row=0, column=0, pady=(18, 4), padx=16, sticky="ew")
        self.frame_top_drawer.grid_columnconfigure(0, weight=1)
        self.frame_top_drawer.grid_columnconfigure(1, weight=0)

        self.logo_label = ctk.CTkLabel(
            self.frame_top_drawer,
            text="OpenTrip ERP",
            text_color=COLORES.get("flecha_amarilla", "#FACC15"),
            font=GestorFuentes.fuente_texto(size=22, weight="bold"),
            anchor="w"
        )
        self.logo_label.grid(row=0, column=0, sticky="w")

        self.btn_cerrar_drawer = ctk.CTkButton(
            self.frame_top_drawer,
            text="✕",
            width=30,
            height=30,
            corner_radius=6,
            fg_color=COLORES.get("header_tabla_bg", "#13241C"),
            hover_color=COLORES.get("danger_bg", "#991B1B"),
            text_color=COLORES.get("texto_gris", "#A7C4B5"),
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            command=self.cerrar_sidebar_emergente
        )
        self.btn_cerrar_drawer.grid(row=0, column=1, sticky="e")

        self.lbl_subtitulo = ctk.CTkLabel(
            self.frame_lateral,
            text="ERP Operaciones v4.18",
            text_color=COLORES.get("texto_muted", "#6B8E7B"),
            font=GestorFuentes.fuente_texto(size=11, weight="normal"),
            anchor="w"
        )
        self.lbl_subtitulo.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="w")

        # Tarjeta de Usuario en Drawer
        self.frame_user_badge = ctk.CTkFrame(
            self.frame_lateral,
            fg_color=COLORES.get("card_bg", "#101C16"),
            corner_radius=8,
            border_width=1,
            border_color=COLORES.get("card_border", "#1E3529")
        )
        self.frame_user_badge.grid(row=2, column=0, padx=14, pady=(0, 14), sticky="ew")

        self.lbl_sesion_activa = ctk.CTkLabel(
            self.frame_user_badge,
            text="Conectando sesión...",
            text_color=COLORES.get("texto_gris", "#A7C4B5"),
            font=GestorFuentes.fuente_texto(size=12, weight="normal"),
            anchor="w"
        )
        self.lbl_sesion_activa.pack(padx=10, pady=6, fill="x")

        self.fuente_menu_normal = GestorFuentes.fuente_texto(size=13, weight="normal")
        self.fuente_menu_activa = GestorFuentes.fuente_texto(size=13, weight="bold")

        # Botones de navegación (Filas 3 a 8)
        self.btn_grupos = self._crear_boton_menu("Grupos y Habitaciones", self.mostrar_grupos, fila=3)
        self.btn_reservas = self._crear_boton_menu("Clientes y Reservas", self.mostrar_reservas, fila=4)
        self.btn_finanzas = self._crear_boton_menu("Finanzas y Recibos", self.mostrar_finanzas, fila=5)
        self.btn_metas = self._crear_boton_menu("Metas y Rendimiento", self.mostrar_metas, fila=6)
        self.btn_alertas = self._crear_boton_menu(
            "Alertas",
            self.mostrar_alertas,
            fila=7,
            color_texto=COLORES.get("alerta_mostaza", "#FFB95F")
        )
        self.btn_reportes = self._crear_boton_menu("Reportes", self.mostrar_reportes, fila=8)

        # Opción exclusiva de administrador
        self.btn_cambiar_pwd = ctk.CTkButton(
            self.frame_lateral,
            text="  Usuarios y Contraseñas",
            image=dibujar_icono_llave(size=17, color=COLORES.get("flecha_amarilla", "#FACC15")),
            compound="left",
            height=38,
            corner_radius=6,
            anchor="w",
            fg_color="transparent",
            hover_color=COLORES.get("sidebar_hover", "#15251D"),
            text_color=COLORES.get("flecha_amarilla", "#FACC15"),
            font=self.fuente_menu_normal,
            command=self.abrir_cambio_password_admin,
        )

        # Pie del Drawer
        self.frame_pie_sidebar = ctk.CTkFrame(
            self.frame_lateral,
            height=50,
            corner_radius=0,
            fg_color=COLORES.get("sidebar_footer", "#060B08")
        )
        self.frame_pie_sidebar.grid(row=11, column=0, sticky="ew")
        self.frame_pie_sidebar.grid_propagate(False)
        self.frame_pie_sidebar.grid_columnconfigure(0, weight=1)
        self.frame_pie_sidebar.grid_columnconfigure(1, weight=1)
        self.frame_pie_sidebar.grid_rowconfigure(0, weight=1)

        self.btn_config = ctk.CTkButton(
            self.frame_pie_sidebar,
            text="Ajustes",
            image=IconosUI.hamburguesa(size=18, color=COLORES.get("texto_blanco", "#F0FDF4")),
            compound="left",
            fg_color="transparent",
            hover_color=COLORES.get("sidebar_hover", "#15251D"),
            text_color=COLORES.get("texto_gris", "#A7C4B5"),
            font=GestorFuentes.fuente_titulo(size=11),
            corner_radius=0,
            command=self.mostrar_configuracion
        )
        self.btn_config.grid(row=0, column=0, sticky="nsew")

        self.btn_logout = ctk.CTkButton(
            self.frame_pie_sidebar,
            text="Salir",
            image=dibujar_icono_logout(size=16, color="#F87171"),
            compound="left",
            fg_color="transparent",
            hover_color=COLORES.get("danger_bg", "#991B1B"),
            text_color="#F87171",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            corner_radius=0,
            command=self.ejecutar_logout
        )
        self.btn_logout.grid(row=0, column=1, sticky="nsew")

        self.botones_menu = [
            self.btn_grupos, self.btn_reservas, self.btn_finanzas,
            self.btn_metas, self.btn_alertas, self.btn_reportes
        ]

        # --- INICIALIZACIÓN DIFERIDA DE VISTAS ---
        self.vista_grupos = None
        self.vista_clientes = None
        self.vista_configuracion = None
        self.vista_finanzas = None
        self.vista_alertas = None
        self.vista_metas = None
        self.vista_reportes = None

        # Interceptor de Autenticación y Sesión Persistente
        if SessionManager.validar_sesion_persistente():
            self._post_autenticacion_exitosa()
        else:
            self.withdraw()
            self.after(100, self._desplegar_modal_login)

    # =========================================================================
    # CONTROL DE BARRA SOBREPUESTA Y SINCRONIZACIÓN DE MENÚ FLOTANTE
    # =========================================================================
    def _forzar_repintado_ventana(self):
        try:
            self.update_idletasks()
            if sys.platform.startswith("win"):
                import ctypes
                ctypes.windll.user32.RedrawWindow(
                    self.winfo_id(), None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100
                )
        except Exception:
            pass

    def abrir_sidebar_emergente(self):
        if self.sidebar_abierto or self._animando_sidebar:
            return
        self._animando_sidebar = True
        self.backdrop_emergente.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.backdrop_emergente.lift()
        self.frame_lateral.place(x=0, y=0, relheight=1.0)
        self.frame_lateral.lift()
        self.sidebar_abierto = True
        self._animando_sidebar = False
        self._forzar_repintado_ventana()

    def cerrar_sidebar_emergente(self):
        if not self.sidebar_abierto or self._animando_sidebar:
            return
        self._animando_sidebar = True
        self.frame_lateral.place(x=-self.ancho_sidebar, y=0, relheight=1.0)
        self.backdrop_emergente.place_forget()
        self.sidebar_abierto = False
        self._animando_sidebar = False
        self._forzar_repintado_ventana()

    def alternar_modo_detalle(self, en_detalle: bool):
        """Oculta o muestra el botón de menú flotante al entrar o salir de paneles."""
        if hasattr(self, 'btn_abrir_menu') and self.btn_abrir_menu:
            if en_detalle:
                self.cerrar_sidebar_emergente()
                try:
                    self.btn_abrir_menu.place_forget()
                except Exception:
                    pass
            else:
                try:
                    self.btn_abrir_menu.place(x=14, y=9)
                    self.btn_abrir_menu.lift()
                except Exception:
                    pass

    def _sincronizar_boton_menu(self, vista):
        """Consulta si la vista activa tiene un panel detalle abierto y sincroniza ☰ MENÚ."""
        en_detalle = False
        if vista is not None:
            if hasattr(vista, "tiene_panel_abierto"):
                try:
                    en_detalle = bool(vista.tiene_panel_abierto())
                except Exception:
                    en_detalle = bool(getattr(vista, "_en_panel_detalle", False))
            else:
                en_detalle = bool(getattr(vista, "_en_panel_detalle", False))
        self.alternar_modo_detalle(en_detalle)

    # =========================================================================
    # AUTENTICACIÓN, GESTIÓN DE USUARIOS/CLAVES Y SESIÓN
    # =========================================================================
    def _desplegar_modal_login(self):
        if self.winfo_exists():
            ModalLogin(self, on_login_success=self._post_autenticacion_exitosa)

    def abrir_cambio_password_admin(self):
        if not SessionManager.es_admin():
            return
        self.cerrar_sidebar_emergente()
        ModalCambiarPasswordAdmin(self)

    def _post_autenticacion_exitosa(self):
        self._origen_estado_cuenta = None
        self.deiconify()
        rol_txt = "Admin" if SessionManager.es_admin() else "Asesor"
        self.lbl_sesion_activa.configure(
            text=f"  {SessionManager.nombre_asesor} ({rol_txt})"
        )

        if SessionManager.es_admin():
            self.btn_config.configure(state="normal")
            self.btn_cambiar_pwd.grid(row=9, column=0, padx=10, pady=2, sticky="ew")
            self.iniciar_planificador_respaldos()
        else:
            self.btn_config.configure(state="disabled")
            self.btn_cambiar_pwd.grid_forget()

        for attr in [
            "vista_grupos", "vista_clientes", "vista_configuracion",
            "vista_finanzas", "vista_alertas", "vista_metas", "vista_reportes"
        ]:
            vista_inst = getattr(self, attr, None)
            if vista_inst is not None:
                try:
                    vista_inst.destroy()
                except Exception:
                    pass
                setattr(self, attr, None)

        self.mostrar_grupos()
        self.after(1500, lambda: self.iniciar_precarga_silenciosa() if self.winfo_exists() else None)
        self.after(2000, lambda: self.actualizar_badge_alertas() if self.winfo_exists() else None)
        if getattr(SessionManager, "usando_password_default", False):
            self.after(450, self._mostrar_aviso_password_inicial)

    def _mostrar_aviso_password_inicial(self):
        if not self.winfo_exists():
            return
        from tkinter import messagebox
        SessionManager.usando_password_default = False
        if SessionManager.es_admin():
            cambiar = messagebox.askyesno(
                "⚠️ Seguridad — Contraseña Predeterminada",
                "Has iniciado sesión con la contraseña predeterminada de OpenTrip ERP.\n\n"
                "Por seguridad, te recomendamos cambiar las contraseñas iniciales "
                "('adminroot', 'asesor_1', 'asesor_2') ahora mismo.\n\n"
                "¿Deseas abrir la ventana para cambiar contraseñas?",
                parent=self,
            )
            if cambiar:
                self.abrir_cambio_password_admin()
        else:
            messagebox.showwarning(
                "⚠️ Seguridad — Contraseña Predeterminada",
                "Has iniciado sesión con la contraseña predeterminada.\n\n"
                "Por seguridad, solicita al Administrador cambiar tu contraseña inicial.",
                parent=self,
            )

    def ejecutar_logout(self):
        self._nav_seq += 1
        if self._nav_after_id is not None:
            try:
                self.after_cancel(self._nav_after_id)
            except Exception:
                pass
            self._nav_after_id = None
        self._origen_estado_cuenta = None
        self.cerrar_sidebar_emergente()
        SessionManager.cerrar_sesion()
        self.ocultar_todos()
        self.withdraw()
        self._desplegar_modal_login()

    def _crear_boton_menu(self, texto, comando, fila, color_texto=COLORES.get("texto_blanco", "#ffffff")):
        def _comando_compuesto():
            comando()
            self.cerrar_sidebar_emergente()

        btn = ctk.CTkButton(
            self.frame_lateral,
            text=f"  {texto}",
            height=38,
            corner_radius=6,
            anchor="w",
            fg_color="transparent",
            hover_color=COLORES.get("sidebar_hover", "#15251D"),
            text_color=color_texto,
            font=self.fuente_menu_normal,
            command=_comando_compuesto
        )
        btn.grid(row=fila, column=0, padx=10, pady=2, sticky="ew")
        return btn

    def resaltar_boton(self, boton_activo):
        for btn in self.botones_menu:
            es_alerta = (btn == self.btn_alertas)
            btn.configure(
                fg_color="transparent",
                font=self.fuente_menu_normal,
                text_color=COLORES.get("alerta_mostaza", "#EAB308") if es_alerta else COLORES.get("texto_gris", "#A7C4B5")
            )

        if boton_activo and boton_activo in self.botones_menu:
            es_alerta = (boton_activo == self.btn_alertas)
            boton_activo.configure(
                fg_color=COLORES.get("sidebar_activo", "#059669"),
                font=self.fuente_menu_activa,
                text_color=COLORES.get("flecha_amarilla", "#FACC15") if es_alerta else COLORES.get("texto_blanco", "#F0FDF4")
            )

    def actualizar_badge_menu(self, total):
        if hasattr(self, 'btn_alertas') and self.btn_alertas and self.btn_alertas.winfo_exists():
            texto = f"  Alertas ({total})" if total > 0 else "  Alertas"
            try:
                self.btn_alertas.configure(
                    text=texto,
                    text_color=COLORES.get("alerta_mostaza", "#FFB95F")
                )
            except Exception:
                pass

    def actualizar_badge_alertas(self):
        def _proceso_conteo():
            try:
                total = VistaAlertas.consultar_conteo_urgentes_global()
                if self.winfo_exists():
                    self.after(0, lambda: self.actualizar_badge_menu(total) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error actualizando badge de alertas: {e}")

        threading.Thread(target=_proceso_conteo, daemon=True).start()

    def iniciar_conteo_alarmas(self):
        self.actualizar_badge_alertas()

    # ==========================================
    # NAVEGACIÓN DENTRO DEL CONTENEDOR CENTRAL
    # ==========================================
    def ocultar_todos(self):
        for vista in [
            self.vista_grupos, self.vista_clientes, self.vista_configuracion,
            self.vista_finanzas, self.vista_alertas, self.vista_reportes, self.vista_metas
        ]:
            if vista:
                vista.grid_forget()

    def _activar_y_estilizar(self, vista):
        """Solo para vistas heredadas sin tema oscuro propio (VistaConfiguracion y VistaReportes)."""
        vista.grid(row=0, column=0, sticky="nsew")
        aplicar_tema_jaratrip(vista)

    def _activar_sin_tema(self, vista):
        """Para vistas construidas nativamente con TEMA_ERP oscuro."""
        vista.grid(row=0, column=0, sticky="nsew")

    def _iniciar_turno_navegacion(self, vista, limpiar_origen=True) -> int:
        """Incrementa secuencia de navegación y cancela debounces previos."""
        if limpiar_origen:
            self._origen_estado_cuenta = None
        self._nav_seq += 1
        if self._nav_after_id is not None:
            try:
                self.after_cancel(self._nav_after_id)
            except Exception:
                pass
            self._nav_after_id = None
        if vista is not None:
            vista._nav_seq_esperado = self._nav_seq
        return self._nav_seq

    def _programar_carga_red(self, seq_turno: int, vista, fn_carga):
        """
        El cambio visual (.grid) ocurre en 0 ms; la carga de red se dispara tras 120 ms
        para descartar clics intermedios si el usuario cambia rápido de pestaña.
        """
        def _disparar():
            self._nav_after_id = None
            if not self.winfo_exists() or self._nav_seq != seq_turno:
                return
            if vista is not None:
                vista._nav_seq_esperado = seq_turno
            try:
                sig = inspect.signature(fn_carga)
                if "nav_seq" in sig.parameters:
                    fn_carga(nav_seq=seq_turno)
                else:
                    fn_carga()
            except Exception:
                fn_carga()

        self._nav_after_id = self.after(120, _disparar)

    def mostrar_grupos(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_grupos)
        if self.vista_grupos is None:
            self.vista_grupos = VistaGrupos(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_grupos, limpiar_origen=True)
        self._activar_sin_tema(self.vista_grupos)
        self._sincronizar_boton_menu(self.vista_grupos)

        if hasattr(self.vista_grupos, 'cargar_datos_inteligente'):
            self._programar_carga_red(seq, self.vista_grupos, self.vista_grupos.cargar_datos_inteligente)
        elif hasattr(self.vista_grupos, 'volver_a_lista'):
            self._programar_carga_red(seq, self.vista_grupos, self.vista_grupos.volver_a_lista)

    def mostrar_reservas(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_reservas)
        if self.vista_clientes is None:
            self.vista_clientes = VistaClientes(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_clientes, limpiar_origen=True)
        self._activar_sin_tema(self.vista_clientes)
        self._sincronizar_boton_menu(self.vista_clientes)

        if hasattr(self.vista_clientes, 'cargar_datos_inteligente'):
            self._programar_carga_red(seq, self.vista_clientes, self.vista_clientes.cargar_datos_inteligente)
        else:
            self._programar_carga_red(seq, self.vista_clientes, self.vista_clientes.volver_a_lista_clientes)

    def mostrar_finanzas(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_finanzas)
        if self.vista_finanzas is None:
            self.vista_finanzas = VistaFinanzas(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_finanzas, limpiar_origen=True)
        self.vista_finanzas.abrir_vista_global(disparar_carga=False) if "disparar_carga" in inspect.signature(self.vista_finanzas.abrir_vista_global).parameters else None
        self._activar_sin_tema(self.vista_finanzas)
        self._sincronizar_boton_menu(self.vista_finanzas)
        self._programar_carga_red(seq, self.vista_finanzas, self.vista_finanzas.abrir_vista_global)

    def mostrar_metas(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_metas)
        if self.vista_metas is None:
            self.vista_metas = VistaMetas(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_metas, limpiar_origen=True)
        self._activar_sin_tema(self.vista_metas)
        self._sincronizar_boton_menu(self.vista_metas)

        if hasattr(self.vista_metas, 'cargar_datos_inteligente'):
            self._programar_carga_red(seq, self.vista_metas, self.vista_metas.cargar_datos_inteligente)
        elif hasattr(self.vista_metas, 'cargar_datos_y_graficar'):
            self._programar_carga_red(seq, self.vista_metas, self.vista_metas.cargar_datos_y_graficar)

    def mostrar_alertas(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_alertas)
        if self.vista_alertas is None:
            self.vista_alertas = VistaAlertas(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_alertas, limpiar_origen=True)
        self._activar_sin_tema(self.vista_alertas)
        self._sincronizar_boton_menu(self.vista_alertas)

        if hasattr(self.vista_alertas, 'cargar_datos_inteligente'):
            self._programar_carga_red(seq, self.vista_alertas, self.vista_alertas.cargar_datos_inteligente)
        else:
            self._programar_carga_red(seq, self.vista_alertas, self.vista_alertas.cargar_alertas)

    def mostrar_reportes(self):
        self.ocultar_todos()
        self.resaltar_boton(self.btn_reportes)
        if self.vista_reportes is None:
            self.vista_reportes = VistaReportes(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_reportes, limpiar_origen=True)
        self._activar_y_estilizar(self.vista_reportes)
        self._sincronizar_boton_menu(self.vista_reportes)

        if hasattr(self.vista_reportes, 'cargar_datos_inteligente'):
            self._programar_carga_red(seq, self.vista_reportes, self.vista_reportes.cargar_datos_inteligente)

    def mostrar_configuracion(self):
        if not SessionManager.es_admin():
            return
        self.cerrar_sidebar_emergente()
        self.ocultar_todos()
        self.resaltar_boton(None)
        if self.vista_configuracion is None:
            self.vista_configuracion = VistaConfiguracion(self.frame_contenedor_central)
        seq = self._iniciar_turno_navegacion(self.vista_configuracion, limpiar_origen=True)
        self._activar_y_estilizar(self.vista_configuracion)
        self._sincronizar_boton_menu(self.vista_configuracion)

        def _cargar_config():
            if hasattr(self.vista_configuracion, "cargar_datos_inteligente"):
                self.vista_configuracion.cargar_datos_inteligente()
            else:
                self.vista_configuracion.cargar_datos_agencia()
                self.vista_configuracion.refrescar_asesores()

        self._programar_carga_red(seq, self.vista_configuracion, _cargar_config)

    def mostrar_estado_cuenta(self, id_habitacion, origen=None):
        """Abre el estado de cuenta en Finanzas guardando solo el origen primitivo para retorno."""
        if isinstance(origen, dict) and origen.get("vista") in ("clientes", "grupos") and origen.get("id") is not None:
            self._origen_estado_cuenta = {
                "vista": str(origen["vista"]),
                "id": int(origen["id"]) if str(origen["id"]).isdigit() else origen["id"],
            }
        else:
            self._origen_estado_cuenta = None

        self.ocultar_todos()
        self.resaltar_boton(self.btn_finanzas)
        if self.vista_finanzas is None:
            self.vista_finanzas = VistaFinanzas(self.frame_contenedor_central)

        self._iniciar_turno_navegacion(self.vista_finanzas, limpiar_origen=False)
        self._activar_sin_tema(self.vista_finanzas)
        self.vista_finanzas.abrir_estado_cuenta(id_habitacion)

    def volver_desde_estado_cuenta(self):
        """Regresa al panel de origen (Clientes o Grupos) con saldos frescos o a Finanzas global."""
        origen = self._origen_estado_cuenta
        self._origen_estado_cuenta = None

        if not origen:
            self.mostrar_finanzas()
            return

        vista_destino = origen.get("vista")
        id_destino = origen.get("id")

        if vista_destino == "clientes":
            self.ocultar_todos()
            self.resaltar_boton(self.btn_reservas)
            if self.vista_clientes is None:
                self.vista_clientes = VistaClientes(self.frame_contenedor_central)
            self._iniciar_turno_navegacion(self.vista_clientes, limpiar_origen=True)
            self._activar_sin_tema(self.vista_clientes)
            if hasattr(self.vista_clientes, "abrir_panel_cliente_por_id"):
                self.vista_clientes.abrir_panel_cliente_por_id(id_destino, forzar_recarga=True)
            else:
                self.vista_clientes.cargar_datos_inteligente(forzar=True)
            self._sincronizar_boton_menu(self.vista_clientes)

        elif vista_destino == "grupos":
            self.ocultar_todos()
            self.resaltar_boton(self.btn_grupos)
            if self.vista_grupos is None:
                self.vista_grupos = VistaGrupos(self.frame_contenedor_central)
            self._iniciar_turno_navegacion(self.vista_grupos, limpiar_origen=True)
            self._activar_sin_tema(self.vista_grupos)
            if hasattr(self.vista_grupos, "abrir_panel_grupo_por_id"):
                self.vista_grupos.abrir_panel_grupo_por_id(id_destino, forzar_recarga=True)
            else:
                self.vista_grupos.cargar_datos_inteligente(forzar=True)
            self._sincronizar_boton_menu(self.vista_grupos)
        else:
            self.mostrar_finanzas()

    # ==========================================
    # PROCESOS EN SEGUNDO PLANO Y RESPALDOS
    # ==========================================
    def iniciar_precarga_silenciosa(self):
        if not SessionManager.autenticado:
            return

        def _tarea_fondo():
            try:
                from base_datos import supabase

                def _ejecutar_seguro(consulta, max_reintentos=4):
                    ultimo_error = None
                    for intento in range(max_reintentos):
                        try:
                            return consulta.execute()
                        except Exception as e:
                            ultimo_error = e
                            time.sleep(0.5 + (intento * 0.5))
                    raise ultimo_error

                if SessionManager.es_admin():
                    res_cli = _ejecutar_seguro(
                        supabase.table("clientes")
                        .select("id, nombre, telefono, correo, puntos, asesor_asignado")
                        .order("id", desc=True)
                    )
                    if res_cli.data:
                        firma_cli = (len(res_cli.data), res_cli.data[0]['id'])
                        CacheManager.guardar_datos("clientes", res_cli.data, firma_cli)

                    res_pagos = _ejecutar_seguro(
                        supabase.table("pagos")
                        .select("id, folio, cantidad, fecha, usuario_registro")
                        .limit(150)
                        .order("id", desc=True)
                    )
                    if res_pagos.data:
                        firma_pagos = (len(res_pagos.data), res_pagos.data[0]['id'])
                        CacheManager.guardar_datos("finanzas", res_pagos.data, firma_pagos)
                else:
                    asesor_actual = SessionManager.nombre_asesor or ""
                    res_hab = _ejecutar_seguro(
                        supabase.table("habitaciones")
                        .select("id_cliente, id_cliente_responsable")
                        .eq("asesor", asesor_actual)
                    )
                    ids_permitidos = set()
                    for h in (res_hab.data or []):
                        if h.get("id_cliente"):
                            ids_permitidos.add(h["id_cliente"])
                        if h.get("id_cliente_responsable"):
                            ids_permitidos.add(h["id_cliente_responsable"])

                    clientes_map = {}
                    try:
                        res_cli_asig = _ejecutar_seguro(
                            supabase.table("clientes")
                            .select("id, nombre, telefono, correo, puntos, asesor_asignado")
                            .eq("asesor_asignado", asesor_actual)
                        )
                        for c in (res_cli_asig.data or []):
                            clientes_map[c["id"]] = c
                    except Exception:
                        pass

                    ids_faltantes = [cid for cid in ids_permitidos if cid not in clientes_map]
                    if ids_faltantes:
                        res_cli = _ejecutar_seguro(
                            supabase.table("clientes")
                            .select("id, nombre, telefono, correo, puntos, asesor_asignado")
                            .in_("id", ids_faltantes)
                        )
                        for c in (res_cli.data or []):
                            clientes_map[c["id"]] = c

                    clientes_filtrados = sorted(clientes_map.values(), key=lambda x: x["id"], reverse=True)
                    if clientes_filtrados:
                        firma_cli = (len(clientes_filtrados), clientes_filtrados[0]['id'])
                        CacheManager.guardar_datos("clientes", clientes_filtrados, firma_cli)
            except Exception as e:
                print(f"Nota en precarga silenciosa: {e}")

        threading.Thread(target=_tarea_fondo, daemon=True).start()

    def tarea_respaldo_programado(self):
        if not SessionManager.es_admin():
            return

        def _proceso():
            try:
                ruta_respaldo_local = Utilidades.ruta_datos_persistentes("respaldo_mas_reciente.json")
                RespaldosManager.generar_respaldo_local_unico(ruta_respaldo_local)
                exito, _ = RespaldosManager.subir_respaldo()
                if exito:
                    ruta_registro = Utilidades.ruta_datos_persistentes("ultimo_respaldo.txt")
                    hoy_str = datetime.now().strftime("%Y-%m-%d")
                    with open(ruta_registro, "w", encoding="utf-8") as f:
                        f.write(hoy_str)
            except Exception as e:
                print(f"Error en hilo de respaldo: {e}")

        threading.Thread(target=_proceso, daemon=True).start()

    def verificar_respaldo_pendiente(self):
        if not SessionManager.es_admin():
            return

        try:
            ahora = datetime.now()
            dia_semana = ahora.weekday()
            if dia_semana in [0, 1, 2, 3, 4, 5]:
                ruta_registro = Utilidades.ruta_datos_persistentes("ultimo_respaldo.txt")
                ultimo_respaldo = ""
                if os.path.exists(ruta_registro):
                    with open(ruta_registro, "r", encoding="utf-8") as f:
                        ultimo_respaldo = f.read().strip()
                hoy_str = ahora.strftime("%Y-%m-%d")
                hora_limite = ahora.replace(hour=13 if dia_semana == 5 else 18, minute=45, second=0, microsecond=0)
                if ultimo_respaldo != hoy_str and ahora >= hora_limite:
                    self.tarea_respaldo_programado()
        except Exception as e:
            print(f"Error verificando respaldo pendiente: {e}")

    def iniciar_planificador_respaldos(self):
        if not SessionManager.es_admin() or self._planificador_iniciado:
            return
        self._planificador_iniciado = True

        self.verificar_respaldo_pendiente()
        for dia in [
            schedule.every().monday, schedule.every().tuesday,
            schedule.every().wednesday, schedule.every().thursday,
            schedule.every().friday
        ]:
            dia.at("18:45").do(self.tarea_respaldo_programado)
        schedule.every().saturday.at("13:45").do(self.tarea_respaldo_programado)

        def bucle_cron():
            while True:
                if SessionManager.es_admin():
                    schedule.run_pending()
                time.sleep(60)

        threading.Thread(target=bucle_cron, daemon=True).start()

    def cerrar_aplicacion(self):
        if SessionManager.es_admin():
            modal_cierre = ctk.CTkToplevel(self)
            modal_cierre.title("Cerrando OpenTrip ERP")
            modal_cierre.geometry("380x150")
            modal_cierre.attributes("-topmost", True)
            modal_cierre.grab_set()
            modal_cierre.protocol("WM_DELETE_WINDOW", lambda: None)

            lbl = ctk.CTkLabel(
                modal_cierre,
                text="Sincronizando respaldo local...\nCerrando aplicación.",
                font=GestorFuentes.fuente_titulo(size=16, weight="bold")
            )
            lbl.pack(expand=True)

            threading.Thread(target=self._hilo_subir_y_cerrar, daemon=True).start()
        else:
            os._exit(0)

    def _hilo_subir_y_cerrar(self):
        try:
            if SessionManager.es_admin():
                ruta_respaldo_local = Utilidades.ruta_datos_persistentes("respaldo_mas_reciente.json")
                RespaldosManager.generar_respaldo_local_unico(ruta_respaldo_local)
        except Exception as e:
            print(f"Error crítico en el cierre inteligente: {e}")
        os._exit(0)


# ==========================================
# CLASE DE LA PANTALLA DE CARGA (SPLASH)
# ==========================================
class SplashApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        window_width, window_height = 900, 530
        x = (self.winfo_screenwidth() // 2) - (window_width // 2)
        y = (self.winfo_screenheight() // 2) - (window_height // 2)
        self.geometry(f"{window_width}x{window_height}+{x}+{y}")
        self.configure(bg="#080E0B")

        try:
            img_path_png = resource_path(os.path.join("assets", "hero.png"))
            img_path_jpg = resource_path(os.path.join("assets", "hero.jpg"))
            img_path = img_path_png if os.path.exists(img_path_png) else img_path_jpg
            if os.path.exists(img_path):
                pil_img = Image.open(img_path)
                pil_img.thumbnail((880, 480), Image.Resampling.LANCZOS)
                self.bg_image = ImageTk.PhotoImage(pil_img)
                tk.Label(self, image=self.bg_image, bg="#080E0B", bd=0).pack(side="top", fill="both", expand=True)
        except Exception as e:
            print(f"Error cargando imagen en splash: {e}")

        self.canvas_barra = tk.Canvas(self, width=860, height=10, bg="#13241C", highlightthickness=0)
        self.canvas_barra.pack(side="bottom", pady=20)
        self.progreso_rect = self.canvas_barra.create_rectangle(0, 0, 0, 10, fill="#FACC15", width=0)

        threading.Thread(target=self.animar_carga, daemon=True).start()

    def animar_carga(self):
        for i in range(1, 101):
            self.canvas_barra.coords(self.progreso_rect, 0, 0, (i / 100) * 860, 10)
            time.sleep(0.015)
        self.after(200, self.lanzar_main)

    def lanzar_main(self):
        self.destroy()
        app = Aplicacion()
        app.mainloop()


if __name__ == "__main__":
    app = SplashApp()
    app.mainloop()