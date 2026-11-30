# vistas/vista_metas.py
import os
import time
import threading
from datetime import datetime, timedelta
import customtkinter as ctk
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from openpyxl.utils import get_column_letter
import tkinter.messagebox as mb
from tkinter import filedialog

from cache_manager import CacheManager
from base_datos import supabase
from utilidades import Utilidades
from ui_alertas import AlertasUX
from auth_manager import SessionManager
from estilos import COLORES, GestorFuentes, IconosUI

# =============================================================================
# PALETA CROMÁTICA ERP EJECUTIVA (OpenTrip Dark UI - Verde & Amarillo)
# =============================================================================
TEMA_ERP = {
    "topbar_bg": "#0B130F",
    "telemetria_bg": "#0D1712",
    "main_bg": "#080E0B",
    "card_bg": "#101C16",
    "card_border": "#1E3529",
    "header_tabla_bg": "#13241C",
    "fila_hover": "#192F24",
    "input_bg": "#09110D",
    "input_border": "#234232",
    "texto_blanco": "#F0FDF4",
    "texto_gris": "#A7C4B5",
    "texto_muted": "#6B8E7B",
    "verde_exito": "#22C55E",
    "verde_neon": "#10B981",
    "badge_verde_bg": "#064E3B",
    "btn_verde_bg": "#065F46",
    "btn_verde_hover": "#047857",
    "rojo_alerta": "#F87171",
    "badge_rojo_bg": "#451A1A",
    "btn_rojo_bg": "#991B1B",
    "btn_rojo_hover": "#B91C1C",
    "amarillo_aviso": "#FACC15",
    "badge_amarillo_bg": "#422006",
    "azul_info": "#EAB308",
    "btn_azul_bg": "#16A34A",
    "btn_azul_hover": "#15803D",
    "btn_sec_bg": "#182B21",
    "btn_sec_hover": "#233E30",
    "avatar_bg": "#182B21",
}


class VistaMetas(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color=TEMA_ERP["main_bg"])
        self.master_app = master

        sufijo_rol = SessionManager.nombre_asesor if SessionManager.es_asesor() else "admin"
        self.clave_cache = f"metas_cache_{sufijo_rol}"

        self.vista_actual = ctk.StringVar(value="General")
        self.periodo_actual = ctk.StringVar(value="Este Mes")
        self.filtro_asesor_texto = ctk.StringVar(value="")
        self.asesor_seleccionado_focus = None

        # Guardias de idempotencia y secuencia de navegación
        self._cargando = False
        self._ultima_carga_ts = 0.0
        self._nav_seq_esperado = None

        self.canvas_grafica = None
        self.ultimas_habitaciones = []
        self.ultimas_metas = []
        self.asesores_registrados = []
        self._ultimo_dia_actual = 1
        self._ultimos_dias_totales = 30
        self._ultimo_inicio_str = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.construir_ui()
        self.cargar_datos_inteligente()

    def cargar_datos_inteligente(self, forzar: bool = False, nav_seq: int = None):
        self.cargar_datos_y_graficar(forzar=forzar, nav_seq=nav_seq)

    # =========================================================================
    # REGLA CENTRALIZADA DE EXCLUSIÓN DE TRANSPORTE
    # =========================================================================
    @staticmethod
    def _es_reserva_transporte(hab: dict) -> bool:
        if not isinstance(hab, dict):
            return False

        hotel_norm = str(hab.get("hotel") or "").strip().lower()
        tipo_trans_norm = str(hab.get("tipo_transporte") or "").strip()
        trans_norm = str(hab.get("transporte") or "").strip()
        tipo_hab_norm = str(hab.get("tipo_habitacion") or "").strip().lower()
        concepto_norm = str(hab.get("concepto_venta") or "").strip().lower()

        if hotel_norm in ("solo transporte", "transporte"):
            return True
        if not hotel_norm and (bool(tipo_trans_norm) or bool(trans_norm)):
            return True
        if tipo_hab_norm == "n/a - solo transporte":
            return True
        if concepto_norm == "solo transporte":
            return True

        return False

    @staticmethod
    def _calcular_venta_reserva(hab: dict) -> float:
        costo_tot = float(hab.get("saldo_pendiente", 0.0) or 0.0) + float(hab.get("monto_abonado", 0.0) or 0.0)
        if costo_tot <= 0:
            costo_tot = float(hab.get("costo_habitacion", 0.0) or 0.0)
        return costo_tot

    # =========================================================================
    # CONSTRUCCIÓN DE LA INTERFAZ PRINCIPAL
    # =========================================================================
    def construir_ui(self):
        self.contenedor_scroll = ctk.CTkScrollableFrame(
            self,
            corner_radius=0,
            fg_color=TEMA_ERP["main_bg"],
            scrollbar_button_color="#182B21",
            scrollbar_button_hover_color="#1E3529",
        )
        self.contenedor_scroll.grid(row=0, column=0, sticky="nsew")
        self.contenedor_scroll.grid_columnconfigure(0, weight=1)

        # ---------------------------------------------------------------------
        # 1. SUB-HEADER / TOOLBAR CON MARGEN PARA EL BOTÓN MENÚ FLOTANTE (148px)
        # ---------------------------------------------------------------------
        self.sub_header = ctk.CTkFrame(
            self.contenedor_scroll,
            height=62,
            corner_radius=0,
            fg_color=TEMA_ERP["topbar_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.sub_header.pack(fill="x", padx=0, pady=(0, 10))
        self.sub_header.pack_propagate(False)

        self.left_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.left_sub.pack(side="left", padx=(148, 12), pady=10)

        self.lbl_breadcrumb = ctk.CTkLabel(
            self.left_sub,
            text="OPENTRIP ERP   /   CONSOLA COMERCIAL",
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            text_color=TEMA_ERP["texto_muted"],
        )
        self.lbl_breadcrumb.pack(anchor="w")

        self.lbl_titulo = ctk.CTkLabel(
            self.left_sub,
            text="Metas y Rendimiento",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        )
        self.lbl_titulo.pack(anchor="w")

        self.center_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.center_sub.pack(side="left", padx=10, pady=10)

        self.seg_vista = ctk.CTkSegmentedButton(
            self.center_sub,
            variable=self.vista_actual,
            values=["General", "Individuales", "Grupales"],
            selected_color=TEMA_ERP["btn_azul_bg"],
            selected_hover_color=TEMA_ERP["btn_azul_hover"],
            unselected_color=TEMA_ERP["header_tabla_bg"],
            unselected_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            height=34,
            command=lambda e: self.cargar_datos_y_graficar(forzar=True),
        )
        self.seg_vista.pack(side="left", padx=(0, 10))
        self.seg_vista.set("General")

        self.combo_periodo = ctk.CTkOptionMenu(
            self.center_sub,
            variable=self.periodo_actual,
            values=["Este Mes", "Esta Semana", "Este Trimestre", "Histórico Global", "Rango Personalizado"],
            height=34,
            width=140,
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=12),
            command=self.cambio_periodo,
        )
        self.combo_periodo.pack(side="left", padx=(0, 6))

        self.badge_dia_mes = ctk.CTkLabel(
            self.center_sub,
            text="Día -- de --",
            fg_color=TEMA_ERP["header_tabla_bg"],
            text_color=TEMA_ERP["verde_exito"],
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=8,
            pady=3,
        )
        self.badge_dia_mes.pack(side="left")

        self.frame_fechas_custom = ctk.CTkFrame(self.center_sub, fg_color="transparent")
        self.ent_fecha_in = ctk.CTkEntry(
            self.frame_fechas_custom, placeholder_text="Inicio DD/MM/AAAA", width=110, height=32,
            fg_color=TEMA_ERP["input_bg"], border_color=TEMA_ERP["input_border"], text_color=TEMA_ERP["texto_blanco"]
        )
        self.ent_fecha_in.pack(side="left", padx=2)
        self.ent_fecha_fin = ctk.CTkEntry(
            self.frame_fechas_custom, placeholder_text="Fin DD/MM/AAAA", width=110, height=32,
            fg_color=TEMA_ERP["input_bg"], border_color=TEMA_ERP["input_border"], text_color=TEMA_ERP["texto_blanco"]
        )
        self.ent_fecha_fin.pack(side="left", padx=2)
        self.btn_filtrar = ctk.CTkButton(
            self.frame_fechas_custom, text="✓", width=34, height=32,
            fg_color=TEMA_ERP["btn_azul_bg"], hover_color=TEMA_ERP["btn_azul_hover"],
            command=lambda: self.cargar_datos_y_graficar(forzar=True)
        )
        self.btn_filtrar.pack(side="left", padx=2)

        self.right_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.right_sub.pack(side="right", padx=16, pady=10)

        self.btn_recargar = ctk.CTkButton(
            self.right_sub,
            text="",
            image=IconosUI.refrescar(size=16, color=TEMA_ERP["texto_blanco"]),
            width=38,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            command=lambda: self.cargar_datos_y_graficar(forzar=True),
        )
        self.btn_recargar.pack(side="left", padx=(0, 6))

        self.btn_exportar = ctk.CTkButton(
            self.right_sub,
            text="Exportar Informe",
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self.exportar_reporte_ventas,
        )
        self.btn_exportar.pack(side="left", padx=(0, 6))

        self.btn_gestionar_meta = ctk.CTkButton(
            self.right_sub,
            text="Ajustar Metas",
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_verde_bg"],
            hover_color=TEMA_ERP["btn_verde_hover"],
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self.modal_gestionar_metas,
        )
        self.btn_gestionar_meta.pack(side="left")

        # ---------------------------------------------------------------------
        # 2. TARJETAS KPI EJECUTIVAS SUPERIORES (4 COLUMNAS)
        # ---------------------------------------------------------------------
        self.frame_kpis = ctk.CTkFrame(self.contenedor_scroll, fg_color="transparent")
        self.frame_kpis.pack(fill="x", padx=20, pady=(0, 14))
        self.frame_kpis.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="kpis_metas")

        self.kpi_facturado = self._crear_tarjeta_kpi(self.frame_kpis, col=0, titulo="TOTAL FACTURADO", badge_txt="Hospedaje", badge_tipo="verde")
        self.kpi_meta = self._crear_tarjeta_kpi(self.frame_kpis, col=1, titulo="META GLOBAL DEL PERIODO", badge_txt="Cuota", badge_tipo="azul")
        self.kpi_pacing = self._crear_tarjeta_kpi(self.frame_kpis, col=2, titulo="RITMO DE AVANCE (PACING)", badge_txt="En ritmo", badge_tipo="verde")
        self.kpi_ticket = self._crear_tarjeta_kpi(self.frame_kpis, col=3, titulo="TICKET PROMEDIO & CIERRES", badge_txt="Deals", badge_tipo="amarillo")

        # ---------------------------------------------------------------------
        # 3. SECCIÓN MEDIA: RUN-RATE A CIERRE + CUOTAS REALES Y ALERTAS
        # ---------------------------------------------------------------------
        self.frame_seccion_media = ctk.CTkFrame(self.contenedor_scroll, fg_color="transparent")
        self.frame_seccion_media.pack(fill="x", padx=20, pady=(0, 16))
        self.frame_seccion_media.grid_columnconfigure(0, weight=62, uniform="mid_cols")
        self.frame_seccion_media.grid_columnconfigure(1, weight=38, uniform="mid_cols")

        self.card_grafica = ctk.CTkFrame(
            self.frame_seccion_media,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=10,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.card_grafica.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        top_graf = ctk.CTkFrame(self.card_grafica, fg_color="transparent")
        top_graf.pack(fill="x", padx=18, pady=(14, 6))

        tit_box = ctk.CTkFrame(top_graf, fg_color="transparent")
        tit_box.pack(side="left")

        self.lbl_titulo_grafica = ctk.CTkLabel(
            tit_box,
            text="Proyección Run-Rate a Cierre de Periodo",
            font=GestorFuentes.fuente_titulo(size=15, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        )
        self.lbl_titulo_grafica.pack(anchor="w")

        self.lbl_sub_grafica = ctk.CTkLabel(
            tit_box,
            text="Ventas reales de hospedaje/paquetes extrapoladas a fin de periodo",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["texto_muted"],
        )
        self.lbl_sub_grafica.pack(anchor="w")

        ley_box = ctk.CTkFrame(top_graf, fg_color="transparent")
        ley_box.pack(side="right")

        self._crear_chip_leyenda(ley_box, "● Real Acumulado", TEMA_ERP["verde_exito"])
        self._crear_chip_leyenda(ley_box, "● Meta Lineal", TEMA_ERP["azul_info"])
        self._crear_chip_leyenda(ley_box, "● Forecast", TEMA_ERP["amarillo_aviso"])

        self.banner_proyeccion = ctk.CTkFrame(
            self.card_grafica,
            fg_color="#101C16",
            corner_radius=6,
            border_width=1,
            border_color="#1E3529",
        )
        self.banner_proyeccion.pack(fill="x", padx=18, pady=(4, 8))

        self.lbl_banner_proy = ctk.CTkLabel(
            self.banner_proyeccion,
            text="✨ Proyección Calculada: $0.00 MXN (+0.0% sobre cuota)",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["verde_exito"],
        )
        self.lbl_banner_proy.pack(padx=12, pady=6, anchor="w")

        self.frame_canvas_plot = ctk.CTkFrame(self.card_grafica, fg_color=TEMA_ERP["card_bg"], corner_radius=0)
        self.frame_canvas_plot.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        self.frame_mini_kpis = ctk.CTkFrame(self.card_grafica, fg_color="#09110D", corner_radius=8)
        self.frame_mini_kpis.pack(fill="x", padx=16, pady=(0, 14))
        self.frame_mini_kpis.grid_columnconfigure((0, 1, 2), weight=1)

        self.lbl_vel_diaria = self._crear_mini_kpi(self.frame_mini_kpis, col=0, titulo="VELOCIDAD DIARIA", val="$0 / día")
        self.lbl_run_rate_req = self._crear_mini_kpi(self.frame_mini_kpis, col=1, titulo="RUN-RATE REQUERIDO", val="$0 / día")
        self.lbl_prob_cumpl = self._crear_mini_kpi(self.frame_mini_kpis, col=2, titulo="PROBABILIDAD CUMPLIMIENTO", val="0.0% (Media)")

        self.columna_derecha = ctk.CTkFrame(self.frame_seccion_media, fg_color="transparent")
        self.columna_derecha.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self.columna_derecha.grid_rowconfigure((0, 1), weight=1)
        self.columna_derecha.grid_columnconfigure(0, weight=1)

        self.card_segmentos = ctk.CTkFrame(
            self.columna_derecha,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=10,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.card_segmentos.grid(row=0, column=0, sticky="nsew", pady=(0, 10))

        top_seg = ctk.CTkFrame(self.card_segmentos, fg_color="transparent")
        top_seg.pack(fill="x", padx=16, pady=(12, 6))

        ctk.CTkLabel(
            top_seg,
            text="Cuotas Reales por Línea de Negocio",
            font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(side="left")

        self.lbl_badge_asesores_seg = ctk.CTkLabel(
            top_seg,
            text="EQUIPO ASIGNADO",
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            text_color=TEMA_ERP["texto_muted"],
        )
        self.lbl_badge_asesores_seg.pack(side="right")

        self.box_barras_segmentos = ctk.CTkFrame(self.card_segmentos, fg_color="transparent")
        self.box_barras_segmentos.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        self.card_alertas = ctk.CTkFrame(
            self.columna_derecha,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=10,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.card_alertas.grid(row=1, column=0, sticky="nsew")

        top_al = ctk.CTkFrame(self.card_alertas, fg_color="transparent")
        top_al.pack(fill="x", padx=16, pady=(12, 6))

        ctk.CTkLabel(
            top_al,
            text="ALERTAS DE PIPELINE EN TIEMPO REAL",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["texto_muted"],
        ).pack(side="left")

        self.box_items_alertas = ctk.CTkFrame(self.card_alertas, fg_color="transparent")
        self.box_items_alertas.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        # ---------------------------------------------------------------------
        # 4. DATA GRID INFERIOR: RENDIMIENTO POR ASESOR COMERCIAL
        # ---------------------------------------------------------------------
        self.card_tabla = ctk.CTkFrame(
            self.contenedor_scroll,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=10,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.card_tabla.pack(fill="x", padx=20, pady=(0, 20))

        self.top_tabla = ctk.CTkFrame(self.card_tabla, fg_color="transparent")
        self.top_tabla.pack(fill="x", padx=18, pady=(14, 8))

        left_tbl = ctk.CTkFrame(self.top_tabla, fg_color="transparent")
        left_tbl.pack(side="left")

        ctk.CTkLabel(
            left_tbl,
            text="Rendimiento por Asesor Comercial",
            font=GestorFuentes.fuente_titulo(size=16, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(side="left", padx=(0, 8))

        self.lbl_badge_activos = ctk.CTkLabel(
            left_tbl,
            text="0 Activos",
            fg_color=TEMA_ERP["header_tabla_bg"],
            text_color=TEMA_ERP["azul_info"],
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=8,
            pady=2,
        )
        self.lbl_badge_activos.pack(side="left", padx=(0, 8))

        self.btn_limpiar_focus_asesor = ctk.CTkButton(
            left_tbl,
            text="✕ Ver toda la agencia",
            height=26,
            corner_radius=6,
            fg_color=TEMA_ERP["badge_amarillo_bg"],
            hover_color="#78350F",
            border_width=1,
            border_color=TEMA_ERP["amarillo_aviso"],
            text_color=TEMA_ERP["amarillo_aviso"],
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            command=self._limpiar_filtro_asesor_focus,
        )

        search_box = ctk.CTkFrame(
            self.top_tabla,
            width=240,
            height=34,
            corner_radius=6,
            fg_color=TEMA_ERP["input_bg"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
        )
        search_box.pack(side="right")
        search_box.pack_propagate(False)

        ctk.CTkLabel(search_box, text="", image=IconosUI.lupa(size=14, color=TEMA_ERP["texto_muted"]), width=20).pack(side="left", padx=(8, 2))
        self.ent_buscar_asesor = ctk.CTkEntry(
            search_box,
            placeholder_text="Buscar asesor...",
            placeholder_text_color=TEMA_ERP["texto_muted"],
            height=30,
            corner_radius=0,
            fg_color="transparent",
            border_width=0,
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_buscar_asesor.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.ent_buscar_asesor.bind("<KeyRelease>", lambda e: self._renderizar_tabla_asesores())

        self.ticker_frame = ctk.CTkFrame(self.card_tabla, fg_color="#09110D", height=28, corner_radius=0)
        self.ticker_frame.pack(fill="x", padx=0, pady=(0, 6))
        self.ticker_frame.pack_propagate(False)

        self.lbl_ticker = ctk.CTkLabel(
            self.ticker_frame,
            text="⚡ Métricas calculadas sobre Hospedaje y Paquetes (excluye Solo Transporte)  |  Haz clic en un asesor para filtrar su Run-Rate",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["texto_muted"],
        )
        self.lbl_ticker.pack(side="left", padx=18)

        self.header_grid_tabla = ctk.CTkFrame(
            self.card_tabla,
            height=38,
            corner_radius=0,
            fg_color=TEMA_ERP["header_tabla_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.header_grid_tabla.pack(fill="x", padx=14, pady=0)
        self.header_grid_tabla.pack_propagate(False)
        self._configurar_columnas_asesores(self.header_grid_tabla)

        columnas = [
            ("ASESOR", "w", (8, 0)),
            ("AVANCE INDIVIDUAL", "center", (0, 0)),
            ("AVANCE GRUPAL", "center", (0, 0)),
            ("CUMPLIMIENTO", "center", (0, 0)),
            ("HABS / DEALS", "center", (0, 0)),
            ("COBRANZA / COMISIÓN", "center", (0, 0)),
            ("ACCIONES", "center", (0, 0)),
        ]
        for idx, (nom_col, ancla, pad_x) in enumerate(columnas):
            ctk.CTkLabel(
                self.header_grid_tabla,
                text=nom_col,
                anchor=ancla,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=idx, sticky="ew", padx=pad_x)

        self.scroll_filas_asesores = ctk.CTkFrame(self.card_tabla, fg_color="transparent")
        self.scroll_filas_asesores.pack(fill="x", padx=14, pady=(2, 12))

    # =========================================================================
    # HELPERS DE COMPONENTES VISUALES
    # =========================================================================
    def _crear_tarjeta_kpi(self, parent, col, titulo, badge_txt, badge_tipo="verde"):
        card = ctk.CTkFrame(
            parent,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=10,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
            height=110,
        )
        card.grid(row=0, column=col, padx=4 if col not in (0, 3) else 0, sticky="nsew")
        card.grid_propagate(False)

        top_f = ctk.CTkFrame(card, fg_color="transparent")
        top_f.pack(fill="x", padx=14, pady=(10, 2))

        lbl_tit = ctk.CTkLabel(
            top_f,
            text=titulo,
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            text_color=TEMA_ERP["texto_muted"],
        )
        lbl_tit.pack(side="left")

        colores_badge = {
            "verde": (TEMA_ERP["badge_verde_bg"], TEMA_ERP["verde_exito"]),
            "azul": (TEMA_ERP["header_tabla_bg"], TEMA_ERP["azul_info"]),
            "amarillo": (TEMA_ERP["badge_amarillo_bg"], TEMA_ERP["amarillo_aviso"]),
            "rojo": (TEMA_ERP["badge_rojo_bg"], TEMA_ERP["rojo_alerta"]),
        }
        bg_b, fg_b = colores_badge.get(badge_tipo, colores_badge["verde"])

        badge = ctk.CTkLabel(
            top_f,
            text=badge_txt,
            fg_color=bg_b,
            text_color=fg_b,
            corner_radius=4,
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            padx=6,
            pady=1,
        )
        badge.pack(side="right")

        lbl_val = ctk.CTkLabel(
            card,
            text="$0.00",
            font=GestorFuentes.fuente_texto(size=20, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        )
        lbl_val.pack(anchor="w", padx=14)

        lbl_sub = ctk.CTkLabel(
            card,
            text="—",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["texto_muted"],
        )
        lbl_sub.pack(anchor="w", padx=14, pady=(0, 6))

        return {"card": card, "badge": badge, "val": lbl_val, "sub": lbl_sub}

    def _crear_chip_leyenda(self, parent, texto, color):
        ctk.CTkLabel(
            parent,
            text=texto,
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            text_color=color,
            padx=6,
        ).pack(side="left")

    def _crear_mini_kpi(self, parent, col, titulo, val):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=col, padx=8, pady=8, sticky="ew")

        ctk.CTkLabel(
            box,
            text=titulo,
            font=GestorFuentes.fuente_titulo(size=9, weight="bold"),
            text_color=TEMA_ERP["texto_muted"],
        ).pack()

        lbl_val = ctk.CTkLabel(
            box,
            text=val,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        )
        lbl_val.pack()
        return lbl_val

    def _configurar_columnas_asesores(self, contenedor):
        contenedor.grid_rowconfigure(0, weight=1)
        pesos = [21, 16, 16, 15, 10, 15, 7]
        min_w = [150, 120, 120, 115, 85, 120, 75]
        for idx, (peso, mw) in enumerate(zip(pesos, min_w)):
            contenedor.grid_columnconfigure(idx, weight=peso, uniform="col_asesores_meta", minsize=mw)

    def _ir_a_finanzas(self):
        if hasattr(self.master_app, "mostrar_finanzas"):
            self.master_app.mostrar_finanzas()

    def _seleccionar_asesor_focus(self, nom_asesor: str):
        if self.asesor_seleccionado_focus and self.asesor_seleccionado_focus.lower() == nom_asesor.lower():
            self.asesor_seleccionado_focus = None
        else:
            self.asesor_seleccionado_focus = nom_asesor
        self._recalcular_con_cache_actual()

    def _limpiar_filtro_asesor_focus(self):
        self.asesor_seleccionado_focus = None
        self._recalcular_con_cache_actual()

    def _recalcular_con_cache_actual(self):
        if not self.winfo_exists():
            return
        self._procesar_datos_en_ui(
            self.ultimas_habitaciones,
            self.ultimas_metas,
            self.asesores_registrados,
            self._ultimo_dia_actual,
            self._ultimos_dias_totales,
            self._ultimo_inicio_str,
        )

    # =========================================================================
    # LÓGICA DE PERIODOS Y TIEMPO
    # =========================================================================
    def cambio_periodo(self, val):
        if val == "Rango Personalizado":
            self.frame_fechas_custom.pack(side="left", padx=4)
        else:
            self.frame_fechas_custom.pack_forget()
            self.cargar_datos_y_graficar(forzar=True)

    def obtener_rango_fechas(self, periodo_str=None):
        hoy = datetime.now()
        periodo = periodo_str or self.periodo_actual.get()

        if periodo == "Histórico Global":
            return "2000-01-01", "2100-01-01", hoy.month, 12

        elif periodo == "Rango Personalizado":
            try:
                inicio = datetime.strptime(self.ent_fecha_in.get().strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
                fin = datetime.strptime(self.ent_fecha_fin.get().strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
                dias_tot = max(1, (datetime.strptime(fin, "%Y-%m-%d") - datetime.strptime(inicio, "%Y-%m-%d")).days + 1)
                dias_pas = max(1, min(dias_tot, (hoy.date() - datetime.strptime(inicio, "%Y-%m-%d").date()).days + 1))
                return inicio, fin, dias_pas, dias_tot
            except ValueError:
                inicio = hoy.replace(day=1).strftime("%Y-%m-%d")
                fin = hoy.strftime("%Y-%m-%d")
                return inicio, fin, hoy.day, 30

        elif periodo in ["Esta Semana", "Semanal"]:
            inicio_dt = hoy - timedelta(days=hoy.weekday())
            fin_dt = inicio_dt + timedelta(days=6)
            dia_actual = hoy.weekday() + 1
            return inicio_dt.strftime("%Y-%m-%d"), fin_dt.strftime("%Y-%m-%d"), dia_actual, 7

        elif periodo in ["Este Trimestre", "Trimestral"]:
            trimestre = (hoy.month - 1) // 3 + 1
            mes_inicio = 3 * trimestre - 2
            inicio_dt = hoy.replace(month=mes_inicio, day=1)
            next_month = inicio_dt.replace(month=mes_inicio + 2, day=28) + timedelta(days=4)
            fin_dt = next_month - timedelta(days=next_month.day)
            dias_totales = (fin_dt - inicio_dt).days + 1
            dias_pasados = max(1, (hoy.date() - inicio_dt.date()).days + 1)
            return inicio_dt.strftime("%Y-%m-%d"), fin_dt.strftime("%Y-%m-%d"), dias_pasados, dias_totales

        else:  # "Este Mes", "Mensual"
            inicio_dt = hoy.replace(day=1)
            next_month = inicio_dt.replace(day=28) + timedelta(days=4)
            fin_dt = next_month - timedelta(days=next_month.day)
            return inicio_dt.strftime("%Y-%m-%d"), fin_dt.strftime("%Y-%m-%d"), hoy.day, fin_dt.day

    # =========================================================================
    # CARGA ASÍNCRONA DE DATOS CON GUARDIA DE IDEMPOTENCIA Y FALLBACK DE ESQUEMA
    # =========================================================================
    def cargar_datos_y_graficar(self, forzar: bool = False, nav_seq: int = None):
        ahora = time.monotonic()
        if not forzar:
            if self._cargando or (ahora - self._ultima_carga_ts) < 0.5:
                return

        self._cargando = True
        self._ultima_carga_ts = ahora
        seq_local = nav_seq if nav_seq is not None else self._nav_seq_esperado

        inicio, fin, dia_actual, dias_totales = self.obtener_rango_fechas()
        if self.periodo_actual.get() == "Histórico Global":
            self.badge_dia_mes.configure(text=f"Mes {dia_actual} de 12")
        else:
            self.badge_dia_mes.configure(text=f"Día {dia_actual} de {dias_totales}")

        def _consultar_habitaciones_seguro():
            cols_extendidas = (
                "id, asesor, costo_habitacion, saldo_pendiente, monto_abonado, "
                "id_grupo, fecha_reserva, hotel, destino, tipo_habitacion, "
                "concepto_venta, transporte, tipo_transporte, monto_comision"
            )
            cols_base = (
                "id, asesor, costo_habitacion, saldo_pendiente, monto_abonado, "
                "id_grupo, fecha_reserva, hotel, destino, tipo_habitacion, tipo_transporte"
            )

            def _ejecutar_select(cols: str):
                q = (
                    supabase.table("habitaciones")
                    .select(cols)
                    .gte("fecha_reserva", inicio)
                    .lte("fecha_reserva", fin)
                )
                if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                    q = q.eq("asesor", SessionManager.nombre_asesor)
                return q.execute()

            try:
                return _ejecutar_select(cols_extendidas).data or []
            except Exception as ex_col:
                err_txt = str(ex_col).lower()
                if "42703" in err_txt or "does not exist" in err_txt or "could not find" in err_txt:
                    return _ejecutar_select(cols_base).data or []
                raise

        def _tarea_fondo():
            try:
                habitaciones = _consultar_habitaciones_seguro()

                res_m = (
                    supabase.table("metas_asesores")
                    .select("*")
                    .gte("fecha_fin", inicio)
                    .lte("fecha_inicio", fin)
                    .execute()
                )
                metas = res_m.data or []

                res_a = supabase.table("asesores").select("id, nombre").execute()
                asesores = [a["nombre"].strip() for a in (res_a.data or []) if a.get("nombre")]
                if not asesores:
                    asesores = ["Asesor 1", "Asesor 2"]

                if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                    asesores = [a for a in asesores if a.lower() == SessionManager.nombre_asesor.lower()] or [
                        SessionManager.nombre_asesor
                    ]

                def _aplicar_seguro():
                    self._cargando = False
                    if not self.winfo_exists():
                        return
                    if seq_local is not None and self._nav_seq_esperado is not None and seq_local != self._nav_seq_esperado:
                        return
                    self._procesar_datos_en_ui(habitaciones, metas, asesores, dia_actual, dias_totales, inicio)

                if self.winfo_exists():
                    self.after(0, _aplicar_seguro)
                else:
                    self._cargando = False
            except Exception as e:
                self._cargando = False
                print(f"Error cargando metas y rendimiento: {e}")

        threading.Thread(target=_tarea_fondo, daemon=True).start()

    def _procesar_datos_en_ui(self, habitaciones, metas, asesores, dia_actual, dias_totales, inicio_str=None):
        if not self.winfo_exists():
            return

        self.ultimas_habitaciones = habitaciones
        self.ultimas_metas = metas
        self.asesores_registrados = asesores
        self._ultimo_dia_actual = dia_actual
        self._ultimos_dias_totales = dias_totales
        self._ultimo_inicio_str = inicio_str

        # Pre-filtrado único: excluir por completo reservas de Solo Transporte
        habitaciones_hospedaje = [h for h in habitaciones if not self._es_reserva_transporte(h)]

        if self.asesor_seleccionado_focus:
            existe_focus = any(a.lower() == self.asesor_seleccionado_focus.lower() for a in asesores)
            if not existe_focus:
                self.asesor_seleccionado_focus = None

        if self.asesor_seleccionado_focus:
            self.btn_limpiar_focus_asesor.configure(text=f"✕ Filtro: {self.asesor_seleccionado_focus} (Ver agencia)")
            self.btn_limpiar_focus_asesor.pack(side="left")
            self.lbl_titulo_grafica.configure(text=f"Proyección Run-Rate — {self.asesor_seleccionado_focus}")
        else:
            self.btn_limpiar_focus_asesor.pack_forget()
            self.lbl_titulo_grafica.configure(text="Proyección Run-Rate a Cierre de Periodo")

        if inicio_str:
            try:
                dt_inicio = datetime.strptime(inicio_str, "%Y-%m-%d")
            except Exception:
                dt_inicio = datetime.now().replace(day=1)
        else:
            dt_inicio = datetime.now().replace(day=1)

        vista = self.vista_actual.get()
        focus_lower = self.asesor_seleccionado_focus.lower() if self.asesor_seleccionado_focus else None

        # Métricas separadas por línea de negocio para toda la tabla de asesores
        ventas_ind_asesor = {a: 0.0 for a in asesores}
        ventas_grp_asesor = {a: 0.0 for a in asesores}
        ventas_vista_asesor = {a: 0.0 for a in asesores}
        deals_por_asesor = {a: 0 for a in asesores}
        cobrado_por_asesor = {a: 0.0 for a in asesores}
        comision_por_asesor = {a: 0.0 for a in asesores}

        # Acumuladores superiores (respetan filtro interactivo de asesor si está activo)
        ventas_por_dia = {d: 0.0 for d in range(1, dias_totales + 1)}
        total_superior = 0.0
        total_deals_superior = 0
        vendido_ind_segmento = 0.0
        vendido_grp_segmento = 0.0

        for h in habitaciones_hospedaje:
            es_grupal = bool(h.get("id_grupo"))
            costo_tot = self._calcular_venta_reserva(h)
            abonado_h = float(h.get("monto_abonado", 0.0) or 0.0)
            comision_h = float(h.get("monto_comision", 0.0) or 0.0)

            asesor_nom = h.get("asesor") or "Sin Asignar"
            asesor_match = next((a for a in asesores if a.lower() == asesor_nom.lower()), asesor_nom)
            coincide_focus = (focus_lower is None) or (asesor_match.lower() == focus_lower)

            # Acumulación por línea de negocio (sin importar el selector General/Ind/Grp para desglose en tabla y barras)
            if es_grupal:
                ventas_grp_asesor[asesor_match] = ventas_grp_asesor.get(asesor_match, 0.0) + costo_tot
                if coincide_focus:
                    vendido_grp_segmento += costo_tot
            else:
                ventas_ind_asesor[asesor_match] = ventas_ind_asesor.get(asesor_match, 0.0) + costo_tot
                if coincide_focus:
                    vendido_ind_segmento += costo_tot

            # Aplicar filtro de pestaña activa (General / Individuales / Grupales)
            if vista == "Individuales" and es_grupal:
                continue
            if vista == "Grupales" and not es_grupal:
                continue

            ventas_vista_asesor[asesor_match] = ventas_vista_asesor.get(asesor_match, 0.0) + costo_tot
            deals_por_asesor[asesor_match] = deals_por_asesor.get(asesor_match, 0) + 1
            cobrado_por_asesor[asesor_match] = cobrado_por_asesor.get(asesor_match, 0.0) + abonado_h
            comision_por_asesor[asesor_match] = comision_por_asesor.get(asesor_match, 0.0) + max(0.0, comision_h)

            if coincide_focus:
                total_superior += costo_tot
                total_deals_superior += 1

                f_res = h.get("fecha_reserva") or ""
                if f_res:
                    try:
                        dt_r = datetime.strptime(f_res[:10], "%Y-%m-%d")
                        if self.periodo_actual.get() == "Histórico Global":
                            dia_num = dt_r.month
                        elif self.periodo_actual.get() in ["Este Mes", "Mensual"]:
                            dia_num = dt_r.day
                        else:
                            dia_num = (dt_r.date() - dt_inicio.date()).days + 1

                        if dia_num in ventas_por_dia:
                            ventas_por_dia[dia_num] += costo_tot
                    except Exception:
                        pass

        # Procesar cuotas reales desde metas_asesores
        meta_global_vista = 0.0
        meta_global_ind = 0.0
        meta_global_grp = 0.0

        metas_vista_dict = {a: 0.0 for a in asesores}
        metas_ind_dict = {a: 0.0 for a in asesores}
        metas_grp_dict = {a: 0.0 for a in asesores}

        for m in metas:
            m_ind = float(m.get("meta_individual", 0.0) or 0.0)
            m_grp = float(m.get("meta_grupal", 0.0) or 0.0)
            m_gen = float(m.get("meta_general", 0.0) or 0.0)
            if m_gen <= 0.0 and (m_ind > 0.0 or m_grp > 0.0):
                m_gen = m_ind + m_grp

            if vista == "General":
                m_val_vista = m_gen
            elif vista == "Individuales":
                m_val_vista = m_ind
            else:
                m_val_vista = m_grp

            nom_m = (m.get("nombre_asesor") or "").strip()
            if nom_m == "Global":
                meta_global_vista = m_val_vista
                meta_global_ind = m_ind
                meta_global_grp = m_grp
            else:
                asesor_m_match = next((a for a in asesores if a.lower() == nom_m.lower()), None)
                if asesor_m_match is not None:
                    metas_vista_dict[asesor_m_match] = m_val_vista
                    metas_ind_dict[asesor_m_match] = m_ind
                    metas_grp_dict[asesor_m_match] = m_grp

        suma_metas_vista = sum(metas_vista_dict.values())
        suma_metas_ind = sum(metas_ind_dict.values())
        suma_metas_grp = sum(metas_grp_dict.values())

        if (meta_global_vista <= 0.0 and suma_metas_vista > 0.0) or SessionManager.es_asesor():
            meta_global_vista = suma_metas_vista
        if (meta_global_ind <= 0.0 and suma_metas_ind > 0.0) or SessionManager.es_asesor():
            meta_global_ind = suma_metas_ind
        if (meta_global_grp <= 0.0 and suma_metas_grp > 0.0) or SessionManager.es_asesor():
            meta_global_grp = suma_metas_grp

        # Si hay un asesor seleccionado en foco, ajustar meta superior y cuotas de segmentos a ese asesor
        if self.asesor_seleccionado_focus:
            asesor_key = next((a for a in asesores if a.lower() == focus_lower), self.asesor_seleccionado_focus)
            meta_superior = metas_vista_dict.get(asesor_key, 0.0)
            meta_seg_ind = metas_ind_dict.get(asesor_key, 0.0)
            meta_seg_grp = metas_grp_dict.get(asesor_key, 0.0)
        else:
            meta_superior = meta_global_vista
            meta_seg_ind = meta_global_ind
            meta_seg_grp = meta_global_grp

        self._actualizar_kpis_ui(total_superior, meta_superior, total_deals_superior, dia_actual, dias_totales)
        self._dibujar_grafica_runrate(ventas_por_dia, total_superior, meta_superior, dia_actual, dias_totales)
        self._actualizar_segmentos_ui(vendido_ind_segmento, meta_seg_ind, vendido_grp_segmento, meta_seg_grp)
        self._actualizar_alertas_ui(ventas_vista_asesor, metas_vista_dict, habitaciones_hospedaje)
        self._renderizar_tabla_asesores(
            ventas_vista=ventas_vista_asesor,
            metas_vista=metas_vista_dict,
            ventas_ind=ventas_ind_asesor,
            metas_ind=metas_ind_dict,
            ventas_grp=ventas_grp_asesor,
            metas_grp=metas_grp_dict,
            deals=deals_por_asesor,
            cobrado=cobrado_por_asesor,
            comisiones=comision_por_asesor,
        )

    # =========================================================================
    # ACTUALIZACIÓN DE KPIS SUPERIORES
    # =========================================================================
    def _actualizar_kpis_ui(self, total_vendido, meta_global, total_deals, dia_actual, dias_totales):
        etiqueta_scope = self.asesor_seleccionado_focus if self.asesor_seleccionado_focus else self.vista_actual.get()
        self.kpi_facturado["val"].configure(text=f"${total_vendido:,.2f}")
        self.kpi_facturado["sub"].configure(text=f"Hospedaje y paquetes ({etiqueta_scope})")

        gap = max(0.0, meta_global - total_vendido)
        self.kpi_meta["val"].configure(text=f"${meta_global:,.2f}" if meta_global > 0 else "Sin Meta Asignada")
        self.kpi_meta["sub"].configure(text=f"Gap restante: ${gap:,.2f}" if meta_global > 0 else "Configura cuota en Ajustar Metas")

        pct_tiempo = (dia_actual / max(1, dias_totales)) * 100.0
        unidad_tiempo = "mes" if self.periodo_actual.get() == "Histórico Global" else "día"
        if meta_global > 0:
            pct_alcanzado = (total_vendido / meta_global) * 100.0
            diferencia_ritmo = pct_alcanzado - pct_tiempo

            if diferencia_ritmo >= 0:
                badge_p = f"Superado (+{diferencia_ritmo:.1f}%)"
                col_badge = (TEMA_ERP["badge_verde_bg"], TEMA_ERP["verde_exito"])
            elif diferencia_ritmo >= -15:
                badge_p = "En ritmo"
                col_badge = (TEMA_ERP["badge_amarillo_bg"], TEMA_ERP["amarillo_aviso"])
            else:
                badge_p = "Bajo ritmo"
                col_badge = (TEMA_ERP["badge_rojo_bg"], TEMA_ERP["rojo_alerta"])

            self.kpi_pacing["badge"].configure(text=badge_p, fg_color=col_badge[0], text_color=col_badge[1])
            self.kpi_pacing["val"].configure(text=f"{pct_alcanzado:.1f}% alcanzado")
            self.kpi_pacing["sub"].configure(text=f"Esperado {unidad_tiempo} {dia_actual}: {pct_tiempo:.1f}%  |  Real: {pct_alcanzado:.1f}%")
        else:
            self.kpi_pacing["badge"].configure(text="Sin cuota", fg_color=TEMA_ERP["header_tabla_bg"], text_color=TEMA_ERP["texto_muted"])
            self.kpi_pacing["val"].configure(text="N/A")
            self.kpi_pacing["sub"].configure(text="Sin cuota establecida para esta vista")

        ticket_prom = (total_vendido / total_deals) if total_deals > 0 else 0.0
        self.kpi_ticket["badge"].configure(text=f"{total_deals} Cierres")
        self.kpi_ticket["val"].configure(text=f"${ticket_prom:,.2f}")
        self.kpi_ticket["sub"].configure(text=f"Promedio por habitación  |  {total_deals} deals")

    # =========================================================================
    # GRÁFICA DE RUN-RATE Y EXTRAPOLACIÓN MATPLOTLIB
    # =========================================================================
    def _dibujar_grafica_runrate(self, ventas_por_dia, total_vendido, meta_global, dia_actual, dias_totales):
        if not self.winfo_exists():
            return

        if self.canvas_grafica:
            try:
                self.canvas_grafica.get_tk_widget().destroy()
            except Exception:
                pass

        plt.style.use("dark_background")
        fig, ax = plt.subplots(figsize=(7.2, 3.2), facecolor=TEMA_ERP["card_bg"], dpi=100)
        ax.set_facecolor(TEMA_ERP["card_bg"])

        dias = list(range(1, dias_totales + 1))
        es_historico = (self.periodo_actual.get() == "Histórico Global")

        acumulado_real = []
        suma = 0.0
        for d in range(1, dia_actual + 1):
            suma += ventas_por_dia.get(d, 0.0)
            acumulado_real.append(suma)

        meta_lineal = [(meta_global / dias_totales) * d for d in dias] if meta_global > 0 else [0] * dias_totales

        velocidad_diaria = total_vendido / max(1, dia_actual)
        proyeccion_final = velocidad_diaria * dias_totales

        dias_forecast = list(range(dia_actual, dias_totales + 1))
        forecast_vals = [total_vendido + velocidad_diaria * (d - dia_actual) for d in dias_forecast]

        dias_hasta_hoy = list(range(1, dia_actual + 1))
        ax.plot(dias_hasta_hoy, acumulado_real, color=TEMA_ERP["verde_neon"], linewidth=2.4, label="Real Acumulado")
        ax.fill_between(dias_hasta_hoy, acumulado_real, color=TEMA_ERP["verde_neon"], alpha=0.15)

        if meta_global > 0:
            ax.plot(dias, meta_lineal, color=TEMA_ERP["azul_info"], linestyle=":", linewidth=1.8, label="Meta Lineal")
            ax.plot(dias_forecast, forecast_vals, color=TEMA_ERP["amarillo_aviso"], linestyle="--", linewidth=1.8, label="Forecast")

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#234232")
        ax.spines["bottom"].set_color("#234232")
        ax.tick_params(colors=TEMA_ERP["texto_muted"], labelsize=8)
        ax.grid(axis="y", linestyle="--", alpha=0.15, color="#284737")

        if es_historico:
            ax.set_xticks(list(range(1, 13)))
            ax.set_xticklabels(["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"])
        else:
            paso_ticks = max(1, dias_totales // 6)
            ticks_x = list(range(1, dias_totales + 1, paso_ticks))
            if dia_actual not in ticks_x:
                ticks_x.append(dia_actual)
                ticks_x.sort()
            ax.set_xticks(ticks_x)
            ax.set_xticklabels([f"D{x} (Hoy)" if x == dia_actual else f"D{x}" for x in ticks_x])

        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda val, pos: f"${val * 1e-3:.0f}k" if val < 1e6 else f"${val * 1e-6:.1f}M"))

        fig.tight_layout()
        self.canvas_grafica = FigureCanvasTkAgg(fig, master=self.frame_canvas_plot)
        self.canvas_grafica.draw()
        self.canvas_grafica.get_tk_widget().pack(fill="both", expand=True)
        plt.close(fig)

        pct_sobre_cuota = ((proyeccion_final - meta_global) / meta_global * 100.0) if meta_global > 0 else 0.0
        signo = "+" if pct_sobre_cuota >= 0 else ""
        col_proy = TEMA_ERP["verde_exito"] if pct_sobre_cuota >= 0 else TEMA_ERP["rojo_alerta"]

        self.lbl_banner_proy.configure(
            text=f"✨ Proyección Calculada a Fin de Periodo: ${proyeccion_final:,.2f} MXN ({signo}{pct_sobre_cuota:.1f}% sobre cuota)",
            text_color=col_proy,
        )

        dias_restantes = max(1, dias_totales - dia_actual)
        gap = max(0.0, meta_global - total_vendido)
        run_rate_req = gap / dias_restantes
        sufijo_tiempo = "/ mes" if es_historico else "/ día"

        self.lbl_vel_diaria.configure(text=f"${velocidad_diaria:,.0f} {sufijo_tiempo}")
        self.lbl_run_rate_req.configure(text=f"${run_rate_req:,.0f} {sufijo_tiempo}")

        if meta_global <= 0:
            prob_txt = "Sin cuota asignada"
        elif velocidad_diaria >= run_rate_req:
            prob_txt = "95% (Muy Alta)"
        elif velocidad_diaria >= run_rate_req * 0.8:
            prob_txt = "75% (Alta)"
        else:
            prob_txt = "45% (Riesgo)"
        self.lbl_prob_cumpl.configure(text=prob_txt)

    # =========================================================================
    # CUOTAS REALES POR LÍNEA DE NEGOCIO (INDIVIDUALES VS. GRUPALES)
    # =========================================================================
    def _actualizar_segmentos_ui(self, vendido_ind, meta_ind, vendido_grp, meta_grp):
        for w in self.box_barras_segmentos.winfo_children():
            w.destroy()

        if self.asesor_seleccionado_focus:
            self.lbl_badge_asesores_seg.configure(text=f"ASESOR: {self.asesor_seleccionado_focus.upper()}")
        else:
            self.lbl_badge_asesores_seg.configure(text=f"{len(self.asesores_registrados)} ASESORES ASIGNADOS")

        lineas_negocio = [
            ("Reservas Individuales (Hospedaje/Paquetes)", vendido_ind, meta_ind),
            ("Paquetes Grupales", vendido_grp, meta_grp),
        ]

        for nombre_seg, monto_real, meta_seg in lineas_negocio:
            pct = (monto_real / meta_seg) * 100.0 if meta_seg > 0 else 0.0

            row_f = ctk.CTkFrame(self.box_barras_segmentos, fg_color="transparent")
            row_f.pack(fill="x", pady=8)

            top_line = ctk.CTkFrame(row_f, fg_color="transparent")
            top_line.pack(fill="x")

            ctk.CTkLabel(
                top_line,
                text=nombre_seg,
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                text_color=TEMA_ERP["texto_blanco"],
            ).pack(side="left")

            if meta_seg > 0:
                col_pct = TEMA_ERP["verde_exito"] if pct >= 100 else (TEMA_ERP["amarillo_aviso"] if pct >= 60 else TEMA_ERP["texto_gris"])
                txt_pct = f"{pct:.1f}%"
            else:
                col_pct = TEMA_ERP["texto_muted"]
                txt_pct = "Sin cuota"

            ctk.CTkLabel(
                top_line,
                text=txt_pct,
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                text_color=col_pct,
            ).pack(side="right")

            p_bar = ctk.CTkProgressBar(
                row_f,
                height=8,
                corner_radius=4,
                fg_color="#182B21",
                progress_color=TEMA_ERP["verde_neon"] if pct >= 100 else TEMA_ERP["azul_info"],
            )
            p_bar.set(min(1.0, max(0.0, pct / 100.0)) if meta_seg > 0 else 0.0)
            p_bar.pack(fill="x", pady=(4, 4))

            sub_line = ctk.CTkFrame(row_f, fg_color="transparent")
            sub_line.pack(fill="x")

            ctk.CTkLabel(
                sub_line,
                text=f"Facturado: ${monto_real:,.2f}",
                font=GestorFuentes.fuente_texto(size=11),
                text_color=TEMA_ERP["texto_gris"],
            ).pack(side="left")

            ctk.CTkLabel(
                sub_line,
                text=f"Meta Real: ${meta_seg:,.2f}" if meta_seg > 0 else "Meta Real: Sin asignar",
                font=GestorFuentes.fuente_texto(size=11),
                text_color=TEMA_ERP["texto_muted"],
            ).pack(side="right")

    # =========================================================================
    # ALERTAS DE PIPELINE EN TIEMPO REAL (SOLO HOSPEDAJE Y PAQUETES)
    # =========================================================================
    def _actualizar_alertas_ui(self, ventas_por_asesor, metas_asesor_dict, habitaciones_hospedaje):
        for w in self.box_items_alertas.winfo_children():
            w.destroy()

        mejor_asesor = max(ventas_por_asesor, key=ventas_por_asesor.get) if ventas_por_asesor else "Asesor"
        mejor_monto = ventas_por_asesor.get(mejor_asesor, 0.0)
        meta_mejor = metas_asesor_dict.get(mejor_asesor, 0.0)

        item1 = ctk.CTkFrame(
            self.box_items_alertas,
            fg_color="#0D2419",
            corner_radius=6,
            border_width=1,
            border_color="#144434",
        )
        item1.pack(fill="x", pady=3)

        txt_a1 = f"🏆 Asesor {mejor_asesor} lidera hospedaje con ${mejor_monto:,.2f}"
        if meta_mejor > 0 and mejor_monto >= meta_mejor:
            sub_a1 = "Meta del periodo superada con éxito."
        else:
            sub_a1 = "Registrando el mayor volumen de hospedaje y paquetes del periodo."

        ctk.CTkLabel(item1, text=txt_a1, font=GestorFuentes.fuente_titulo(size=11, weight="bold"), text_color=TEMA_ERP["verde_exito"]).pack(anchor="w", padx=10, pady=(6, 1))
        ctk.CTkLabel(item1, text=sub_a1, font=GestorFuentes.fuente_texto(size=10), text_color=TEMA_ERP["texto_muted"]).pack(anchor="w", padx=10, pady=(0, 6))

        num_pendientes = sum(1 for h in habitaciones_hospedaje if float(h.get("saldo_pendiente") or 0) > 0)
        monto_en_riesgo = sum(float(h.get("saldo_pendiente") or 0) for h in habitaciones_hospedaje)

        item2 = ctk.CTkFrame(
            self.box_items_alertas,
            fg_color="#261A14",
            corner_radius=6,
            border_width=1,
            border_color="#4F2D18",
        )
        item2.pack(fill="x", pady=3)

        ctk.CTkLabel(
            item2,
            text=f"⏰ {num_pendientes} habitaciones con saldo pendiente en este periodo",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            text_color=TEMA_ERP["amarillo_aviso"],
        ).pack(anchor="w", padx=10, pady=(6, 1))

        ctk.CTkLabel(
            item2,
            text=f"Volumen por liquidar (hospedaje): ${monto_en_riesgo:,.2f} MXN sujeto a fecha límite.",
            font=GestorFuentes.fuente_texto(size=10),
            text_color=TEMA_ERP["texto_muted"],
        ).pack(anchor="w", padx=10, pady=(0, 6))

    # =========================================================================
    # TABLA DE RENDIMIENTO POR ASESOR COMERCIAL (DESGLOSE INDIVIDUAL / GRUPAL)
    # =========================================================================
    def _renderizar_tabla_asesores(
        self,
        ventas_vista=None,
        metas_vista=None,
        ventas_ind=None,
        metas_ind=None,
        ventas_grp=None,
        metas_grp=None,
        deals=None,
        cobrado=None,
        comisiones=None,
    ):
        if ventas_vista is not None:
            self._ventas_vista_cache = ventas_vista
            self._metas_vista_cache = metas_vista
            self._ventas_ind_cache = ventas_ind
            self._metas_ind_cache = metas_ind
            self._ventas_grp_cache = ventas_grp
            self._metas_grp_cache = metas_grp
            self._deals_cache = deals
            self._cobrado_cache = cobrado
            self._comisiones_cache = comisiones

        ventas_vista = getattr(self, "_ventas_vista_cache", {})
        metas_vista = getattr(self, "_metas_vista_cache", {})
        ventas_ind = getattr(self, "_ventas_ind_cache", {})
        metas_ind = getattr(self, "_metas_ind_cache", {})
        ventas_grp = getattr(self, "_ventas_grp_cache", {})
        metas_grp = getattr(self, "_metas_grp_cache", {})
        deals = getattr(self, "_deals_cache", {})
        cobrado = getattr(self, "_cobrado_cache", {})
        comisiones = getattr(self, "_comisiones_cache", {})

        for w in self.scroll_filas_asesores.winfo_children():
            w.destroy()

        termino = self.ent_buscar_asesor.get().strip().lower()
        asesores_mostrados = [a for a in self.asesores_registrados if not termino or termino in a.lower()]

        self.lbl_badge_activos.configure(text=f"{len(asesores_mostrados)} Activos")

        if not asesores_mostrados:
            ctk.CTkLabel(
                self.scroll_filas_asesores,
                text="No se encontraron asesores coincidentes.",
                font=GestorFuentes.fuente_texto(size=13),
                text_color=TEMA_ERP["texto_muted"],
            ).pack(pady=15)
            return

        focus_lower = self.asesor_seleccionado_focus.lower() if self.asesor_seleccionado_focus else None

        for nom_asesor in asesores_mostrados:
            m_venta_v = ventas_vista.get(nom_asesor, 0.0)
            m_meta_v = metas_vista.get(nom_asesor, 0.0)

            v_ind = ventas_ind.get(nom_asesor, 0.0)
            m_ind = metas_ind.get(nom_asesor, 0.0)
            pct_ind = (v_ind / m_ind * 100.0) if m_ind > 0 else 0.0

            v_grp = ventas_grp.get(nom_asesor, 0.0)
            m_grp = metas_grp.get(nom_asesor, 0.0)
            pct_grp = (v_grp / m_grp * 100.0) if m_grp > 0 else 0.0

            n_deals = deals.get(nom_asesor, 0)
            m_cobrado = cobrado.get(nom_asesor, 0.0)
            m_comis = comisiones.get(nom_asesor, 0.0)

            pct_cumpl = (m_venta_v / m_meta_v * 100.0) if m_meta_v > 0 else 0.0
            es_seleccionado = focus_lower is not None and nom_asesor.lower() == focus_lower
            bg_fila_normal = "#13241C" if es_seleccionado else "transparent"

            fila = ctk.CTkFrame(
                self.scroll_filas_asesores,
                height=58,
                corner_radius=6,
                fg_color=bg_fila_normal,
                border_width=1 if es_seleccionado else 0,
                border_color=TEMA_ERP["azul_info"] if es_seleccionado else TEMA_ERP["card_border"],
            )
            fila.pack(fill="x", pady=2)
            fila.pack_propagate(False)
            self._configurar_columnas_asesores(fila)

            fila.bind("<Enter>", lambda e, f=fila: f.configure(fg_color=TEMA_ERP["fila_hover"]))
            fila.bind("<Leave>", lambda e, f=fila, bg=bg_fila_normal: f.configure(fg_color=bg))
            fila.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            # Columna 0: Asesor (clicable para filtrar Run-Rate)
            box_as = ctk.CTkFrame(fila, fg_color="transparent")
            box_as.grid(row=0, column=0, sticky="ew", padx=8)
            box_as.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            iniciales = "".join([palabra[0].upper() for palabra in nom_asesor.split()[:2]]) or "AS"
            lbl_avatar = ctk.CTkLabel(
                box_as,
                text=iniciales,
                width=32,
                height=32,
                corner_radius=16,
                fg_color=TEMA_ERP["btn_azul_bg"] if es_seleccionado else TEMA_ERP["avatar_bg"],
                text_color=TEMA_ERP["texto_blanco"] if es_seleccionado else TEMA_ERP["azul_info"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                cursor="hand2",
            )
            lbl_avatar.pack(side="left", padx=(0, 8))
            lbl_avatar.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            info_nom = ctk.CTkFrame(box_as, fg_color="transparent")
            info_nom.pack(side="left")
            info_nom.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            lbl_nom_a = ctk.CTkLabel(
                info_nom,
                text=nom_asesor,
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                text_color=TEMA_ERP["azul_info"] if es_seleccionado else TEMA_ERP["texto_blanco"],
                cursor="hand2",
            )
            lbl_nom_a.pack(anchor="w")
            lbl_nom_a.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            lbl_sub_a = ctk.CTkLabel(
                info_nom,
                text="Filtrando KPIs • Clic para quitar" if es_seleccionado else f"Total vista: ${m_venta_v:,.0f}",
                font=GestorFuentes.fuente_texto(size=10),
                text_color=TEMA_ERP["amarillo_aviso"] if es_seleccionado else TEMA_ERP["texto_muted"],
                cursor="hand2",
            )
            lbl_sub_a.pack(anchor="w")
            lbl_sub_a.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            # Columna 1: Meta / Avance Individual
            box_ind = ctk.CTkFrame(fila, fg_color="transparent")
            box_ind.grid(row=0, column=1, sticky="ew")
            box_ind.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            txt_ind_top = f"${v_ind:,.0f} / ${m_ind:,.0f}" if m_ind > 0 else f"${v_ind:,.0f} / S/M"
            ctk.CTkLabel(
                box_ind,
                text=txt_ind_top,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_blanco"],
            ).pack()
            col_ind_sub = TEMA_ERP["verde_exito"] if (m_ind > 0 and pct_ind >= 100) else (TEMA_ERP["azul_info"] if m_ind > 0 else TEMA_ERP["texto_muted"])
            ctk.CTkLabel(
                box_ind,
                text=f"{pct_ind:.1f}% cuota ind." if m_ind > 0 else "Sin cuota ind.",
                font=GestorFuentes.fuente_texto(size=10),
                text_color=col_ind_sub,
            ).pack()

            # Columna 2: Meta / Avance Grupal
            box_grp = ctk.CTkFrame(fila, fg_color="transparent")
            box_grp.grid(row=0, column=2, sticky="ew")
            box_grp.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            txt_grp_top = f"${v_grp:,.0f} / ${m_grp:,.0f}" if m_grp > 0 else f"${v_grp:,.0f} / S/M"
            ctk.CTkLabel(
                box_grp,
                text=txt_grp_top,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_blanco"],
            ).pack()
            col_grp_sub = TEMA_ERP["verde_exito"] if (m_grp > 0 and pct_grp >= 100) else (TEMA_ERP["amarillo_aviso"] if m_grp > 0 else TEMA_ERP["texto_muted"])
            ctk.CTkLabel(
                box_grp,
                text=f"{pct_grp:.1f}% cuota grp." if m_grp > 0 else "Sin cuota grp.",
                font=GestorFuentes.fuente_texto(size=10),
                text_color=col_grp_sub,
            ).pack()

            # Columna 3: Cumplimiento según pestaña activa
            box_cump = ctk.CTkFrame(fila, fg_color="transparent")
            box_cump.grid(row=0, column=3, sticky="ew")
            box_cump.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            if m_meta_v > 0:
                txt_chip = "Superado" if pct_cumpl >= 100 else ("En ritmo" if pct_cumpl >= 50 else "Acelerando")
                col_chip = TEMA_ERP["verde_exito"] if pct_cumpl >= 100 else (TEMA_ERP["amarillo_aviso"] if pct_cumpl >= 50 else TEMA_ERP["rojo_alerta"])
                bg_chip = TEMA_ERP["badge_verde_bg"] if pct_cumpl >= 100 else (TEMA_ERP["badge_amarillo_bg"] if pct_cumpl >= 50 else TEMA_ERP["badge_rojo_bg"])
            else:
                txt_chip = "Sin cuota"
                col_chip = TEMA_ERP["texto_muted"]
                bg_chip = TEMA_ERP["header_tabla_bg"]

            ctk.CTkLabel(
                box_cump,
                text=f"{pct_cumpl:.1f}%",
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                text_color=col_chip,
            ).pack(side="left", padx=(8, 5))

            ctk.CTkLabel(
                box_cump,
                text=txt_chip,
                fg_color=bg_chip,
                text_color=col_chip,
                corner_radius=4,
                font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
                padx=6,
                pady=1,
            ).pack(side="left")

            # Columna 4: Volumen Operativo (Habitaciones / Deals)
            lbl_deals = ctk.CTkLabel(
                fila,
                text=f"{n_deals} habs.",
                font=GestorFuentes.fuente_texto(size=12),
                text_color=TEMA_ERP["texto_gris"],
            )
            lbl_deals.grid(row=0, column=4, sticky="ew")
            lbl_deals.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            # Columna 5: Cobranza real y Comisión real
            box_cob = ctk.CTkFrame(fila, fg_color="transparent")
            box_cob.grid(row=0, column=5, sticky="ew")
            box_cob.bind("<Button-1>", lambda e, a_nom=nom_asesor: self._seleccionar_asesor_focus(a_nom))

            pct_cobro = (m_cobrado / m_venta_v * 100.0) if m_venta_v > 0 else 0.0
            ctk.CTkLabel(
                box_cob,
                text=f"Cobrado: ${m_cobrado:,.0f} ({pct_cobro:.0f}%)",
                font=GestorFuentes.fuente_texto(size=10),
                text_color=TEMA_ERP["azul_info"] if m_cobrado > 0 else TEMA_ERP["texto_muted"],
            ).pack()
            ctk.CTkLabel(
                box_cob,
                text=f"Comis.: ${m_comis:,.2f}",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["verde_exito"] if m_comis > 0 else TEMA_ERP["texto_muted"],
            ).pack()

            # Columna 6: Acciones
            acc_f = ctk.CTkFrame(fila, fg_color="transparent")
            acc_f.grid(row=0, column=6, sticky="nsew")

            ctk.CTkButton(
                acc_f,
                text="Ajustar",
                width=65,
                height=28,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_sec_bg"],
                hover_color=TEMA_ERP["btn_sec_hover"],
                border_width=1,
                border_color=TEMA_ERP["input_border"],
                text_color=TEMA_ERP["texto_blanco"],
                font=GestorFuentes.fuente_titulo(size=11),
                command=lambda a_nom=nom_asesor: self.modal_gestionar_metas(a_nom),
            ).place(relx=0.5, rely=0.5, anchor="center")

    # =========================================================================
    # MODAL INTELIGENTE DE GESTIÓN Y ASIGNACIÓN DE METAS (UUID COMPATIBLE)
    # =========================================================================
    def modal_gestionar_metas(self, asesor_preseleccionado=None):
        v = ctk.CTkToplevel(self)
        v.title("Gestión de Metas Comerciales")
        v.geometry("480x640")
        v.configure(fg_color=TEMA_ERP["topbar_bg"])
        v.attributes("-topmost", True)
        v.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 240
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 320
        v.geometry(f"480x640+{max(0, x)}+{max(0, y)}")

        header_m = ctk.CTkFrame(v, height=58, fg_color=TEMA_ERP["card_bg"], corner_radius=0, border_width=1, border_color=TEMA_ERP["card_border"])
        header_m.pack(fill="x")
        header_m.pack_propagate(False)

        ctk.CTkLabel(
            header_m,
            text="Asignar o Editar Meta Comercial",
            font=GestorFuentes.fuente_titulo(size=16, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(side="left", padx=20)

        body_m = ctk.CTkFrame(v, fg_color=TEMA_ERP["main_bg"], corner_radius=0)
        body_m.pack(fill="both", expand=True, padx=24, pady=16)

        diccionario_asesores = {"Global (Toda la Agencia)": None}
        try:
            res_a = supabase.table("asesores").select("id, nombre").execute()
            if res_a.data:
                for a in res_a.data:
                    diccionario_asesores[a["nombre"].strip()] = a.get("id")
        except Exception:
            for a in self.asesores_registrados:
                diccionario_asesores[a] = None

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            diccionario_asesores = {
                k: val for k, val in diccionario_asesores.items() if k.lower() == SessionManager.nombre_asesor.lower()
            } or {SessionManager.nombre_asesor: None}

        lista_nombres = list(diccionario_asesores.keys())
        val_inicial_asesor = asesor_preseleccionado if asesor_preseleccionado in lista_nombres else lista_nombres[0]

        var_asesor = ctk.StringVar(value=val_inicial_asesor)
        var_periodo = ctk.StringVar(value=self.periodo_actual.get() if self.periodo_actual.get() in ["Este Mes", "Esta Semana", "Este Trimestre"] else "Este Mes")
        id_meta_actual = {"id": None}

        ctk.CTkLabel(body_m, text="Selecciona Asesor:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color=TEMA_ERP["texto_blanco"], anchor="w").pack(fill="x")
        combo_asesor = ctk.CTkOptionMenu(
            body_m, values=lista_nombres, variable=var_asesor, height=36,
            fg_color=TEMA_ERP["input_bg"], button_color=TEMA_ERP["btn_sec_bg"], button_hover_color=TEMA_ERP["btn_sec_hover"]
        )
        combo_asesor.pack(fill="x", pady=(2, 12))

        ctk.CTkLabel(body_m, text="Periodo Objetivo:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color=TEMA_ERP["texto_blanco"], anchor="w").pack(fill="x")
        combo_periodo = ctk.CTkOptionMenu(
            body_m, values=["Este Mes", "Esta Semana", "Este Trimestre"], variable=var_periodo, height=36,
            fg_color=TEMA_ERP["input_bg"], button_color=TEMA_ERP["btn_sec_bg"], button_hover_color=TEMA_ERP["btn_sec_hover"]
        )
        combo_periodo.pack(fill="x", pady=(2, 14))

        ctk.CTkLabel(body_m, text="Cuota Ventas Individuales ($):", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color=TEMA_ERP["texto_blanco"], anchor="w").pack(fill="x")
        ent_ind = ctk.CTkEntry(
            body_m, height=36, placeholder_text="Ej. 150000",
            fg_color=TEMA_ERP["input_bg"], border_color=TEMA_ERP["input_border"], text_color=TEMA_ERP["texto_blanco"]
        )
        ent_ind.pack(fill="x", pady=(2, 12))

        ctk.CTkLabel(body_m, text="Cuota Ventas Grupales ($):", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color=TEMA_ERP["texto_blanco"], anchor="w").pack(fill="x")
        ent_grp = ctk.CTkEntry(
            body_m, height=36, placeholder_text="Ej. 300000",
            fg_color=TEMA_ERP["input_bg"], border_color=TEMA_ERP["input_border"], text_color=TEMA_ERP["texto_blanco"]
        )
        ent_grp.pack(fill="x", pady=(2, 14))

        lbl_estado = ctk.CTkLabel(body_m, text="", font=GestorFuentes.fuente_texto(size=11), text_color=TEMA_ERP["amarillo_aviso"])
        lbl_estado.pack(pady=4)

        btn_guardar = ctk.CTkButton(
            body_m, text="Guardar Meta Comercial ✓", height=40,
            fg_color=TEMA_ERP["btn_verde_bg"], hover_color=TEMA_ERP["btn_verde_hover"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold")
        )
        btn_guardar.pack(fill="x", pady=(8, 4))

        btn_borrar = ctk.CTkButton(
            body_m, text="Eliminar Meta", height=36,
            fg_color=TEMA_ERP["btn_rojo_bg"], hover_color=TEMA_ERP["btn_rojo_hover"],
            font=GestorFuentes.fuente_titulo(size=12)
        )

        def buscar_meta_existente(*args):
            ent_ind.delete(0, "end")
            ent_grp.delete(0, "end")
            id_meta_actual["id"] = None
            btn_guardar.configure(text="Guardar Nueva Meta ✓")
            btn_borrar.pack_forget()
            lbl_estado.configure(text="Verificando metas en el periodo...", text_color=TEMA_ERP["texto_muted"])

            inicio, fin, _, _ = self.obtener_rango_fechas(var_periodo.get())
            nom_asesor = "Global" if "Global" in var_asesor.get() else var_asesor.get()

            try:
                res = (
                    supabase.table("metas_asesores")
                    .select("*")
                    .eq("nombre_asesor", nom_asesor)
                    .gte("fecha_inicio", inicio)
                    .lte("fecha_inicio", fin)
                    .execute()
                )
                if res.data:
                    m = res.data[0]
                    id_meta_actual["id"] = m["id"]
                    ent_ind.insert(0, str(m.get("meta_individual", 0.0)))
                    ent_grp.insert(0, str(m.get("meta_grupal", 0.0)))
                    btn_guardar.configure(text="Actualizar Meta Existente ✓")
                    btn_borrar.pack(fill="x", pady=4)
                    lbl_estado.configure(text="Meta activa encontrada para este periodo.", text_color=TEMA_ERP["verde_exito"])
                else:
                    lbl_estado.configure(text="Sin cuota registrada. Puedes crear una nueva.", text_color=TEMA_ERP["texto_muted"])
            except Exception as e:
                lbl_estado.configure(text=f"Error al consultar: {e}", text_color=TEMA_ERP["rojo_alerta"])

        var_asesor.trace_add("write", buscar_meta_existente)
        var_periodo.trace_add("write", buscar_meta_existente)
        buscar_meta_existente()

        def guardar_meta_action():
            try:
                m_ind = float(ent_ind.get().replace("$", "").replace(",", "").strip() or 0.0)
                m_grp = float(ent_grp.get().replace("$", "").replace(",", "").strip() or 0.0)
                m_gen = m_ind + m_grp

                if m_gen <= 0:
                    lbl_estado.configure(text="Ingresa un monto de meta válido superior a $0.", text_color=TEMA_ERP["rojo_alerta"])
                    return

                inicio, fin, _, _ = self.obtener_rango_fechas(var_periodo.get())
                nom_asesor = "Global" if "Global" in var_asesor.get() else var_asesor.get()
                id_asesor_val = diccionario_asesores.get(var_asesor.get())

                datos_payload = {
                    "id_asesor": id_asesor_val,
                    "nombre_asesor": nom_asesor,
                    "periodo_tipo": var_periodo.get(),
                    "fecha_inicio": inicio,
                    "fecha_fin": fin,
                    "meta_individual": m_ind,
                    "meta_grupal": m_grp,
                    "meta_general": m_gen,
                }

                if id_meta_actual["id"]:
                    supabase.table("metas_asesores").update(datos_payload).eq("id", id_meta_actual["id"]).execute()
                    v.attributes("-topmost", False)
                    mb.showinfo("Meta Actualizada", f"La cuota de {nom_asesor} fue actualizada.", parent=v)
                    v.attributes("-topmost", True)
                else:
                    supabase.table("metas_asesores").insert(datos_payload).execute()
                    v.attributes("-topmost", False)
                    mb.showinfo("Meta Asignada", f"Se asignó la cuota a {nom_asesor} correctamente.", parent=v)
                    v.attributes("-topmost", True)

                CacheManager.invalidar_todo_operativo()
                self.cargar_datos_y_graficar(forzar=True)
                v.destroy()
            except ValueError:
                lbl_estado.configure(text="Ingresa solo números válidos.", text_color=TEMA_ERP["rojo_alerta"])
            except Exception as e:
                lbl_estado.configure(text=f"Error al guardar: {e}", text_color=TEMA_ERP["rojo_alerta"])

        btn_guardar.configure(command=guardar_meta_action)

        def eliminar_meta_action():
            if id_meta_actual["id"]:
                def _do_del():
                    try:
                        supabase.table("metas_asesores").delete().eq("id", id_meta_actual["id"]).execute()
                        CacheManager.invalidar_todo_operativo()
                        self.cargar_datos_y_graficar(forzar=True)
                        v.destroy()
                    except Exception as e:
                        v.attributes("-topmost", False)
                        mb.showerror("Error", f"No se pudo eliminar la meta: {e}", parent=v)
                        v.attributes("-topmost", True)

                AlertasUX.confirmar_accion_critica(v, "Eliminar Cuota", "¿Deseas borrar definitivamente esta meta?", _do_del, es_peligroso=True)

        btn_borrar.configure(command=eliminar_meta_action)

    # =========================================================================
    # EXPORTACIÓN DE REPORTE EXCEL PROFESIONAL (HOSPEDAJE + HOJA TRANSPORTE)
    # =========================================================================
    def exportar_reporte_ventas(self):
        inicio, fin, _, _ = self.obtener_rango_fechas()
        try:
            self.btn_exportar.configure(text="Generando...", state="disabled")
            q_exp = (
                supabase.table("habitaciones")
                .select("*")
                .gte("fecha_reserva", inicio)
                .lte("fecha_reserva", fin)
            )
            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                q_exp = q_exp.eq("asesor", SessionManager.nombre_asesor)
            res = q_exp.execute()

            if not res.data:
                mb.showwarning("Sin Ventas", "No se encontraron reservas en el rango seleccionado.", parent=self.winfo_toplevel())
                self.btn_exportar.configure(text="Exportar Informe", state="normal")
                return

            lista_hospedaje = []
            lista_transporte = []

            for h in res.data:
                es_transporte = self._es_reserva_transporte(h)
                costo_tot = self._calcular_venta_reserva(h)
                abonado_val = float(h.get("monto_abonado", 0.0) or 0.0)
                saldo_val = float(h.get("saldo_pendiente", 0.0) or 0.0)
                comis_val = float(h.get("monto_comision", 0.0) or 0.0)

                fila_dict = {
                    "Folio": h.get("folio", "S/F"),
                    "Asesor Vendedor": h.get("asesor", "Sin Asignar"),
                    "Fecha Reserva": h.get("fecha_reserva", ""),
                    "Línea de Negocio": "Solo Transporte" if es_transporte else ("Grupal" if h.get("id_grupo") else "Individual"),
                    "Titular / Cliente": h.get("titular", "N/A"),
                    "Destino / Hotel / Unidad": (
                        h.get("transporte") or h.get("tipo_transporte") or h.get("destino") or "Solo Transporte"
                        if es_transporte
                        else (h.get("hotel") or h.get("destino") or "N/A")
                    ),
                    "Estatus Pago": h.get("estado_pago", "Pendiente"),
                    "Costo Total ($)": costo_tot,
                    "Monto Abonado ($)": abonado_val,
                    "Saldo Pendiente ($)": saldo_val,
                    "Comisión Registrada ($)": comis_val,
                }

                if es_transporte:
                    lista_transporte.append(fila_dict)
                else:
                    lista_hospedaje.append(fila_dict)

            columnas_excel = [
                "Folio",
                "Asesor Vendedor",
                "Fecha Reserva",
                "Línea de Negocio",
                "Titular / Cliente",
                "Destino / Hotel / Unidad",
                "Estatus Pago",
                "Costo Total ($)",
                "Monto Abonado ($)",
                "Saldo Pendiente ($)",
                "Comisión Registrada ($)",
            ]

            df_hosp = pd.DataFrame(lista_hospedaje, columns=columnas_excel)
            if not df_hosp.empty:
                df_hosp = df_hosp.sort_values(by=["Asesor Vendedor", "Fecha Reserva"])

            df_trans = pd.DataFrame(lista_transporte, columns=columnas_excel)
            if not df_trans.empty:
                df_trans = df_trans.sort_values(by=["Asesor Vendedor", "Fecha Reserva"])

            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            nombre_sugerido = f"Reporte_Ventas_OpenTrip_{self.periodo_actual.get().replace(' ', '')}_{stamp}.xlsx"

            ruta_guardado = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=nombre_sugerido,
                title="Guardar Informe de Rendimiento Comercial",
                filetypes=[("Archivos de Excel", "*.xlsx")],
                parent=self.winfo_toplevel(),
            )

            if ruta_guardado:
                with pd.ExcelWriter(ruta_guardado, engine="openpyxl") as writer:
                    df_hosp.to_excel(writer, index=False, sheet_name="Rendimiento Comercial")
                    ws_hosp = writer.sheets["Rendimiento Comercial"]
                    for idx, col in enumerate(df_hosp.columns):
                        max_len = max(
                            df_hosp[col].astype(str).map(len).max() if not df_hosp.empty else 0,
                            len(str(col)),
                        ) + 3
                        ws_hosp.column_dimensions[get_column_letter(idx + 1)].width = min(max_len, 45)

                    df_trans.to_excel(writer, index=False, sheet_name="Transporte (Excluido)")
                    ws_trans = writer.sheets["Transporte (Excluido)"]
                    for idx, col in enumerate(df_trans.columns):
                        max_len = max(
                            df_trans[col].astype(str).map(len).max() if not df_trans.empty else 0,
                            len(str(col)),
                        ) + 3
                        ws_trans.column_dimensions[get_column_letter(idx + 1)].width = min(max_len, 45)

                mb.showinfo(
                    "Informe Exportado",
                    f"Archivo generado exitosamente en:\n{ruta_guardado}\n\n"
                    f"• Rendimiento Comercial (Hospedaje/Paquetes): {len(df_hosp)} registros\n"
                    f"• Transporte (Excluido): {len(df_trans)} registros",
                    parent=self.winfo_toplevel(),
                )
        except Exception as e:
            mb.showerror("Error al Exportar", f"No se pudo generar el Excel:\n{e}", parent=self.winfo_toplevel())
        finally:
            self.btn_exportar.configure(text="Exportar Informe", state="normal")


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaMetas OpenTrip")
    root.geometry("1366x768")
    vista = VistaMetas(root)
    vista.pack(fill="both", expand=True)
    root.mainloop()