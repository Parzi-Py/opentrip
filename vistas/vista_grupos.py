# vistas/vista_grupos.py
import os
import re
import math
import time
import sys
import threading
import tkinter as tk
from tkinter import messagebox
import tkinter.font as tkfont
from datetime import datetime
from PIL import Image, ImageDraw
import customtkinter as ctk

from cache_manager import CacheManager
from base_datos import supabase
from utilidades import Utilidades
from auth_manager import SessionManager
from ui_alertas import AlertasUX
from ui_componentes import GoogleAutocompleteEntry, UIFactory, BDHelper
from servicios.finanzas_service import FinanzasService

# =====================================================================
# PALETA WCAG 2.2 DARK (ALTO CONTRASTE Y CONFORT VISUAL)
# =====================================================================
COLORES_POR_DEFECTO = {
    "sidebar_bg": "#060B08",
    "sidebar_activo": "#059669",
    "sidebar_hover": "#15251D",
    "sidebar_footer": "#060B08",
    "sidebar_borde": "#284737",
    "topbar_bg": "#09110D",
    "main_bg": "#080E0B",
    "card_bg": "#101C16",
    "card_border": "#1E3529",
    "header_tabla_bg": "#13241C",
    "fila_hover": "#192F24",
    "input_bg": "#09110D",
    "input_border": "#284737",
    "texto_blanco": "#F0FDF4",
    "texto_gris": "#A7C4B5",
    "texto_muted": "#6B8E7B",
    "alerta_mostaza": "#EAB308",
    "flecha_amarilla": "#FACC15",
    "exito_verde": "#34D399",
    "btn_nuevo_bg": "#16A34A",
    "btn_nuevo_hover": "#15803D",
    "btn_refresh_bg": "#182B21",
    "btn_refresh_hover": "#1E3529",
    "btn_outline_borde": "#284737",
    "btn_outline_hover": "#182B21",
    "pill_verde_bg": "#065F46",
    "pill_verde_hover": "#047857",
    "danger_bg": "#991B1B",
    "danger_hover": "#B91C1C",
}

try:
    from estilos import COLORES, GestorFuentes, IconosUI
    for k_col, v_col in COLORES_POR_DEFECTO.items():
        COLORES.setdefault(k_col, v_col)
except ImportError:
    COLORES = COLORES_POR_DEFECTO.copy()

    class GestorFuentes:
        _inicializado = False
        _familia_titulos = "Segoe UI"
        _familia_textos = "Segoe UI"

        @classmethod
        def inicializar(cls):
            if cls._inicializado:
                return
            try:
                familias = {f.lower(): f for f in tkfont.families()}
                cls._familia_titulos = familias.get("geist", familias.get("roboto", familias.get("segoe ui", "Helvetica")))
                cls._familia_textos = familias.get("geist", familias.get("fredoka", familias.get("segoe ui", "Helvetica")))
                cls._inicializado = True
            except Exception:
                cls._familia_titulos = "Helvetica"
                cls._familia_textos = "Helvetica"

        @classmethod
        def fuente_titulo(cls, size=15, weight="bold"):
            cls.inicializar()
            return ctk.CTkFont(family=cls._familia_titulos, size=size, weight="bold" if weight == "bold" else "normal")

        @classmethod
        def fuente_texto(cls, size=14, weight="normal"):
            cls.inicializar()
            return ctk.CTkFont(family=cls._familia_textos, size=size, weight=weight)

    class IconosUI:
        @staticmethod
        def lupa(size=20, color="#6B8E7B"):
            escala = 4
            s = size * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = 2 * escala
            draw.ellipse([2 * escala, 2 * escala, 11 * escala, 11 * escala], outline=color, width=w)
            draw.line([9.5 * escala, 9.5 * escala, 15.5 * escala, 15.5 * escala], fill=color, width=w + 2)
            img = img.resize((size, size), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))

        @staticmethod
        def filtro(size=20, color="#6B8E7B"):
            escala = 4
            s = size * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = int(1.8 * escala)
            puntos = [
                (2 * escala, 3 * escala), (18 * escala, 3 * escala),
                (11.5 * escala, 10.5 * escala), (11.5 * escala, 17 * escala),
                (8.5 * escala, 15.5 * escala), (8.5 * escala, 10.5 * escala),
            ]
            draw.polygon(puntos, outline=color, width=w)
            img = img.resize((size, size), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))

        @staticmethod
        def refrescar(size=20, color="#6B8E7B"):
            escala = 4
            s = size * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = 2 * escala
            bbox = [3 * escala, 3 * escala, (size - 3) * escala, (size - 3) * escala]
            draw.arc(bbox, start=25, end=165, fill=color, width=w)
            draw.arc(bbox, start=205, end=345, fill=color, width=w)
            draw.polygon([(3 * escala, 8 * escala), (1 * escala, 13 * escala), (6.5 * escala, 12 * escala)], fill=color)
            draw.polygon([((size - 3) * escala, (size - 8) * escala), ((size - 1) * escala, (size - 13) * escala), ((size - 6.5) * escala, (size - 12) * escala)], fill=color)
            img = img.resize((size, size), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


class VistaGrupos(ctk.CTkFrame):
    ITEMS_POR_PAGINA = 10

    COLS_GRUPOS_ASESOR = (
        "id, nombre_grupo, hotel, fecha_entrada, fecha_salida, total_habitaciones, "
        "tarifa_adulto, tarifa_junior, tarifa_menor, tarifa_infante, "
        "edad_infante, edad_menor, edad_junior, estado"
    )
    COLS_HABITACIONES_ASESOR = (
        "id, id_grupo, id_cliente, id_cliente_responsable, id_referente, "
        "tipo_habitacion, tipo_tarifa, titular, acompanantes, juniors, menores, infantes, "
        "fecha_reserva, fecha_ultimo_abono, fecha_liquidacion, fecha_limite_pago, "
        "monto_abonado, estado_pago, saldo_pendiente, asesor, destino, hotel, "
        "fecha_entrada, fecha_salida, costo_habitacion, tipo_transporte, costo_transporte, "
        "notas, frecuencia_pago"
    )

    PESOS_COLUMNAS = (4, 3, 2, 2, 1)
    MIN_WIDTHS = (260, 220, 130, 130, 90)

    PESOS_COL_HAB = (3, 2, 2, 2, 2, 2)
    MIN_W_HAB = (210, 170, 130, 130, 140, 150)

    ORDEN_POR_DEFECTO = "Fecha Salida (Más cercano a más lejano)"
    OPCIONES_ORDEN = [
        "Fecha Salida (Más cercano a más lejano)",
        "Fecha Salida (Más lejano a más cercano)",
        "Nombre (A-Z)",
        "Menor Disponibilidad",
        "Mayor Disponibilidad",
        "Orden de Registro",
    ]

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color=COLORES["main_bg"], corner_radius=0, **kwargs)
        self.master_app = master

        self._en_panel_detalle = False
        self._nav_seq_esperado = None
        self._cargando = False
        self._ultima_carga_ts = 0.0

        self.grupos_cache = []
        self.grupos_filtrados = []
        self.habitaciones_por_grupo = {}
        self.asesores_cache = []
        self.grupo_actual = None
        self.grupo_actual_id = None

        self.pagina_actual_grupos = 1
        self.total_paginas_grupos = 1
        self.pagina_actual_habs = 1
        self.total_paginas_habs = 1

        self.filtro_disponibilidad = "Todos"
        self.filtro_estado = "Abiertos"
        self.orden_actual = self.ORDEN_POR_DEFECTO

        self.v_numerico = (self.register(Utilidades.validar_solo_numeros), '%P')
        self.v_decimal = (self.register(Utilidades.validar_decimales), '%P')

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.contenedor_lista = ctk.CTkFrame(self, fg_color=COLORES["main_bg"], corner_radius=0)
        self.contenedor_detalle = ctk.CTkFrame(self, fg_color=COLORES["main_bg"], corner_radius=0)

        self._construir_vista_lista()
        self.contenedor_lista.grid(row=0, column=0, sticky="nsew")

    def tiene_panel_abierto(self) -> bool:
        return bool(self._en_panel_detalle)

    def _notificar_modo_detalle(self, en_detalle: bool):
        """Notifica de forma segura a la ventana raíz para alternar el botón MENÚ y el botón Volver."""
        self._en_panel_detalle = bool(en_detalle)
        raiz = self.winfo_toplevel()
        if hasattr(raiz, "alternar_modo_detalle"):
            raiz.alternar_modo_detalle(self._en_panel_detalle)
        elif hasattr(self.master_app, "alternar_modo_detalle"):
            self.master_app.alternar_modo_detalle(self._en_panel_detalle)

    def _obtener_lista_asesores_bd(self):
        try:
            res = supabase.table("asesores").select("nombre").order("id", desc=False).execute()
            if res.data:
                nombres = [str(r.get("nombre")).strip() for r in res.data if r.get("nombre")]
                if nombres:
                    self.asesores_cache = nombres
                    return nombres
        except Exception as e:
            print(f"Aviso cargando asesores de BD: {e}")

        if self.asesores_cache:
            return self.asesores_cache
        return ["Asesor 1", "Asesor 2"]

    @staticmethod
    def _desglosar_cadena_pasajeros(cadena_raw, con_edad=False, categoria_fija=None):
        if not cadena_raw or not str(cadena_raw).strip():
            return []
        partes = [p.strip() for p in str(cadena_raw).split(",") if p.strip()]
        resultado = []
        for p in partes:
            if con_edad:
                match = re.match(r"^(.*?)\s*\(\s*(\d+)\s*(?:a[ñn]os?)?\s*\)$", p, re.IGNORECASE)
                if match:
                    resultado.append({
                        "nombre": match.group(1).strip(),
                        "edad": match.group(2).strip(),
                        "categoria_origen": categoria_fija,
                    })
                else:
                    resultado.append({"nombre": p, "edad": "", "categoria_origen": categoria_fija})
            else:
                resultado.append({"nombre": p, "edad": "", "categoria_origen": categoria_fija})
        return resultado

    @staticmethod
    def _clasificar_por_edad(edad_str, edad_max_infante=2, edad_max_menor=12, fallback="menor"):
        try:
            edad = int(str(edad_str).strip())
            if edad <= int(edad_max_infante):
                return "infante"
            elif edad <= int(edad_max_menor):
                return "menor"
            else:
                return "junior"
        except ValueError:
            return fallback

    @staticmethod
    def _empaquetar_filas_adultos(lista_widgets):
        items = []
        for w_info in lista_widgets:
            nom = w_info["entry_nombre"].get().strip()
            if nom:
                items.append(nom)
        return ", ".join(items)

    @classmethod
    def _empaquetar_menores_clasificados(cls, lista_widgets, edad_max_infante=2, edad_max_menor=12):
        juniors_list = []
        menores_list = []
        infantes_list = []

        for w_info in lista_widgets:
            nom = w_info["entry_nombre"].get().strip()
            if not nom:
                continue
            ed_str = w_info["entry_edad"].get().strip()
            cat_fallback = w_info.get("categoria_origen") or "menor"
            categoria = cls._clasificar_por_edad(ed_str, edad_max_infante, edad_max_menor, fallback=cat_fallback)

            etiqueta_final = f"{nom} ({ed_str} años)" if ed_str else nom
            if categoria == "infante":
                infantes_list.append(etiqueta_final)
            elif categoria == "menor":
                menores_list.append(etiqueta_final)
            else:
                juniors_list.append(etiqueta_final)

        return ", ".join(juniors_list), ", ".join(menores_list), ", ".join(infantes_list)

    # =================================================================
    # SECCIÓN 1: VISTA LISTA PRINCIPAL
    # =================================================================
    def _construir_vista_lista(self):
        self.contenedor_lista.grid_rowconfigure(0, weight=0)
        self.contenedor_lista.grid_rowconfigure(1, weight=0)
        self.contenedor_lista.grid_rowconfigure(2, weight=1)
        self.contenedor_lista.grid_columnconfigure(0, weight=1)

        self.sub_header = ctk.CTkFrame(
            self.contenedor_lista,
            height=62,
            corner_radius=0,
            fg_color="#09110D",
            border_width=1,
            border_color="#1E3529"
        )
        self.sub_header.grid(row=0, column=0, sticky="ew")
        self.sub_header.grid_propagate(False)

        self.left_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.left_sub.pack(side="left", padx=(148, 16), pady=10)

        self.lbl_titulo = ctk.CTkLabel(
            self.left_sub,
            text="Grupos",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=22, weight="bold"),
        )
        self.lbl_titulo.pack(side="left", padx=(0, 12))

        self.badge_activa = ctk.CTkLabel(
            self.left_sub,
            text="VISTA ACTIVA",
            fg_color="#064E3B",
            text_color="#34D399",
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=10,
            pady=3
        )
        self.badge_activa.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(self.left_sub, text="|", text_color="#284737", font=GestorFuentes.fuente_texto(size=16)).pack(side="left", padx=(0, 12))

        self.lbl_sub = ctk.CTkLabel(
            self.left_sub,
            text="Operaciones de Alojamiento y Bloques Hoteleros",
            text_color="#A7C4B5",
            font=GestorFuentes.fuente_texto(size=13)
        )
        self.lbl_sub.pack(side="left")

        self.right_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.right_sub.pack(side="right", padx=20, pady=10)

        self.btn_refrescar = ctk.CTkButton(
            self.right_sub,
            text="",
            image=IconosUI.refrescar(size=18, color="#F0FDF4"),
            width=42,
            height=38,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            command=self.forzar_recarga,
        )
        self.btn_refrescar.pack(side="left", padx=(0, 8))

        self.btn_filtros_menu = ctk.CTkButton(
            self.right_sub,
            text="Filtros",
            image=IconosUI.filtro(size=18, color="#F0FDF4"),
            compound="left",
            height=38,
            width=105,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=13),
            command=self.abrir_modal_filtro,
        )
        self.btn_filtros_menu.pack(side="left", padx=(0, 8))

        if SessionManager.es_admin():
            self.btn_nuevo_grupo = ctk.CTkButton(
                self.right_sub,
                text="+ Nuevo Grupo",
                height=38,
                width=135,
                corner_radius=6,
                fg_color="#16A34A",
                hover_color="#15803D",
                text_color="#FFFFFF",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                command=lambda: self.abrir_formulario_grupo(grupo_editar=None),
            )
            self.btn_nuevo_grupo.pack(side="left")

        self.telemetria_bar = ctk.CTkFrame(
            self.contenedor_lista,
            height=50,
            corner_radius=0,
            fg_color="#0B130F",
            border_width=1,
            border_color="#1E3529"
        )
        self.telemetria_bar.grid(row=1, column=0, sticky="ew")
        self.telemetria_bar.grid_propagate(False)

        self.search_unit = ctk.CTkFrame(self.telemetria_bar, fg_color="transparent")
        self.search_unit.pack(side="left", padx=20, pady=7)

        self.search_box = ctk.CTkFrame(
            self.search_unit,
            width=320,
            height=36,
            corner_radius=6,
            fg_color="#09110D",
            border_width=1,
            border_color="#284737"
        )
        self.search_box.pack(side="left", padx=(0, 6))
        self.search_box.pack_propagate(False)

        ctk.CTkLabel(self.search_box, text="", image=IconosUI.lupa(size=16, color="#6B8E7B"), width=24).pack(side="left", padx=(8, 2))

        self.entry_buscar = ctk.CTkEntry(
            self.search_box,
            placeholder_text="Buscar por hotel, destino, código...",
            placeholder_text_color="#6B8E7B",
            height=32,
            corner_radius=0,
            fg_color="transparent",
            border_width=0,
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.entry_buscar.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry_buscar.bind("<Return>", lambda e: self.aplicar_busqueda_y_filtros(reiniciar_pagina=True))
        self.entry_buscar.bind("<KeyRelease>", lambda e: self.aplicar_busqueda_y_filtros(reiniciar_pagina=True))

        self.btn_ejecutar_busqueda = ctk.CTkButton(
            self.search_unit,
            text="Buscar",
            width=75,
            height=36,
            corner_radius=6,
            fg_color="#1E3529",
            hover_color="#182B21",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=12),
            command=lambda: self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
        )
        self.btn_ejecutar_busqueda.pack(side="left")

        self.telemetria_pills = ctk.CTkFrame(self.telemetria_bar, fg_color="transparent")
        self.telemetria_pills.pack(side="right", padx=20, pady=7)

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#34D399", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Grupos Abiertos:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_abiertos = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_abiertos.pack(side="left", padx=(0, 18))

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#22C55E", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Total Habitaciones:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_total = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_total.pack(side="left", padx=(0, 18))

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#EAB308", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Disponibles:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_disp = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#34D399", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_disp.pack(side="left")

        self.table_wrapper = ctk.CTkFrame(
            self.contenedor_lista,
            fg_color="#101C16",
            corner_radius=8,
            border_width=1,
            border_color="#1E3529"
        )
        self.table_wrapper.grid(row=2, column=0, sticky="nsew", padx=20, pady=12)
        self.table_wrapper.grid_rowconfigure(0, weight=0)
        self.table_wrapper.grid_rowconfigure(1, weight=1)
        self.table_wrapper.grid_rowconfigure(2, weight=0)
        self.table_wrapper.grid_columnconfigure(0, weight=1)

        self.header_row = ctk.CTkFrame(self.table_wrapper, height=42, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        self.header_row.grid(row=0, column=0, sticky="ew")
        self.header_row.grid_propagate(False)

        self.header_grid = ctk.CTkFrame(self.header_row, fg_color="transparent")
        self.header_grid.pack(fill="both", expand=True, padx=14)

        for col_idx, (peso, min_w) in enumerate(zip(self.PESOS_COLUMNAS, self.MIN_WIDTHS)):
            self.header_grid.grid_columnconfigure(col_idx, weight=peso, uniform="col_grupos_main", minsize=min_w)
        self.header_grid.grid_rowconfigure(0, weight=1)

        cols_def = [
            ("NOMBRE DEL GRUPO", "w", (10, 0)),
            ("FECHAS", "center", (0, 0)),
            ("TOTAL HAB.", "center", (0, 0)),
            ("DISPONIBLES", "center", (0, 0)),
            ("ACCIÓN", "center", (0, 0)),
        ]

        for idx, (texto, ancla, pad_x) in enumerate(cols_def):
            lbl = ctk.CTkLabel(
                self.header_grid,
                text=texto,
                anchor=ancla,
                text_color="#6B8E7B",
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            )
            lbl.grid(row=0, column=idx, sticky="ew", padx=pad_x)

        self.scroll_tabla = ctk.CTkScrollableFrame(
            self.table_wrapper,
            corner_radius=0,
            fg_color="#101C16",
            scrollbar_button_color="#1E3529",
            scrollbar_button_hover_color="#284737"
        )
        self.scroll_tabla.grid(row=1, column=0, sticky="nsew")
        self.scroll_tabla.grid_columnconfigure(0, weight=1)

        self.pagination_footer = ctk.CTkFrame(self.table_wrapper, height=44, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        self.pagination_footer.grid(row=2, column=0, sticky="ew")
        self.pagination_footer.grid_propagate(False)

        self.btn_pag_ant = ctk.CTkButton(
            self.pagination_footer,
            text="« Anterior",
            width=90,
            height=32,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=12),
            command=self._pagina_anterior_grupos,
        )
        self.btn_pag_ant.pack(side="left", padx=14, pady=6)

        self.lbl_info_pagina = ctk.CTkLabel(
            self.pagination_footer,
            text="Página 1 de 1 • (0 grupos)",
            text_color="#A7C4B5",
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.lbl_info_pagina.pack(side="left", expand=True)

        self.btn_pag_sig = ctk.CTkButton(
            self.pagination_footer,
            text="Siguiente »",
            width=90,
            height=32,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=12),
            command=self._pagina_siguiente_grupos,
        )
        self.btn_pag_sig.pack(side="right", padx=14, pady=6)

    def _pagina_anterior_grupos(self):
        if self.pagina_actual_grupos > 1:
            self.pagina_actual_grupos -= 1
            self._actualizar_vista_paginada_grupos()

    def _pagina_siguiente_grupos(self):
        if self.pagina_actual_grupos < self.total_paginas_grupos:
            self.pagina_actual_grupos += 1
            self._actualizar_vista_paginada_grupos()

    def _actualizar_vista_paginada_grupos(self):
        total_items = len(self.grupos_filtrados)
        self.total_paginas_grupos = max(1, math.ceil(total_items / self.ITEMS_POR_PAGINA))
        self.pagina_actual_grupos = max(1, min(self.pagina_actual_grupos, self.total_paginas_grupos))

        inicio = (self.pagina_actual_grupos - 1) * self.ITEMS_POR_PAGINA
        fin = inicio + self.ITEMS_POR_PAGINA
        lote_pagina = self.grupos_filtrados[inicio:fin]

        activos_cnt = sum(1 for g in self.grupos_cache if g.get("categoria_estado") == "Abierto")
        total_habs = sum(g.get("total_hab", 0) for g in self.grupos_cache)
        disp_habs = sum(g.get("disponibles", 0) for g in self.grupos_cache)

        self.lbl_val_abiertos.configure(text=str(activos_cnt))
        self.lbl_val_total.configure(text=str(total_habs))
        self.lbl_val_disp.configure(text=str(disp_habs))

        self.lbl_info_pagina.configure(
            text=f"Página {self.pagina_actual_grupos} de {self.total_paginas_grupos} • ({total_items} grupos en vista)"
        )
        self.btn_pag_ant.configure(state="normal" if self.pagina_actual_grupos > 1 else "disabled")
        self.btn_pag_sig.configure(state="normal" if self.pagina_actual_grupos < self.total_paginas_grupos else "disabled")

        self.renderizar_filas(lote_pagina)

    def renderizar_filas(self, lista_grupos):
        for widget in self.scroll_tabla.winfo_children():
            widget.destroy()

        fuente_celda = GestorFuentes.fuente_texto(size=14, weight="normal")

        if not lista_grupos:
            lbl_vacio = ctk.CTkLabel(
                self.scroll_tabla,
                text="No hay grupos disponibles en esta consulta.",
                text_color="#6B8E7B",
                font=fuente_celda,
            )
            lbl_vacio.grid(row=0, column=0, pady=40)
            return

        for idx, grupo in enumerate(lista_grupos):
            fila_frame = ctk.CTkFrame(
                self.scroll_tabla,
                height=50,
                corner_radius=6,
                fg_color="transparent",
            )
            fila_frame.grid(row=idx, column=0, sticky="ew", padx=8, pady=2)
            fila_frame.grid_propagate(False)

            for col_idx, (peso, min_w) in enumerate(zip(self.PESOS_COLUMNAS, self.MIN_WIDTHS)):
                fila_frame.grid_columnconfigure(col_idx, weight=peso, uniform="col_grupos_main", minsize=min_w)
            fila_frame.grid_rowconfigure(0, weight=1)

            fila_frame.bind("<Enter>", lambda e, f=fila_frame: f.configure(fg_color="#192F24"))
            fila_frame.bind("<Leave>", lambda e, f=fila_frame: f.configure(fg_color="transparent"))

            celda_nombre = ctk.CTkFrame(fila_frame, fg_color="transparent")
            celda_nombre.grid(row=0, column=0, sticky="nsew", padx=(12, 6))

            es_abierto = grupo.get("categoria_estado", "Abierto") == "Abierto"
            color_badge_bg = "#065F46" if es_abierto else "#991B1B"
            color_badge_text = "#D1FAE5" if es_abierto else "#FEE2E2"
            texto_badge = "Abierto" if es_abierto else "Cerrado"

            btn_estado_badge = ctk.CTkButton(
                celda_nombre,
                text=texto_badge,
                width=64,
                height=26,
                corner_radius=5,
                fg_color=color_badge_bg,
                hover_color="#047857" if es_abierto else "#B91C1C",
                text_color=color_badge_text,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda g=grupo: self.alternar_estado_grupo_manual(g),
            )
            if not SessionManager.es_admin():
                btn_estado_badge.configure(state="disabled")

            btn_estado_badge.pack(side="left", padx=(0, 10))

            lbl_nombre = ctk.CTkLabel(
                celda_nombre,
                text=grupo["nombre"],
                anchor="w",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            )
            lbl_nombre.pack(side="left", fill="x", expand=True)

            lbl_fechas = ctk.CTkLabel(
                fila_frame,
                text=grupo["fechas"],
                anchor="center",
                text_color="#E2E8F0",
                font=fuente_celda,
            )
            lbl_fechas.grid(row=0, column=1, sticky="ew")

            lbl_total = ctk.CTkLabel(
                fila_frame,
                text=str(grupo["total_hab"]),
                anchor="center",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            )
            lbl_total.grid(row=0, column=2, sticky="ew")

            disp_n = grupo["disponibles"]
            color_disp = "#34D399" if disp_n > 0 else "#6B8E7B"
            lbl_disp = ctk.CTkLabel(
                fila_frame,
                text=str(disp_n),
                anchor="center",
                text_color=color_disp,
                font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            )
            lbl_disp.grid(row=0, column=3, sticky="ew")

            accion_box = ctk.CTkFrame(fila_frame, fg_color="transparent")
            accion_box.grid(row=0, column=4, sticky="nsew")

            btn_flecha = ctk.CTkButton(
                accion_box,
                text="→",
                width=42,
                height=32,
                corner_radius=6,
                fg_color="#182B21",
                hover_color="#065F46",
                text_color="#34D399",
                font=GestorFuentes.fuente_titulo(size=16, weight="bold"),
                command=lambda g=grupo: self.abrir_detalle_grupo(g),
            )
            btn_flecha.place(relx=0.5, rely=0.5, anchor="center")

    # =================================================================
    # SECCIÓN 2: CARGA Y PROCESAMIENTO
    # =================================================================
    @staticmethod
    def _parsear_fecha(f_str):
        if not f_str:
            return None
        return Utilidades.str_to_date(str(f_str).strip())

    @classmethod
    def _formatear_rango_fechas(cls, fecha_in, fecha_out):
        dt_in = cls._parsear_fecha(fecha_in)
        dt_out = cls._parsear_fecha(fecha_out)
        s_in = dt_in.strftime("%d/%m/%Y") if dt_in else str(fecha_in or "")
        s_out = dt_out.strftime("%d/%m/%Y") if dt_out else str(fecha_out or "")
        return f"{s_in} - {s_out}"

    @classmethod
    def _evaluar_estado_grupo(cls, raw_grupo):
        hoy = datetime.now().date()
        dt_in = cls._parsear_fecha(raw_grupo.get("fecha_entrada"))
        dt_out = cls._parsear_fecha(raw_grupo.get("fecha_salida"))
        fecha_fin = (dt_out or dt_in) if (dt_out or dt_in) else None
        ya_paso_fecha = (fecha_fin is not None and fecha_fin < hoy)

        estado_bd = str(raw_grupo.get("estado") or "Activo").strip()
        estado_low = estado_bd.lower()

        if "cerrado" in estado_low or "inactivo" in estado_low:
            return "Cerrado", False

        if "manual" in estado_low:
            return "Abierto", False

        if ya_paso_fecha:
            return "Cerrado", True

        return "Abierto", False

    def alternar_estado_grupo_manual(self, grupo, refrescar_detalle=False):
        if not SessionManager.es_admin():
            messagebox.showerror("Acceso Denegado", "Solo el Administrador puede cambiar el estado del grupo.")
            return

        gid = grupo.get("id")
        raw = grupo.get("raw", {})
        actual = grupo.get("categoria_estado", "Abierto")

        hoy = datetime.now().date()
        dt_out = self._parsear_fecha(raw.get("fecha_salida")) or self._parsear_fecha(raw.get("fecha_entrada"))
        ya_paso = (dt_out < hoy) if dt_out else False

        if actual == "Abierto":
            nueva_cat = "Cerrado"
            nuevo_valor_bd = "Cerrado"
        else:
            nueva_cat = "Abierto"
            nuevo_valor_bd = "Abierto (Manual)" if ya_paso else "Abierto"

        grupo["categoria_estado"] = nueva_cat
        grupo["estado"] = nuevo_valor_bd
        raw["estado"] = nuevo_valor_bd

        def _guardar_en_nube():
            try:
                supabase.table("grupos").update({"estado": nuevo_valor_bd}).eq("id", gid).execute()
            except Exception as e:
                print(f"Aviso actualizando estado manual del grupo {gid}: {e}")

        threading.Thread(target=_guardar_en_nube, daemon=True).start()
        clave_cache = f"grupos_ui_{SessionManager.nombre_asesor if not SessionManager.es_admin() else 'admin'}"
        CacheManager.guardar_datos(clave_cache, (self.grupos_cache, self.habitaciones_por_grupo), len(self.grupos_cache))

        if refrescar_detalle and self.grupo_actual and self.grupo_actual.get("id") == gid:
            self.abrir_detalle_grupo(grupo, reiniciar_pag_hab=False)
        else:
            self.aplicar_busqueda_y_filtros(reiniciar_pagina=False)

    def cargar_datos_inteligente(self, nav_seq=None, forzar=False, on_loaded=None):
        ahora_ts = time.monotonic()
        if not forzar and self._cargando and (ahora_ts - self._ultima_carga_ts) < 0.5:
            return

        clave_cache = f"grupos_ui_{SessionManager.nombre_asesor if not SessionManager.es_admin() else 'admin'}"
        if not forzar:
            datos_cache = CacheManager.obtener_datos(clave_cache)
            if datos_cache is not None:
                self.grupos_cache, self.habitaciones_por_grupo = datos_cache
                self.aplicar_busqueda_y_filtros(reiniciar_pagina=False)
                if callable(on_loaded):
                    on_loaded()
                return

        self._cargando = True
        self._ultima_carga_ts = ahora_ts
        seq_turno = nav_seq if nav_seq is not None else self._nav_seq_esperado

        def _hilo_descarga():
            try:
                if SessionManager.es_admin():
                    res_grupos = supabase.table("grupos").select("*").order("id", desc=False).execute()
                    res_habs = supabase.table("habitaciones").select("*").order("id", desc=False).execute()
                else:
                    res_grupos = supabase.table("grupos").select(self.COLS_GRUPOS_ASESOR).order("id", desc=False).execute()
                    res_habs = (
                        supabase.table("habitaciones")
                        .select(self.COLS_HABITACIONES_ASESOR)
                        .eq("asesor", SessionManager.nombre_asesor or "")
                        .order("id", desc=False)
                        .execute()
                    )

                try:
                    res_as = supabase.table("asesores").select("nombre").order("id", desc=False).execute()
                    if res_as.data:
                        self.asesores_cache = [str(a.get("nombre")).strip() for a in res_as.data if a.get("nombre")]
                except Exception:
                    pass

                if res_grupos.data is not None:
                    mapa_habs = {}
                    for h in (res_habs.data or []):
                        gid = h.get("id_grupo")
                        if gid is not None:
                            mapa_habs.setdefault(gid, []).append(h)

                    procesados = []
                    ids_para_auto_cerrar = []

                    for g in res_grupos.data:
                        gid = g.get("id")
                        base_hab = int(g.get("total_habitaciones") or 0)
                        cort_coord = int(g.get("cortesias_coordinador") or 0) if SessionManager.es_admin() else 0
                        cort_venta = int(g.get("cortesias_venta") or 0) if SessionManager.es_admin() else 0
                        total_hab = base_hab + cort_coord + cort_venta

                        lista_h = mapa_habs.get(gid, [])
                        ocupadas = len(lista_h)
                        disponibles = max(0, total_hab - ocupadas)

                        dt_in = self._parsear_fecha(g.get("fecha_entrada"))
                        dt_out = self._parsear_fecha(g.get("fecha_salida"))

                        categoria_ui, requiere_auto_cierre = self._evaluar_estado_grupo(g)
                        if requiere_auto_cierre and gid is not None and SessionManager.es_admin():
                            g["estado"] = "Cerrado"
                            ids_para_auto_cerrar.append(gid)

                        procesados.append(
                            {
                                "id": gid,
                                "nombre": g.get("nombre_grupo") or "Sin Nombre",
                                "hotel": g.get("hotel") or "",
                                "fechas": self._formatear_rango_fechas(g.get("fecha_entrada"), g.get("fecha_salida")),
                                "fecha_entrada_dt": dt_in or dt_out or datetime.max.date(),
                                "fecha_salida_dt": dt_out or dt_in or datetime.max.date(),
                                "total_hab": total_hab,
                                "ocupadas": ocupadas,
                                "disponibles": disponibles,
                                "estado": g.get("estado") or "Abierto",
                                "categoria_estado": categoria_ui,
                                "raw": g,
                            }
                        )

                    if ids_para_auto_cerrar and SessionManager.es_admin():
                        def _sincronizar_auto_cierre(lista_ids):
                            for id_g_cerrar in lista_ids:
                                try:
                                    supabase.table("grupos").update({"estado": "Cerrado"}).eq("id", id_g_cerrar).execute()
                                except Exception:
                                    pass
                        threading.Thread(target=_sincronizar_auto_cierre, args=(ids_para_auto_cerrar,), daemon=True).start()

                    CacheManager.guardar_datos(clave_cache, (procesados, mapa_habs), len(procesados))

                    def _aplicar():
                        self._cargando = False
                        if not self.winfo_exists():
                            return
                        if seq_turno is not None and self._nav_seq_esperado not in (None, seq_turno):
                            return
                        self.grupos_cache = procesados
                        self.habitaciones_por_grupo = mapa_habs
                        self.aplicar_busqueda_y_filtros(reiniciar_pagina=False)
                        if callable(on_loaded):
                            on_loaded()

                    if self.winfo_exists():
                        self.after(0, _aplicar)
                    return
            except Exception as e:
                print(f"Aviso en carga de grupos: {e}")

            def _fallback_err():
                self._cargando = False
                if not self.winfo_exists():
                    return
                if seq_turno is not None and self._nav_seq_esperado not in (None, seq_turno):
                    return
                self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
                if callable(on_loaded):
                    on_loaded()

            if self.winfo_exists():
                self.after(0, _fallback_err)

        threading.Thread(target=_hilo_descarga, daemon=True).start()

    def abrir_panel_grupo_por_id(self, id_grupo, forzar_recarga=True):
        """Abre el panel detalle de un grupo por ID primitivo (usado al volver desde Finanzas)."""
        def _buscar_y_abrir():
            if not self.winfo_exists():
                return
            grp_obj = next((g for g in self.grupos_cache if g.get("id") == id_grupo), None)
            if grp_obj:
                self.abrir_detalle_grupo(grp_obj, reiniciar_pag_hab=False)
            else:
                self.volver_a_lista()

        if forzar_recarga or not self.grupos_cache:
            self.cargar_datos_inteligente(forzar=True, on_loaded=_buscar_y_abrir)
        else:
            _buscar_y_abrir()

    def aplicar_busqueda_y_filtros(self, reiniciar_pagina=True):
        termino = self.entry_buscar.get().strip().lower() if hasattr(self, "entry_buscar") else ""
        resultado = []

        for g in self.grupos_cache:
            cat_actual, _ = self._evaluar_estado_grupo(g.get("raw", {}))
            g["categoria_estado"] = cat_actual

            if termino:
                if SessionManager.es_admin():
                    texto_buscable = (
                        f"{g['nombre']} {g.get('hotel', '')} {g['fechas']} "
                        f"{g['raw'].get('operadora', '')} {g['raw'].get('folio', '')} {cat_actual}"
                    ).lower()
                else:
                    texto_buscable = (
                        f"{g['nombre']} {g.get('hotel', '')} {g['fechas']} {cat_actual}"
                    ).lower()
                if termino not in texto_buscable:
                    continue

            if self.filtro_estado in ("Abiertos", "Abierto", "Activo"):
                if cat_actual != "Abierto":
                    continue
            elif self.filtro_estado in ("Cerrados", "Cerrado"):
                if cat_actual != "Cerrado":
                    continue

            if self.filtro_disponibilidad == "Con Disponibles" and g["disponibles"] <= 0:
                continue
            elif self.filtro_disponibilidad == "Agotados" and g["disponibles"] > 0:
                continue

            resultado.append(g)

        if self.orden_actual == "Fecha Salida (Más cercano a más lejano)":
            resultado.sort(key=lambda x: (x.get("fecha_entrada_dt", datetime.max.date()), x.get("fecha_salida_dt", datetime.max.date())))
        elif self.orden_actual == "Fecha Salida (Más lejano a más cercano)":
            resultado.sort(
                key=lambda x: (
                    x.get("fecha_entrada_dt") if x.get("fecha_entrada_dt") != datetime.max.date() else datetime.min.date(),
                    x.get("fecha_salida_dt") if x.get("fecha_salida_dt") != datetime.max.date() else datetime.min.date(),
                ),
                reverse=True,
            )
        elif self.orden_actual == "Nombre (A-Z)":
            resultado.sort(key=lambda x: x["nombre"].lower())
        elif self.orden_actual == "Menor Disponibilidad":
            resultado.sort(key=lambda x: x["disponibles"])
        elif self.orden_actual == "Mayor Disponibilidad":
            resultado.sort(key=lambda x: x["disponibles"], reverse=True)
        else:
            resultado.sort(key=lambda x: x.get("id") or 0)

        self.grupos_filtrados = resultado
        if reiniciar_pagina:
            self.pagina_actual_grupos = 1
        self._actualizar_vista_paginada_grupos()

    def forzar_recarga(self):
        CacheManager.invalidar_todo_operativo()
        if hasattr(self, "entry_buscar"):
            self.entry_buscar.delete(0, "end")
        self.pagina_actual_grupos = 1
        self.cargar_datos_inteligente(forzar=True)

    def volver_a_lista(self):
        self._notificar_modo_detalle(False)
        self.contenedor_detalle.grid_forget()
        self.contenedor_lista.grid(row=0, column=0, sticky="nsew")
        self.cargar_datos_inteligente()

    def abrir_modal_filtro(self):
        modal = ctk.CTkToplevel(self)
        modal.title("Filtros y Ordenación de Grupos")
        modal.geometry("420x350")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 210
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 175
        modal.geometry(f"420x350+{max(0, x)}+{max(0, y)}")

        ctk.CTkLabel(modal, text="Filtros de Grupos", font=GestorFuentes.fuente_titulo(size=18, weight="bold"), text_color="#F0FDF4").pack(pady=(20, 14))

        ctk.CTkLabel(modal, text="Estado del Grupo:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(anchor="w", padx=32, pady=(4, 2))
        cmb_est = ctk.CTkOptionMenu(modal, values=["Abiertos", "Cerrados", "Todos"], height=34, fg_color="#101C16", button_color="#182B21", font=GestorFuentes.fuente_texto(size=13))
        cmb_est.set(self.filtro_estado)
        cmb_est.pack(fill="x", padx=32, pady=(0, 10))

        ctk.CTkLabel(modal, text="Disponibilidad:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(anchor="w", padx=32, pady=(4, 2))
        cmb_dp = ctk.CTkOptionMenu(modal, values=["Todos", "Con Disponibles", "Agotados"], height=34, fg_color="#101C16", button_color="#182B21", font=GestorFuentes.fuente_texto(size=13))
        cmb_dp.set(self.filtro_disponibilidad)
        cmb_dp.pack(fill="x", padx=32, pady=(0, 10))

        ctk.CTkLabel(modal, text="Ordenar por:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(anchor="w", padx=32, pady=(4, 2))
        cmb_ord = ctk.CTkOptionMenu(modal, values=self.OPCIONES_ORDEN, height=34, fg_color="#101C16", button_color="#182B21", font=GestorFuentes.fuente_texto(size=13))
        cmb_ord.set(self.orden_actual)
        cmb_ord.pack(fill="x", padx=32, pady=(0, 18))

        def _aplicar():
            self.filtro_estado = cmb_est.get()
            self.filtro_disponibilidad = cmb_dp.get()
            self.orden_actual = cmb_ord.get()
            self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
            modal.destroy()

        ctk.CTkButton(modal, text="Aplicar Filtros", height=36, fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), command=_aplicar).pack(fill="x", padx=32, pady=6)

    # =================================================================
    # SECCIÓN 3: DETALLE DE GRUPO
    # =================================================================
    def abrir_detalle_grupo(self, grupo, reiniciar_pag_hab=True):
        self._notificar_modo_detalle(True)

        self.grupo_actual = grupo
        self.grupo_actual_id = grupo.get("id")
        if reiniciar_pag_hab:
            self.pagina_actual_habs = 1

        self.contenedor_lista.grid_forget()

        for w in self.contenedor_detalle.winfo_children():
            w.destroy()

        self.contenedor_detalle.grid(row=0, column=0, sticky="nsew")
        self.contenedor_detalle.grid_rowconfigure(0, weight=0)
        self.contenedor_detalle.grid_rowconfigure(1, weight=0)
        self.contenedor_detalle.grid_rowconfigure(2, weight=1)
        self.contenedor_detalle.grid_columnconfigure(0, weight=1)

        raw = grupo.get("raw", {})
        gid = grupo.get("id")
        todas_habs = self.habitaciones_por_grupo.get(gid, [])

        if not SessionManager.es_admin() and SessionManager.nombre_asesor:
            lista_habs = [h for h in todas_habs if h.get("asesor") == SessionManager.nombre_asesor]
        else:
            lista_habs = todas_habs

        sub_head_det = ctk.CTkFrame(
            self.contenedor_detalle,
            height=62,
            corner_radius=0,
            fg_color="#09110D",
            border_width=1,
            border_color="#1E3529"
        )
        sub_head_det.grid(row=0, column=0, sticky="ew")
        sub_head_det.grid_propagate(False)

        left_det = ctk.CTkFrame(sub_head_det, fg_color="transparent")
        left_det.pack(side="left", padx=20, pady=10)

        btn_volver = ctk.CTkButton(
            left_det,
            text="← Volver",
            width=105,
            height=38,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self.volver_a_lista,
        )
        btn_volver.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(left_det, text="|", text_color="#284737", font=GestorFuentes.fuente_texto(size=16)).pack(side="left", padx=(0, 14))

        lbl_tit_g = ctk.CTkLabel(
            left_det,
            text=grupo["nombre"],
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=19, weight="bold")
        )
        lbl_tit_g.pack(side="left", padx=(0, 10))

        lbl_fechas_badge = ctk.CTkLabel(
            left_det,
            text=grupo["fechas"],
            fg_color="#13241C",
            text_color="#E2E8F0",
            border_width=1,
            border_color="#1E3529",
            corner_radius=6,
            font=GestorFuentes.fuente_texto(size=12),
            padx=10,
            pady=3
        )
        lbl_fechas_badge.pack(side="left", padx=(0, 10))

        es_abierto_det = grupo.get("categoria_estado", "Abierto") == "Abierto"
        btn_toggle_est = ctk.CTkButton(
            left_det,
            text="Estado: Abierto" if es_abierto_det else "Estado: Cerrado",
            width=115,
            height=28,
            corner_radius=6,
            fg_color="#065F46" if es_abierto_det else "#991B1B",
            hover_color="#047857" if es_abierto_det else "#B91C1C",
            text_color="#D1FAE5" if es_abierto_det else "#FEE2E2",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            command=lambda: self.alternar_estado_grupo_manual(grupo, refrescar_detalle=True),
        )
        if not SessionManager.es_admin():
            btn_toggle_est.configure(state="disabled")
        btn_toggle_est.pack(side="left")

        right_det = ctk.CTkFrame(sub_head_det, fg_color="transparent")
        right_det.pack(side="right", padx=20, pady=10)

        if SessionManager.es_admin():
            ctk.CTkButton(
                right_det,
                text="Eliminar",
                height=38,
                width=90,
                corner_radius=6,
                fg_color="#991B1B",
                hover_color="#B91C1C",
                text_color="#FEE2E2",
                font=GestorFuentes.fuente_titulo(size=12),
                command=lambda: self.eliminar_grupo(grupo),
            ).pack(side="left", padx=5)

            ctk.CTkButton(
                right_det,
                text="Editar Grupo",
                height=38,
                width=110,
                corner_radius=6,
                fg_color="#182B21",
                hover_color="#1E3529",
                border_width=1,
                border_color="#284737",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=12),
                command=lambda: self.abrir_formulario_grupo(grupo_editar=grupo),
            ).pack(side="left", padx=5)

        ctk.CTkButton(
            right_det,
            text="+ Nueva Habitación",
            height=38,
            corner_radius=6,
            fg_color="#16A34A",
            hover_color="#15803D",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=lambda: self.abrir_modal_habitacion(grupo, hab_editar=None),
        ).pack(side="left", padx=5)

        kpi_sec = ctk.CTkFrame(self.contenedor_detalle, fg_color="transparent", height=95)
        kpi_sec.grid(row=1, column=0, sticky="ew", padx=20, pady=12)
        kpi_sec.grid_propagate(False)

        for i in range(5):
            kpi_sec.grid_columnconfigure(i, weight=1, uniform="kpi_det_cards")
        kpi_sec.grid_rowconfigure(0, weight=1)

        total_vendido = sum(float(h.get("costo_habitacion") or 0) for h in lista_habs)
        total_abonado = sum(float(h.get("monto_abonado") or 0) for h in lista_habs)
        total_pendiente = sum(float(h.get("saldo_pendiente") or 0) for h in lista_habs)

        f_lim_c = raw.get("fecha_limite_pago_clientes") if SessionManager.es_admin() else None
        limite_c_str = Utilidades.db_to_str_date(f_lim_c) if f_lim_c else "Automática (22 días)"

        c1 = ctk.CTkFrame(kpi_sec, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        ctk.CTkLabel(c1, text="HOTEL / DESTINO", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
        ctk.CTkLabel(c1, text=raw.get("hotel") or grupo["nombre"], text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=14, weight="bold")).pack(anchor="w", padx=12)
        ctk.CTkLabel(c1, text="Bloque contratado", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))

        c2 = ctk.CTkFrame(kpi_sec, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        c2.grid(row=0, column=1, sticky="nsew", padx=5)
        if SessionManager.es_admin():
            ctk.CTkLabel(c2, text="OPERADORA / FOLIO", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
            ctk.CTkLabel(c2, text=f"{raw.get('operadora') or 'Directo'}", text_color="#A7F3D0", font=GestorFuentes.fuente_titulo(size=14, weight="bold")).pack(anchor="w", padx=12)
            ctk.CTkLabel(c2, text=f"Folio: {raw.get('folio') or 'N/A'}", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))
        else:
            ctk.CTkLabel(c2, text="TARIFA BASE ADULTO", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
            ctk.CTkLabel(c2, text=f"${float(raw.get('tarifa_adulto') or 0):,.2f}", text_color="#A7F3D0", font=GestorFuentes.fuente_titulo(size=14, weight="bold")).pack(anchor="w", padx=12)
            ctk.CTkLabel(c2, text="Tarifa pública de venta", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))

        c3 = ctk.CTkFrame(kpi_sec, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        c3.grid(row=0, column=2, sticky="nsew", padx=5)
        ctk.CTkLabel(c3, text="LÍMITE PAGO CLIENTES", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
        ctk.CTkLabel(c3, text=limite_c_str, text_color="#EAB308", font=GestorFuentes.fuente_titulo(size=14, weight="bold")).pack(anchor="w", padx=12)
        ctk.CTkLabel(c3, text="Liquidación obligatoria", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))

        c4 = ctk.CTkFrame(kpi_sec, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        c4.grid(row=0, column=3, sticky="nsew", padx=5)
        ctk.CTkLabel(c4, text="OCUPACIÓN DE BLOQUE", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
        ctk.CTkLabel(c4, text=f"Total: {grupo['total_hab']} | Disp: {grupo['disponibles']}", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=14, weight="bold")).pack(anchor="w", padx=12)
        ctk.CTkLabel(c4, text=f"{len(lista_habs)} asignadas", text_color="#34D399", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))

        c5 = ctk.CTkFrame(kpi_sec, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        c5.grid(row=0, column=4, sticky="nsew", padx=(5, 0))
        ctk.CTkLabel(c5, text="BALANCE FINANCIERO", text_color="#6B8E7B", font=GestorFuentes.fuente_titulo(size=10, weight="bold")).pack(anchor="w", padx=12, pady=(8, 0))
        sub_c5 = ctk.CTkFrame(c5, fg_color="transparent")
        sub_c5.pack(fill="x", padx=12)
        ctk.CTkLabel(sub_c5, text=f"Cob: ${total_abonado:,.2f}", text_color="#34D399", font=GestorFuentes.fuente_titulo(size=12, weight="bold")).pack(side="left")
        ctk.CTkLabel(sub_c5, text=f"Pdt: ${total_pendiente:,.2f}", text_color="#EAB308", font=GestorFuentes.fuente_titulo(size=12, weight="bold")).pack(side="right")
        ctk.CTkLabel(c5, text=f"Venta Total: ${total_vendido:,.2f}", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=11)).pack(anchor="w", padx=12, pady=(0, 6))

        self.wrapper_h = ctk.CTkFrame(self.contenedor_detalle, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        self.wrapper_h.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 14))
        self.wrapper_h.grid_rowconfigure(0, weight=0)
        self.wrapper_h.grid_rowconfigure(1, weight=0)
        self.wrapper_h.grid_rowconfigure(2, weight=1)
        self.wrapper_h.grid_rowconfigure(3, weight=0)
        self.wrapper_h.grid_columnconfigure(0, weight=1)

        top_util_h = ctk.CTkFrame(self.wrapper_h, height=42, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        top_util_h.grid(row=0, column=0, sticky="ew")
        top_util_h.grid_propagate(False)

        ctk.CTkLabel(
            top_util_h,
            text=f"🛏 Desglose de Habitaciones y Pasajeros ({len(lista_habs)} Registros)",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold")
        ).pack(side="left", padx=14)

        head_grid_h = ctk.CTkFrame(self.wrapper_h, height=36, corner_radius=0, fg_color="#101C16", border_width=1, border_color="#1E3529")
        head_grid_h.grid(row=1, column=0, sticky="ew")
        head_grid_h.grid_propagate(False)

        h_cols_box = ctk.CTkFrame(head_grid_h, fg_color="transparent")
        h_cols_box.pack(fill="both", expand=True, padx=14)

        for ci, (peso, mw) in enumerate(zip(self.PESOS_COL_HAB, self.MIN_W_HAB)):
            h_cols_box.grid_columnconfigure(ci, weight=peso, uniform="col_det_habs", minsize=mw)
        h_cols_box.grid_rowconfigure(0, weight=1)

        titulos_h = [
            ("TITULAR DE HABITACIÓN", "w"),
            ("TIPO / TARIFA", "w"),
            ("ASESOR", "center"),
            ("COSTO TOTAL", "center"),
            ("ESTADO PAGO", "center"),
            ("ACCIONES", "center"),
        ]
        for ci, (th_txt, th_anc) in enumerate(titulos_h):
            ctk.CTkLabel(
                h_cols_box,
                text=th_txt,
                anchor=th_anc,
                text_color="#6B8E7B",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold")
            ).grid(row=0, column=ci, sticky="ew", padx=(10, 0) if ci == 0 else 0)

        self.scroll_habs_det = ctk.CTkScrollableFrame(
            self.wrapper_h,
            corner_radius=0,
            fg_color="#101C16",
            scrollbar_button_color="#1E3529",
            scrollbar_button_hover_color="#284737"
        )
        self.scroll_habs_det.grid(row=2, column=0, sticky="nsew")
        self.scroll_habs_det.grid_columnconfigure(0, weight=1)

        bot_bar_h = ctk.CTkFrame(self.wrapper_h, height=40, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        bot_bar_h.grid(row=3, column=0, sticky="ew")
        bot_bar_h.grid_propagate(False)

        ctk.CTkLabel(
            bot_bar_h,
            text=f"Mostrando {len(lista_habs)} de {grupo['total_hab']} habitaciones asignadas • Liquidado: ${total_abonado:,.2f} • Pendiente: ${total_pendiente:,.2f}",
            text_color="#A7C4B5",
            font=GestorFuentes.fuente_texto(size=12)
        ).pack(side="left", padx=14)

        if not lista_habs:
            ctk.CTkLabel(
                self.scroll_habs_det,
                text="No hay habitaciones registradas en este grupo. Haz clic en '+ Nueva Habitación'.",
                text_color="#6B8E7B",
                font=GestorFuentes.fuente_texto(size=13)
            ).grid(row=0, column=0, pady=35)
            return

        fuente_texto_sec = GestorFuentes.fuente_texto(size=12)

        for r_i, hab in enumerate(lista_habs):
            f_r = ctk.CTkFrame(self.scroll_habs_det, height=48, corner_radius=6, fg_color="transparent")
            f_r.grid(row=r_i, column=0, sticky="ew", padx=8, pady=2)
            f_r.grid_propagate(False)

            for ci, (peso, mw) in enumerate(zip(self.PESOS_COL_HAB, self.MIN_W_HAB)):
                f_r.grid_columnconfigure(ci, weight=peso, uniform="col_det_habs", minsize=mw)
            f_r.grid_rowconfigure(0, weight=1)

            f_r.bind("<Enter>", lambda e, f=f_r: f.configure(fg_color="#192F24"))
            f_r.bind("<Leave>", lambda e, f=f_r: f.configure(fg_color="transparent"))

            ctk.CTkLabel(
                f_r,
                text=hab.get("titular") or "Sin titular",
                anchor="w",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold")
            ).grid(row=0, column=0, sticky="ew", padx=(12, 6))

            tipo_desc = f"{hab.get('tipo_habitacion', 'Doble')} ({hab.get('tipo_tarifa', 'Normal')})"
            ctk.CTkLabel(
                f_r,
                text=tipo_desc,
                anchor="w",
                text_color="#E2E8F0",
                font=fuente_texto_sec
            ).grid(row=0, column=1, sticky="ew")

            ctk.CTkLabel(
                f_r,
                text=hab.get("asesor") or "Por asignar",
                anchor="center",
                text_color="#A7C4B5",
                font=fuente_texto_sec
            ).grid(row=0, column=2, sticky="ew")

            c_val = float(hab.get("costo_habitacion") or 0)
            ctk.CTkLabel(
                f_r,
                text=f"${c_val:,.2f}",
                anchor="center",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold")
            ).grid(row=0, column=3, sticky="ew")

            s_val = float(hab.get("saldo_pendiente") or 0)
            es_liq = s_val <= 0.01 or str(hab.get("estado_pago", "")).lower() == "liquidado"
            cell_est = ctk.CTkFrame(f_r, fg_color="transparent")
            cell_est.grid(row=0, column=4, sticky="nsew")

            ctk.CTkLabel(
                cell_est,
                text="Liquidado" if es_liq else f"${s_val:,.2f} Pdt.",
                fg_color="#065F46" if es_liq else "#78350F",
                text_color="#D1FAE5" if es_liq else "#FEF3C7",
                corner_radius=5,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                padx=10,
                pady=3
            ).place(relx=0.5, rely=0.5, anchor="center")

            acc_box = ctk.CTkFrame(f_r, fg_color="transparent")
            acc_box.grid(row=0, column=5, sticky="nsew")

            ctk.CTkButton(
                acc_box,
                text="Pagos $",
                width=68,
                height=30,
                corner_radius=6,
                fg_color="#065F46",
                hover_color="#047857",
                text_color="#D1FAE5",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda id_h=hab.get("id"): self.ir_a_pagos_habitacion(id_h),
            ).pack(side="left", expand=True, padx=(4, 3), pady=9)

            ctk.CTkButton(
                acc_box,
                text="Editar",
                width=58,
                height=30,
                corner_radius=6,
                fg_color="#182B21",
                hover_color="#1E3529",
                border_width=1,
                border_color="#284737",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_titulo(size=11),
                command=lambda h_item=hab: self.abrir_modal_habitacion(grupo, hab_editar=h_item),
            ).pack(side="left", expand=True, padx=(3, 4), pady=9)

    def ir_a_pagos_habitacion(self, id_habitacion):
        if not id_habitacion:
            return
        origen = {"vista": "grupos", "id": self.grupo_actual_id} if self.grupo_actual_id is not None else None
        raiz = self.winfo_toplevel()
        if hasattr(raiz, "mostrar_estado_cuenta"):
            raiz.mostrar_estado_cuenta(id_habitacion, origen=origen)
        elif hasattr(self.master_app, "mostrar_estado_cuenta"):
            self.master_app.mostrar_estado_cuenta(id_habitacion, origen=origen)

    def eliminar_grupo(self, grupo):
        if not SessionManager.es_admin():
            messagebox.showerror("Acceso Denegado", "Solo el Administrador puede eliminar grupos.")
            return

        gid = grupo.get("id")
        try:
            res_habs = supabase.table("habitaciones").select("id").eq("id_grupo", gid).execute()
            ids_habs = [h["id"] for h in (res_habs.data or []) if h.get("id")]

            monto_pagos_activos = 0.0
            if ids_habs:
                res_p = (
                    supabase.table("pagos")
                    .select("cantidad")
                    .eq("tipo", "Ingreso")
                    .in_("id_habitacion", ids_habs)
                    .execute()
                )
                monto_pagos_activos = sum(float(p.get("cantidad") or 0.0) for p in (res_p.data or []))

            aviso_pagos = (
                f"\n⚠️ Este grupo tiene pagos activos registrados por ${monto_pagos_activos:,.2f} que se revertirán automáticamente."
                if monto_pagos_activos > 0.01
                else ""
            )

            if not messagebox.askyesno(
                "Confirmar eliminación",
                f"¿Estás seguro de eliminar el grupo '{grupo['nombre']}' ({len(ids_habs)} habitaciones)?{aviso_pagos}",
            ):
                return

            for hid in ids_habs:
                FinanzasService.eliminar_entidad_operativa("habitacion", hid)

            supabase.table("tarifas_extra").delete().eq("id_grupo", gid).execute()
            supabase.table("grupos").delete().eq("id", gid).execute()
            CacheManager.invalidar_todo_operativo()
            self.volver_a_lista()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo eliminar el grupo:\n{e}")

    # =================================================================
    # SECCIÓN 4: WIZARD DE GRUPOS
    # =================================================================
    def abrir_formulario_grupo(self, grupo_editar=None):
        if not SessionManager.es_admin():
            messagebox.showerror("Acceso Denegado", "Solo el Administrador tiene permisos para dar de alta o editar grupos.")
            return

        es_edicion = grupo_editar is not None
        raw = grupo_editar["raw"] if es_edicion else {}

        modal = ctk.CTkToplevel(self)
        modal.title("Editar Grupo" if es_edicion else "Nuevo Grupo +")
        modal.geometry("700x680")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 350
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 340
        modal.geometry(f"700x680+{max(0, x)}+{max(0, y)}")

        header = ctk.CTkFrame(modal, height=64, fg_color="#101C16", corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        lbl_titulo_wiz = ctk.CTkLabel(
            header,
            text="Nuevo Grupo",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color="#F0FDF4",
        )
        lbl_titulo_wiz.pack(side="left", padx=24)

        lbl_paso_wiz = ctk.CTkLabel(
            header,
            text="Paso 1 de 4",
            font=GestorFuentes.fuente_texto(size=13),
            text_color="#EAB308",
        )
        lbl_paso_wiz.pack(side="right", padx=24)

        body_wiz = ctk.CTkFrame(modal, fg_color="#080E0B", corner_radius=0)
        body_wiz.pack(fill="both", expand=True)

        paginas_frames = [ctk.CTkFrame(body_wiz, fg_color="transparent") for _ in range(4)]
        campos = {}

        def _crear_campo_wizard(parent, label, clave, val_def="", placeholder=""):
            f = ctk.CTkFrame(parent, fg_color="transparent")
            f.pack(fill="x", padx=38, pady=4)
            ctk.CTkLabel(
                f,
                text=label,
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                text_color="#F0FDF4",
            ).pack(anchor="w")
            e = ctk.CTkEntry(
                f,
                height=36,
                placeholder_text=placeholder,
                fg_color="#09110D",
                border_color="#284737",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_texto(size=13),
            )
            e.pack(fill="x", pady=(2, 0))
            if val_def is not None and str(val_def) != "":
                e.insert(0, str(val_def))
            campos[clave] = e
            return e

        f_in_def = Utilidades.db_to_str_date(raw.get("fecha_entrada", "")) or "10/11/2026"
        f_out_def = Utilidades.db_to_str_date(raw.get("fecha_salida", "")) or "13/11/2026"

        f_lim_clientes_raw = raw.get("fecha_limite_pago_clientes", "")
        if not f_lim_clientes_raw and "[LIMITE_CLIENTES:" in str(raw.get("notas", "")):
            match_lim = re.search(r"\[LIMITE_CLIENTES:\s*([^\]]+)\]", str(raw.get("notas", "")))
            if match_lim:
                f_lim_clientes_raw = match_lim.group(1).strip()
        f_lim_clientes_def = Utilidades.db_to_str_date(f_lim_clientes_raw)

        _crear_campo_wizard(paginas_frames[0], "1. Nombre del Grupo *", "nombre_grupo", raw.get("nombre_grupo", ""), "Ej. Iberostar")
        _crear_campo_wizard(paginas_frames[0], "2. Hotel / Destino *", "hotel", raw.get("hotel", ""), "Ej. Iberostar Selección Playa Mita")
        ent_f_in = _crear_campo_wizard(paginas_frames[0], "3. Fecha de Entrada (DD/MM/YYYY) *", "fecha_entrada", f_in_def, "DD/MM/AAAA (Ej. 10/11/2026)")
        _crear_campo_wizard(paginas_frames[0], "4. Fecha de Salida (DD/MM/YYYY) *", "fecha_salida", f_out_def, "DD/MM/AAAA (Ej. 13/11/2026)")
        _crear_campo_wizard(paginas_frames[0], "5. Total Habitaciones Base *", "total_habitaciones", raw.get("total_habitaciones", 15))

        ent_f_lim_cli = _crear_campo_wizard(
            paginas_frames[0],
            "6. Fecha Límite Pago Clientes (DD/MM/YYYY) * [Liquidación]",
            "fecha_limite_pago_clientes",
            f_lim_clientes_def,
            "DD/MM/AAAA (Auto: 22 días antes del viaje)"
        )

        def _auto_calcular_limite_clientes(_event=None):
            f_in_txt = ent_f_in.get().strip()
            if f_in_txt:
                sugerida_ddmmyyyy = Utilidades.calcular_fecha_limite_pago(f_in_txt)
                if sugerida_ddmmyyyy:
                    ent_f_lim_cli.delete(0, "end")
                    ent_f_lim_cli.insert(0, sugerida_ddmmyyyy)

        ent_f_in.bind("<KeyRelease>", _auto_calcular_limite_clientes, add="+")
        ent_f_in.bind("<FocusOut>", _auto_calcular_limite_clientes, add="+")
        if not f_lim_clientes_def:
            _auto_calcular_limite_clientes()

        f_est_wiz = ctk.CTkFrame(paginas_frames[0], fg_color="transparent")
        f_est_wiz.pack(fill="x", padx=38, pady=4)
        ctk.CTkLabel(
            f_est_wiz,
            text="7. Estado del Grupo:",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color="#F0FDF4",
        ).pack(anchor="w")

        cmb_estado_wiz = ctk.CTkOptionMenu(
            f_est_wiz,
            values=["Automático (Según fecha)", "Abierto (Manual)", "Cerrado (Manual)"],
            height=36,
            fg_color="#09110D",
            button_color="#182B21",
            button_hover_color="#1E3529",
            font=GestorFuentes.fuente_texto(size=13),
        )
        cmb_estado_wiz.pack(fill="x", pady=(2, 0))

        est_raw_actual = str(raw.get("estado") or "").lower()
        if es_edicion:
            if "cerrado" in est_raw_actual:
                cmb_estado_wiz.set("Cerrado (Manual)")
            elif "manual" in est_raw_actual:
                cmb_estado_wiz.set("Abierto (Manual)")
            else:
                cmb_estado_wiz.set("Automático (Según fecha)")
        else:
            cmb_estado_wiz.set("Automático (Según fecha)")

        scroll_p2 = ctk.CTkScrollableFrame(paginas_frames[1], fg_color="transparent")
        scroll_p2.pack(fill="both", expand=True, padx=12, pady=4)

        card_tarifa_base = ctk.CTkFrame(scroll_p2, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        card_tarifa_base.pack(fill="x", padx=24, pady=(4, 12))

        ctk.CTkLabel(
            card_tarifa_base,
            text="Tarifa Normal (Base del Grupo)",
            font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            text_color="#EAB308",
        ).pack(anchor="w", padx=16, pady=(12, 6))

        grid_tb = ctk.CTkFrame(card_tarifa_base, fg_color="transparent")
        grid_tb.pack(fill="x", padx=16, pady=(0, 14))
        grid_tb.grid_columnconfigure((0, 1, 2, 3), weight=1)

        def _mini_input_tarifa(parent, col, titulo, clave, val_def):
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid(row=0, column=col, padx=4, sticky="ew")
            ctk.CTkLabel(box, text=titulo, font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#A7C4B5").pack(anchor="w")
            ent = ctk.CTkEntry(
                box,
                height=34,
                fg_color="#080E0B",
                border_color="#284737",
                font=GestorFuentes.fuente_texto(size=13),
            )
            ent.pack(fill="x", pady=(2, 0))
            ent.insert(0, str(val_def if val_def is not None else 0.0))
            campos[clave] = ent

        _mini_input_tarifa(grid_tb, 0, "Adulto ($)", "tarifa_adulto", raw.get("tarifa_adulto", 0.0))
        _mini_input_tarifa(grid_tb, 1, "Junior ($)", "tarifa_junior", raw.get("tarifa_junior", 0.0))
        _mini_input_tarifa(grid_tb, 2, "Menor ($)", "tarifa_menor", raw.get("tarifa_menor", 0.0))
        _mini_input_tarifa(grid_tb, 3, "Infante ($)", "tarifa_infante", raw.get("tarifa_infante", 0.0))

        frame_extra_sec = ctk.CTkFrame(scroll_p2, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        frame_extra_sec.pack(fill="x", padx=24, pady=6)

        top_extra = ctk.CTkFrame(frame_extra_sec, fg_color="transparent")
        top_extra.pack(fill="x", padx=16, pady=(12, 6))

        ctk.CTkLabel(
            top_extra,
            text="Tarifas Adicionales / Promociones",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color="#F0FDF4",
        ).pack(side="left")

        encabezados_te = ctk.CTkFrame(frame_extra_sec, fg_color="transparent")
        encabezados_te.pack(fill="x", padx=16, pady=(0, 2))
        ctk.CTkLabel(encabezados_te, text="Nombre Tarifa", width=150, anchor="w", font=GestorFuentes.fuente_titulo(size=11), text_color="#6B8E7B").pack(side="left", padx=3)
        ctk.CTkLabel(encabezados_te, text="Adulto ($)", width=85, anchor="w", font=GestorFuentes.fuente_titulo(size=11), text_color="#6B8E7B").pack(side="left", padx=3)
        ctk.CTkLabel(encabezados_te, text="Junior ($)", width=80, anchor="w", font=GestorFuentes.fuente_titulo(size=11), text_color="#6B8E7B").pack(side="left", padx=3)
        ctk.CTkLabel(encabezados_te, text="Menor ($)", width=80, anchor="w", font=GestorFuentes.fuente_titulo(size=11), text_color="#6B8E7B").pack(side="left", padx=3)
        ctk.CTkLabel(encabezados_te, text="Infante ($)", width=80, anchor="w", font=GestorFuentes.fuente_titulo(size=11), text_color="#6B8E7B").pack(side="left", padx=3)

        contenedor_filas_extra = ctk.CTkFrame(frame_extra_sec, fg_color="transparent")
        contenedor_filas_extra.pack(fill="x", padx=16, pady=(0, 12))
        filas_tarifas_extra = []

        fuente_campos_extra = GestorFuentes.fuente_texto(size=12)

        def _agregar_fila_tarifa_extra(datos_t=None):
            f_row = ctk.CTkFrame(contenedor_filas_extra, fg_color="transparent")
            f_row.pack(fill="x", pady=3)
            e_nom = ctk.CTkEntry(f_row, placeholder_text="Ej. Preventa", width=150, height=32, fg_color="#080E0B", font=fuente_campos_extra)
            e_adu = ctk.CTkEntry(f_row, placeholder_text="0.00", width=85, height=32, fg_color="#080E0B", font=fuente_campos_extra)
            e_jr = ctk.CTkEntry(f_row, placeholder_text="0.00", width=80, height=32, fg_color="#080E0B", font=fuente_campos_extra)
            e_men = ctk.CTkEntry(f_row, placeholder_text="0.00", width=80, height=32, fg_color="#080E0B", font=fuente_campos_extra)
            e_inf = ctk.CTkEntry(f_row, placeholder_text="0.00", width=80, height=32, fg_color="#080E0B", font=fuente_campos_extra)

            for w in (e_nom, e_adu, e_jr, e_men, e_inf):
                w.pack(side="left", padx=3)

            if datos_t:
                e_nom.insert(0, str(datos_t.get("nombre_tarifa", "")))
                e_adu.insert(0, str(datos_t.get("tarifa_adulto", 0)))
                e_jr.insert(0, str(datos_t.get("tarifa_junior", 0)))
                e_men.insert(0, str(datos_t.get("tarifa_menor", 0)))
                e_inf.insert(0, str(datos_t.get("tarifa_infante", 0)))

            item_tupla = (e_nom, e_adu, e_jr, e_men, e_inf)
            btn_del = ctk.CTkButton(
                f_row,
                text="✕",
                width=30,
                height=30,
                corner_radius=6,
                fg_color="#991B1B",
                hover_color="#B91C1C",
                command=lambda: (filas_tarifas_extra.remove(item_tupla), f_row.destroy()),
            )
            btn_del.pack(side="left", padx=4)
            filas_tarifas_extra.append(item_tupla)

        ctk.CTkButton(
            top_extra,
            text="+ Agregar Tarifa",
            width=140,
            height=30,
            corner_radius=6,
            fg_color="#065F46",
            hover_color="#047857",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            command=_agregar_fila_tarifa_extra,
        ).pack(side="right")

        if es_edicion and raw.get("id"):
            try:
                res_te = supabase.table("tarifas_extra").select("*").eq("id_grupo", raw["id"]).execute()
                for te in (res_te.data or []):
                    _agregar_fila_tarifa_extra(te)
            except Exception:
                pass

        _crear_campo_wizard(paginas_frames[2], "1. Operadora Mayorista (Opcional)", "operadora", raw.get("operadora", "Selección de hoteles"))
        _crear_campo_wizard(paginas_frames[2], "2. Folio Operadora (Opcional)", "folio", raw.get("folio", "Pendiente"))
        _crear_campo_wizard(paginas_frames[2], "3. Edad Máx. Infante (Años)", "edad_infante", raw.get("edad_infante", 2))
        _crear_campo_wizard(paginas_frames[2], "4. Edad Máx. Menor (Años)", "edad_menor", raw.get("edad_menor", 12))

        f_cort = ctk.CTkFrame(paginas_frames[2], fg_color="transparent")
        f_cort.pack(fill="x", padx=38, pady=4)
        f_cort.grid_columnconfigure((0, 1), weight=1)

        b_c1 = ctk.CTkFrame(f_cort, fg_color="transparent")
        b_c1.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(b_c1, text="5. Cortesías Coordinador", font=GestorFuentes.fuente_titulo(size=12, weight="bold")).pack(anchor="w")
        e_cc = ctk.CTkEntry(b_c1, height=36, fg_color="#09110D", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
        e_cc.pack(fill="x", pady=(2, 0))
        e_cc.insert(0, str(raw.get("cortesias_coordinador", 1)))
        campos["cortesias_coordinador"] = e_cc

        b_c2 = ctk.CTkFrame(f_cort, fg_color="transparent")
        b_c2.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(b_c2, text="6. Cortesías de Venta", font=GestorFuentes.fuente_titulo(size=12, weight="bold")).pack(anchor="w")
        e_cv = ctk.CTkEntry(b_c2, height=36, fg_color="#09110D", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
        e_cv.pack(fill="x", pady=(2, 0))
        e_cv.insert(0, str(raw.get("cortesias_venta", 0)))
        campos["cortesias_venta"] = e_cv

        f_pago_prov_def = Utilidades.db_to_str_date(raw.get("fecha_pago_proveedor", ""))

        _crear_campo_wizard(paginas_frames[3], "1. Costo Total Proveedor $ (Opcional)", "tarifa_proveedor", raw.get("tarifa_proveedor", 0.0))
        _crear_campo_wizard(paginas_frames[3], "2. Fecha Límite Pago Proveedor / Hotel (DD/MM/YYYY)", "fecha_pago_proveedor", f_pago_prov_def, "DD/MM/AAAA (Ej. 01/09/2026)")
        _crear_campo_wizard(paginas_frames[3], "3. Costo Transporte $ (Opcional)", "costo_transporte", raw.get("costo_transporte", 0.0))
        _crear_campo_wizard(paginas_frames[3], "4. Notas del Grupo (Opcional)", "notas", raw.get("notas", ""))

        footer = ctk.CTkFrame(modal, height=58, fg_color="#101C16", corner_radius=0)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        estado_wiz = {"paso": 0}
        titulos_pasos = [
            "Datos Principales y Fecha Límite de Pago a Clientes",
            "Tarifa Normal y Tarifas Extra",
            "Operadora, Edades y Cortesías (Opcional)",
            "Proveedor, Transporte y Notas (Opcional)",
        ]

        def _num(val, tipo=float):
            try:
                return tipo(str(val).replace(",", "").replace("$", "").strip() or 0)
            except ValueError:
                return tipo(0)

        def _guardar_grupo_final():
            nombre = campos["nombre_grupo"].get().strip()
            hotel = campos["hotel"].get().strip()
            if not nombre or not hotel:
                modal.attributes("-topmost", False)
                messagebox.showwarning("Campos obligatorios", "El Nombre del Grupo y el Hotel son obligatorios.", parent=modal)
                modal.attributes("-topmost", True)
                _ir_a_paso(0)
                return

            f_in_user = campos["fecha_entrada"].get().strip()
            f_out_user = campos["fecha_salida"].get().strip()
            f_lim_cli_user = campos["fecha_limite_pago_clientes"].get().strip()
            f_pago_prov_user = campos["fecha_pago_proveedor"].get().strip()

            f_in_db = Utilidades.str_to_db_date(f_in_user)
            f_out_db = Utilidades.str_to_db_date(f_out_user)
            f_lim_cli_db = Utilidades.str_to_db_date(f_lim_cli_user) if f_lim_cli_user else None
            f_pago_prov_db = Utilidades.str_to_db_date(f_pago_prov_user) if f_pago_prov_user else None

            sel_est = cmb_estado_wiz.get()

            hoy = datetime.now().date()
            dt_fin = self._parsear_fecha(f_out_db) or self._parsear_fecha(f_in_db)
            ya_paso = (dt_fin < hoy) if dt_fin else False

            if sel_est == "Cerrado (Manual)":
                estado_guardar = "Cerrado"
            elif sel_est == "Abierto (Manual)":
                estado_guardar = "Abierto (Manual)" if ya_paso else "Abierto"
            else:
                estado_guardar = "Cerrado" if ya_paso else "Abierto"

            notas_grupo = campos["notas"].get().strip()
            if f_lim_cli_db and f"[LIMITE_CLIENTES:" not in notas_grupo:
                notas_grupo = f"[LIMITE_CLIENTES:{f_lim_cli_db}] {notas_grupo}".strip()

            payload = {
                "nombre_grupo": nombre,
                "hotel": hotel,
                "operadora": campos["operadora"].get().strip() or "Pendiente",
                "fecha_entrada": f_in_db,
                "fecha_salida": f_out_db,
                "fecha_limite_pago_clientes": f_lim_cli_db,
                "folio": campos["folio"].get().strip() or "Pendiente",
                "total_habitaciones": _num(campos["total_habitaciones"].get(), int),
                "cortesias_coordinador": _num(campos["cortesias_coordinador"].get(), int),
                "cortesias_venta": _num(campos["cortesias_venta"].get(), int),
                "tarifa_adulto": _num(campos["tarifa_adulto"].get(), float),
                "tarifa_junior": _num(campos["tarifa_junior"].get(), float),
                "tarifa_menor": _num(campos["tarifa_menor"].get(), float),
                "tarifa_infante": _num(campos["tarifa_infante"].get(), float),
                "edad_infante": _num(campos["edad_infante"].get(), int),
                "edad_menor": _num(campos["edad_menor"].get(), int),
                "edad_junior": 17,
                "tarifa_proveedor": _num(campos["tarifa_proveedor"].get(), float),
                "fecha_pago_proveedor": f_pago_prov_db,
                "costo_transporte": _num(campos["costo_transporte"].get(), float),
                "estado": estado_guardar,
                "notas": notas_grupo,
            }

            try:
                def _guardar_en_grupos_seguro(p_data):
                    p = p_data.copy()
                    try:
                        if es_edicion and raw.get("id"):
                            return supabase.table("grupos").update(p).eq("id", raw["id"]).execute()
                        else:
                            return supabase.table("grupos").insert(p).execute()
                    except Exception as ex_db:
                        if "fecha_limite_pago_clientes" in str(ex_db):
                            p.pop("fecha_limite_pago_clientes", None)
                            if es_edicion and raw.get("id"):
                                return supabase.table("grupos").update(p).eq("id", raw["id"]).execute()
                            else:
                                return supabase.table("grupos").insert(p).execute()
                        raise ex_db

                if es_edicion and raw.get("id"):
                    gid = raw["id"]
                    _guardar_en_grupos_seguro(payload)
                    supabase.table("tarifas_extra").delete().eq("id_grupo", gid).execute()

                    if f_lim_cli_db:
                        try:
                            supabase.table("habitaciones").update({
                                "fecha_limite_pago": f_lim_cli_db
                            }).eq("id_grupo", gid).or_("fecha_limite_pago.is.null,fecha_limite_pago.eq.Pendiente,fecha_limite_pago.eq.''").execute()
                        except Exception:
                            pass
                else:
                    res_ins = _guardar_en_grupos_seguro(payload)
                    gid = res_ins.data[0]["id"]

                nuevas_extra = []
                for e_nom, e_adu, e_jr, e_men, e_inf in filas_tarifas_extra:
                    nom_t = e_nom.get().strip()
                    if nom_t:
                        nuevas_extra.append(
                            {
                                "id_grupo": gid,
                                "nombre_tarifa": nom_t,
                                "tarifa_adulto": _num(e_adu.get(), float),
                                "tarifa_junior": _num(e_jr.get(), float),
                                "tarifa_menor": _num(e_men.get(), float),
                                "tarifa_infante": _num(e_inf.get(), float),
                            }
                        )
                if nuevas_extra:
                    supabase.table("tarifas_extra").insert(nuevas_extra).execute()

                CacheManager.invalidar_todo_operativo()

                try:
                    modal.grab_release()
                except Exception:
                    pass
                modal.destroy()
                self.cargar_datos_inteligente(forzar=True)
                if self.grupo_actual and self.grupo_actual.get("id") == gid:
                    self.volver_a_lista()
            except Exception as e:
                modal.attributes("-topmost", False)
                messagebox.showerror("Error al guardar", f"No se pudo guardar el grupo:\n{e}", parent=modal)
                modal.attributes("-topmost", True)

        btn_cancelar = ctk.CTkButton(
            footer,
            text="Cancelar",
            width=90,
            height=34,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            font=GestorFuentes.fuente_titulo(size=12),
            command=modal.destroy,
        )
        btn_cancelar.pack(side="left", padx=(20, 6), pady=12)

        btn_anterior = ctk.CTkButton(
            footer,
            text="← Anterior",
            width=100,
            height=34,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: _ir_a_paso(estado_wiz["paso"] - 1),
        )
        btn_anterior.pack(side="left", padx=6, pady=12)

        btn_siguiente = ctk.CTkButton(
            footer,
            text="Siguiente →",
            width=125,
            height=34,
            corner_radius=6,
            fg_color="#16A34A",
            hover_color="#15803D",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
        )
        btn_siguiente.pack(side="right", padx=(6, 20), pady=12)

        btn_omitir = ctk.CTkButton(
            footer,
            text="Omitir ⏭",
            width=100,
            height=34,
            corner_radius=6,
            fg_color="transparent",
            hover_color="#182B21",
            border_width=1,
            border_color="#284737",
            text_color="#EAB308",
            font=GestorFuentes.fuente_titulo(size=12),
        )

        def _validar_paso_1():
            if not campos["nombre_grupo"].get().strip() or not campos["hotel"].get().strip():
                modal.attributes("-topmost", False)
                messagebox.showwarning("Datos obligatorios", "Completa el Nombre del Grupo y el Hotel antes de continuar.", parent=modal)
                modal.attributes("-topmost", True)
                return False
            return True

        def _ir_a_paso(nuevo_paso):
            if nuevo_paso > estado_wiz["paso"] and estado_wiz["paso"] == 0:
                if not _validar_paso_1():
                    return

            for pf in paginas_frames:
                pf.pack_forget()

            estado_wiz["paso"] = max(0, min(3, nuevo_paso))
            p = estado_wiz["paso"]
            paginas_frames[p].pack(fill="both", expand=True, pady=8)

            lbl_titulo_wiz.configure(text=titulos_pasos[p])
            lbl_paso_wiz.configure(text=f"Paso {p + 1} de 4")

            btn_anterior.configure(state="normal" if p > 0 else "disabled")

            if p == 0:
                btn_omitir.pack_forget()
            else:
                btn_omitir.pack(side="right", padx=6, pady=12)
                if p < 3:
                    btn_omitir.configure(text="Omitir ⏭", command=lambda: _ir_a_paso(p + 1))
                else:
                    btn_omitir.configure(text="Omitir y Guardar ✓", command=_guardar_grupo_final)

            if p < 3:
                btn_siguiente.configure(
                    text="Siguiente →",
                    fg_color="#16A34A",
                    hover_color="#15803D",
                    text_color="#FFFFFF",
                    command=lambda: _ir_a_paso(p + 1),
                )
            else:
                btn_siguiente.configure(
                    text="Guardar Grupo ✓",
                    fg_color="#065F46",
                    hover_color="#047857",
                    text_color="#D1FAE5",
                    command=_guardar_grupo_final,
                )

        _ir_a_paso(0)

    # =================================================================
    # SECCIÓN 5: FORMULARIO MODAL DE HABITACIÓN
    # =================================================================
    def abrir_modal_habitacion(self, grupo, hab_editar=None):
        es_edicion = hab_editar is not None

        if es_edicion and not SessionManager.es_admin():
            if hab_editar.get("asesor") != SessionManager.nombre_asesor:
                messagebox.showerror("Acceso Denegado", "No tienes permisos para modificar una habitación asignada a otro asesor.")
                return

        raw_g = grupo.get("raw", {})
        gid = grupo.get("id")

        edad_max_inf = int(raw_g.get("edad_infante") or 2)
        edad_max_men = int(raw_g.get("edad_menor") or 12)
        edad_max_jr = int(raw_g.get("edad_junior") or 17)

        lista_asesores = self._obtener_lista_asesores_bd()
        mapa_tarifas_grupo = {
            "Tarifa Normal": {
                "adulto": float(raw_g.get("tarifa_adulto") or 0.0),
                "junior": float(raw_g.get("tarifa_junior") or 0.0),
                "menor": float(raw_g.get("tarifa_menor") or 0.0),
                "infante": float(raw_g.get("tarifa_infante") or 0.0),
            }
        }

        tel_titular_ini = ""
        correo_titular_ini = ""
        responsable_ini = ""
        referente_ini = ""

        try:
            if gid:
                res_te = supabase.table("tarifas_extra").select("*").eq("id_grupo", gid).execute()
                for t_row in (res_te.data or []):
                    nom_t = str(t_row.get("nombre_tarifa") or "").strip()
                    if nom_t:
                        mapa_tarifas_grupo[nom_t] = {
                            "adulto": float(t_row.get("tarifa_adulto") or 0.0),
                            "junior": float(t_row.get("tarifa_junior") or 0.0),
                            "menor": float(t_row.get("tarifa_menor") or 0.0),
                            "infante": float(t_row.get("tarifa_infante") or 0.0),
                        }

            if es_edicion:
                id_cli_ed = hab_editar.get("id_cliente")
                tit_ed = (hab_editar.get("titular") or "").strip()
                if id_cli_ed:
                    res_c = supabase.table("clientes").select("telefono, correo").eq("id", id_cli_ed).execute()
                    if res_c.data:
                        tel_titular_ini = str(res_c.data[0].get("telefono") or "")
                        correo_titular_ini = str(res_c.data[0].get("correo") or "")
                elif tit_ed:
                    res_c = supabase.table("clientes").select("telefono, correo").ilike("nombre", tit_ed).limit(1).execute()
                    if res_c.data:
                        tel_titular_ini = str(res_c.data[0].get("telefono") or "")
                        correo_titular_ini = str(res_c.data[0].get("correo") or "")

                id_resp_db = hab_editar.get("id_cliente_responsable")
                if id_resp_db:
                    res_resp = supabase.table("clientes").select("nombre").eq("id", id_resp_db).execute()
                    if res_resp.data: responsable_ini = res_resp.data[0]["nombre"]

                id_ref_db = hab_editar.get("id_referente")
                if id_ref_db:
                    res_ref = supabase.table("clientes").select("nombre").eq("id", id_ref_db).execute()
                    if res_ref.data: referente_ini = res_ref.data[0]["nombre"]
        except Exception as e:
            print(f"Aviso precargando datos de habitación: {e}")

        opciones_tarifas = list(mapa_tarifas_grupo.keys())

        modal = ctk.CTkToplevel(self)
        modal.title("Editar Habitación" if es_edicion else f"Nueva Habitación — {grupo['nombre']}")
        modal.geometry("720x760")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 360
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 380
        modal.geometry(f"720x760+{max(0, x)}+{max(0, y)}")

        header = ctk.CTkFrame(modal, height=64, fg_color="#101C16", corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        lbl_tit_h = ctk.CTkLabel(header, text="Datos del Titular y Costo", font=GestorFuentes.fuente_titulo(size=18, weight="bold"), text_color="#F0FDF4")
        lbl_tit_h.pack(side="left", padx=24)
        lbl_paso_h = ctk.CTkLabel(header, text="Paso 1 de 3", font=GestorFuentes.fuente_texto(size=13), text_color="#EAB308")
        lbl_paso_h.pack(side="right", padx=24)

        body_h = ctk.CTkFrame(modal, fg_color="#080E0B", corner_radius=0)
        body_h.pack(fill="both", expand=True)

        pags_h = [ctk.CTkFrame(body_h, fg_color="transparent") for _ in range(3)]
        campos = {}

        def _input_wiz_h(parent, label, clave, val_def="", placeholder=""):
            f = ctk.CTkFrame(parent, fg_color="transparent")
            f.pack(fill="x", padx=38, pady=4)
            ctk.CTkLabel(f, text=label, font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
            e = ctk.CTkEntry(f, height=36, placeholder_text=placeholder, fg_color="#09110D", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            e.pack(fill="x", pady=(2, 0))
            if val_def is not None and str(val_def) != "": e.insert(0, str(val_def))
            campos[clave] = e
            return e

        costo_def = hab_editar.get("costo_habitacion", 0.0) if es_edicion else (float(raw_g.get("tarifa_adulto") or 0) * 2)
        abono_def = hab_editar.get("monto_abonado", 0.0) if es_edicion else 0.0

        lim_grupo_raw = raw_g.get("fecha_limite_pago_clientes") if SessionManager.es_admin() else None
        if not lim_grupo_raw and SessionManager.es_admin() and "[LIMITE_CLIENTES:" in str(raw_g.get("notas", "")):
            match_lim = re.search(r"\[LIMITE_CLIENTES:\s*([^\]]+)\]", str(raw_g.get("notas", "")))
            if match_lim:
                lim_grupo_raw = match_lim.group(1).strip()

        fecha_lim_raw = hab_editar.get("fecha_limite_pago", lim_grupo_raw or "") if es_edicion else (lim_grupo_raw or "")
        fecha_lim_def = Utilidades.db_to_str_date(fecha_lim_raw) if fecha_lim_raw else Utilidades.calcular_fecha_limite_pago(Utilidades.db_to_str_date(raw_g.get("fecha_entrada", "")))

        # Paso 1
        ctk.CTkLabel(pags_h[0], text="1. Nombre del Titular *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w", padx=38, pady=(4, 0))
        ent_titular = GoogleAutocompleteEntry(pags_h[0], placeholder_text="Buscar cliente o escribir nuevo...")
        ent_titular.pack(fill="x", padx=38, pady=(2, 4))
        ent_titular.insertar_silencioso(hab_editar.get("titular", "") if es_edicion else "")
        campos["titular"] = ent_titular

        f_contacto_tit = ctk.CTkFrame(pags_h[0], fg_color="transparent")
        f_contacto_tit.pack(fill="x", padx=38, pady=4)
        f_contacto_tit.grid_columnconfigure((0, 1), weight=1)

        box_tel = ctk.CTkFrame(f_contacto_tit, fg_color="transparent")
        box_tel.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_tel, text="2. Teléfono del Titular", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_tel_tit = ctk.CTkEntry(box_tel, height=36, placeholder_text="Ej. 33 1234 5678", fg_color="#09110D", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
        ent_tel_tit.pack(fill="x", pady=(2, 0))
        if tel_titular_ini: ent_tel_tit.insert(0, tel_titular_ini)
        campos["telefono_titular"] = ent_tel_tit

        box_cor = ctk.CTkFrame(f_contacto_tit, fg_color="transparent")
        box_cor.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_cor, text="3. Correo Electrónico", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_correo_tit = ctk.CTkEntry(box_cor, height=36, placeholder_text="ejemplo@correo.com", fg_color="#09110D", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
        ent_correo_tit.pack(fill="x", pady=(2, 0))
        if correo_titular_ini: ent_correo_tit.insert(0, correo_titular_ini)
        campos["correo_titular"] = ent_correo_tit

        def _rellenar_contacto_cliente(cli_info):
            ent_tel_tit.delete(0, 'end')
            ent_correo_tit.delete(0, 'end')
            if cli_info[1]:
                tels = cli_info[1].split("|")
                ent_tel_tit.insert(0, tels[0].strip())
            if cli_info[2]: ent_correo_tit.insert(0, cli_info[2])

        ent_titular.on_select_callback = _rellenar_contacto_cliente

        ctk.CTkLabel(pags_h[0], text="4. Responsable del Pago (Opcional):", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w", padx=38, pady=(4, 0))
        ent_responsable = GoogleAutocompleteEntry(pags_h[0], placeholder_text="Mismo que el titular si se deja en blanco...")
        ent_responsable.pack(fill="x", padx=38, pady=(2, 4))
        if responsable_ini: ent_responsable.insertar_silencioso(responsable_ini)
        campos["responsable"] = ent_responsable

        ctk.CTkLabel(pags_h[0], text="5. Referido por / Promotor (Opcional):", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w", padx=38, pady=(4, 0))
        ent_referente = GoogleAutocompleteEntry(pags_h[0], tabla="clientes", cols="nombre", placeholder_text="Busca al promotor...")
        ent_referente.pack(fill="x", padx=38, pady=(2, 4))
        if referente_ini: ent_referente.insertar_silencioso(referente_ini)
        campos["referente"] = ent_referente

        f_fila_tipo = ctk.CTkFrame(pags_h[0], fg_color="transparent")
        f_fila_tipo.pack(fill="x", padx=38, pady=4)
        f_fila_tipo.grid_columnconfigure((0, 1), weight=1)

        box_th = ctk.CTkFrame(f_fila_tipo, fg_color="transparent")
        box_th.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_th, text="6. Tipo de Habitación *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        cmb_tipo_hab = ctk.CTkOptionMenu(box_th, values=["Individual", "Doble", "Triple", "Cuádruple", "Familiar"], height=36, fg_color="#09110D", button_color="#182B21", button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=13))
        cmb_tipo_hab.pack(fill="x", pady=(2, 0))
        th_actual = hab_editar.get("tipo_habitacion", "Doble") if es_edicion else "Doble"
        cmb_tipo_hab.set(th_actual)

        box_tt = ctk.CTkFrame(f_fila_tipo, fg_color="transparent")
        box_tt.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_tt, text="7. Tarifa Aplicada *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        tt_actual = hab_editar.get("tipo_tarifa", "Tarifa Normal") if es_edicion else "Tarifa Normal"
        if tt_actual and tt_actual not in opciones_tarifas: opciones_tarifas.append(tt_actual)
        cmb_tipo_tarifa = ctk.CTkOptionMenu(box_tt, values=opciones_tarifas, height=36, fg_color="#09110D", button_color="#182B21", button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=13))
        cmb_tipo_tarifa.pack(fill="x", pady=(2, 0))
        cmb_tipo_tarifa.set(tt_actual if tt_actual else "Tarifa Normal")

        f_asesor = ctk.CTkFrame(pags_h[0], fg_color="transparent")
        f_asesor.pack(fill="x", padx=38, pady=4)
        ctk.CTkLabel(f_asesor, text="8. Asesor Asignado *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            asesor_actual = SessionManager.nombre_asesor
            lista_asesores_despliegue = [asesor_actual]
        else:
            asesor_actual = hab_editar.get("asesor", lista_asesores[0]) if es_edicion else lista_asesores[0]
            if asesor_actual and asesor_actual not in lista_asesores:
                lista_asesores = [asesor_actual] + lista_asesores
            lista_asesores_despliegue = lista_asesores

        cmb_asesor = ctk.CTkOptionMenu(
            f_asesor,
            values=lista_asesores_despliegue,
            height=36,
            fg_color="#09110D",
            button_color="#182B21",
            button_hover_color="#1E3529",
            font=GestorFuentes.fuente_texto(size=13)
        )
        cmb_asesor.pack(fill="x", pady=(2, 0))
        cmb_asesor.set(asesor_actual)

        if SessionManager.es_asesor():
            cmb_asesor.configure(state="disabled")
        else:
            cmb_asesor.configure(state="normal")

        campos["asesor"] = cmb_asesor

        # Paso 2
        scroll_pasajeros = ctk.CTkScrollableFrame(pags_h[1], fg_color="transparent")
        scroll_pasajeros.pack(fill="both", expand=True, padx=16, pady=4)
        lista_adultos_widgets = []
        lista_ninos_widgets = []

        card_adultos = ctk.CTkFrame(scroll_pasajeros, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        card_adultos.pack(fill="x", padx=20, pady=(6, 12))
        top_ad = ctk.CTkFrame(card_adultos, fg_color="transparent")
        top_ad.pack(fill="x", padx=16, pady=(10, 4))
        ctk.CTkLabel(top_ad, text="1. Acompañantes Adultos", font=GestorFuentes.fuente_titulo(size=14, weight="bold"), text_color="#F0FDF4").pack(side="left")

        cont_filas_adultos = ctk.CTkFrame(card_adultos, fg_color="transparent")
        cont_filas_adultos.pack(fill="x", padx=16, pady=(0, 10))

        def _agregar_fila_adulto(nom_val=""):
            fila = ctk.CTkFrame(cont_filas_adultos, fg_color="transparent")
            fila.pack(fill="x", pady=3)
            num_idx = len(lista_adultos_widgets) + 1
            lbl_num = ctk.CTkLabel(fila, text=f"Adulto #{num_idx}", width=75, anchor="w", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#EAB308")
            lbl_num.pack(side="left", padx=(0, 4))
            ent_nom = ctk.CTkEntry(fila, placeholder_text="Nombre completo del adulto", height=34, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_nom.pack(side="left", fill="x", expand=True, padx=4)
            if nom_val: ent_nom.insert(0, nom_val)
            info_w = {"frame": fila, "entry_nombre": ent_nom, "lbl_num": lbl_num}

            def _quitar_adulto():
                if info_w in lista_adultos_widgets: lista_adultos_widgets.remove(info_w)
                fila.destroy()
                for idx_r, w_rest in enumerate(lista_adultos_widgets, start=1): w_rest["lbl_num"].configure(text=f"Adulto #{idx_r}")

            ctk.CTkButton(fila, text="✕", width=30, height=30, corner_radius=6, fg_color="#991B1B", hover_color="#B91C1C", command=_quitar_adulto).pack(side="left", padx=(4, 0))
            lista_adultos_widgets.append(info_w)

        ctk.CTkButton(top_ad, text="+ Acompañante", width=140, height=30, corner_radius=6, fg_color="#065F46", hover_color="#047857", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _agregar_fila_adulto("")).pack(side="right")

        card_ninos = ctk.CTkFrame(scroll_pasajeros, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        card_ninos.pack(fill="x", padx=20, pady=6)
        top_ni = ctk.CTkFrame(card_ninos, fg_color="transparent")
        top_ni.pack(fill="x", padx=16, pady=(10, 2))
        ctk.CTkLabel(top_ni, text="2. Juniors, Menores e Infantes (Por Edad)", font=GestorFuentes.fuente_titulo(size=14, weight="bold"), text_color="#EAB308").pack(side="left")

        ctk.CTkLabel(card_ninos, text=f"Infante (0 a {edad_max_inf} años) | Menor ({edad_max_inf + 1} a {edad_max_men} años) | Junior ({edad_max_men + 1} a {edad_max_jr} años)", font=GestorFuentes.fuente_texto(size=12), text_color="#6B8E7B").pack(anchor="w", padx=16, pady=(0, 6))

        cont_filas_ninos = ctk.CTkFrame(card_ninos, fg_color="transparent")
        cont_filas_ninos.pack(fill="x", padx=16, pady=(0, 10))

        def _agregar_fila_nino_auto(nom_val="", edad_val="", cat_origen="menor"):
            fila = ctk.CTkFrame(cont_filas_ninos, fg_color="transparent")
            fila.pack(fill="x", pady=3)
            ent_nom = ctk.CTkEntry(fila, placeholder_text="Nombre completo", height=34, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_nom.pack(side="left", fill="x", expand=True, padx=(0, 5))
            if nom_val: ent_nom.insert(0, nom_val)

            ent_ed = ctk.CTkEntry(fila, placeholder_text="Edad", width=70, height=34, justify="center", fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_ed.pack(side="left", padx=4)
            if edad_val != "": ent_ed.insert(0, str(edad_val))

            lbl_badge_cat = ctk.CTkLabel(fila, text="Escribe edad", width=90, height=28, corner_radius=5, fg_color="#13241C", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=11, weight="bold"))
            lbl_badge_cat.pack(side="left", padx=4)

            info_nino = {"frame": fila, "entry_nombre": ent_nom, "entry_edad": ent_ed, "lbl_badge": lbl_badge_cat, "categoria_origen": cat_origen}

            def _actualizar_etiqueta_edad(_event=None):
                ed_str = ent_ed.get().strip()
                if not ed_str: return
                cat = self._clasificar_por_edad(ed_str, edad_max_inf, edad_max_men, fallback=cat_origen)
                if cat == "infante": lbl_badge_cat.configure(text="Infante", fg_color="#065F46", text_color="#BFDBFE")
                elif cat == "menor": lbl_badge_cat.configure(text="Menor", fg_color="#854D0E", text_color="#FEF08A")
                else: lbl_badge_cat.configure(text="Junior", fg_color="#065F46", text_color="#D1FAE5")

            ent_ed.bind("<KeyRelease>", _actualizar_etiqueta_edad)
            _actualizar_etiqueta_edad()

            def _quitar_nino():
                if info_nino in lista_ninos_widgets: lista_ninos_widgets.remove(info_nino)
                fila.destroy()

            ctk.CTkButton(fila, text="✕", width=30, height=30, corner_radius=6, fg_color="#991B1B", hover_color="#B91C1C", command=_quitar_nino).pack(side="left", padx=(4, 0))
            lista_ninos_widgets.append(info_nino)

        ctk.CTkButton(top_ni, text="+ Menor / Jr / Inf", width=155, height=30, corner_radius=6, fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _agregar_fila_nino_auto("", "", "menor")).pack(side="right")

        acomp_ini = self._desglosar_cadena_pasajeros(hab_editar.get("acompanantes", "") if es_edicion else "", con_edad=False)
        if not es_edicion and not acomp_ini: acomp_ini = [{"nombre": ""}]
        for ad_item in acomp_ini: _agregar_fila_adulto(ad_item.get("nombre", ""))

        if es_edicion:
            for n_item in (self._desglosar_cadena_pasajeros(hab_editar.get("juniors", ""), con_edad=True, categoria_fija="junior") +
                           self._desglosar_cadena_pasajeros(hab_editar.get("menores", ""), con_edad=True, categoria_fija="menor") +
                           self._desglosar_cadena_pasajeros(hab_editar.get("infantes", ""), con_edad=True, categoria_fija="infante")):
                _agregar_fila_nino_auto(n_item.get("nombre", ""), n_item.get("edad", ""), n_item.get("categoria_origen", "menor"))

        # Paso 3
        f_costos_resumen = ctk.CTkFrame(pags_h[2], fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        f_costos_resumen.pack(fill="x", padx=38, pady=6)
        ctk.CTkLabel(f_costos_resumen, text="Cálculo Automático del Costo Total", font=GestorFuentes.fuente_titulo(size=14, weight="bold"), text_color="#EAB308").pack(anchor="w", padx=16, pady=(10, 4))

        f_cs_sub = ctk.CTkFrame(f_costos_resumen, fg_color="transparent")
        f_cs_sub.pack(fill="x", padx=16, pady=(0, 10))
        f_cs_sub.grid_columnconfigure((0, 1), weight=1)

        b_c_tot = ctk.CTkFrame(f_cs_sub, fg_color="transparent")
        b_c_tot.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(b_c_tot, text="Costo Total ($):", font=GestorFuentes.fuente_texto(size=13)).pack(anchor="w")
        ent_costo_auto = ctk.CTkEntry(b_c_tot, height=36, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_titulo(size=15, weight="bold"), text_color="#34D399")
        ent_costo_auto.pack(fill="x", pady=(2, 0))
        ent_costo_auto.insert(0, str(costo_def))
        campos["costo_habitacion"] = ent_costo_auto

        b_c_abo = ctk.CTkFrame(f_cs_sub, fg_color="transparent")
        b_c_abo.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(b_c_abo, text="Monto Abonado ($):", font=GestorFuentes.fuente_texto(size=13)).pack(anchor="w")
        ent_abono_auto = ctk.CTkEntry(b_c_abo, height=36, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=14))
        ent_abono_auto.pack(fill="x", pady=(2, 0))
        ent_abono_auto.insert(0, str(abono_def))
        if es_edicion:
            ent_abono_auto.configure(state="readonly", fg_color="#101C16", text_color="#34D399")
        campos["monto_abonado"] = ent_abono_auto

        def _calcular_costo_automatico():
            nom_t = cmb_tipo_tarifa.get()
            precios = mapa_tarifas_grupo.get(nom_t) or mapa_tarifas_grupo.get("Tarifa Normal")
            if not precios: return

            n_adultos = 1 + len(lista_adultos_widgets)
            n_juniors = sum(1 for w in lista_ninos_widgets if self._clasificar_por_edad(w["entry_edad"].get().strip(), edad_max_inf, edad_max_men, w.get("categoria_origen", "menor")) == "junior")
            n_menores = sum(1 for w in lista_ninos_widgets if self._clasificar_por_edad(w["entry_edad"].get().strip(), edad_max_inf, edad_max_men, w.get("categoria_origen", "menor")) == "menor")
            n_infantes = sum(1 for w in lista_ninos_widgets if self._clasificar_por_edad(w["entry_edad"].get().strip(), edad_max_inf, edad_max_men, w.get("categoria_origen", "menor")) == "infante")

            total_calc = (n_adultos * precios["adulto"]) + (n_juniors * precios["junior"]) + (n_menores * precios["menor"]) + (n_infantes * precios["infante"])
            ent_costo_auto.delete(0, "end")
            ent_costo_auto.insert(0, f"{total_calc:.2f}")
            _actualizar_plan_grupo_ui()

        ctk.CTkButton(f_costos_resumen, text="⚡ Recalcular Costo", height=32, corner_radius=6, fg_color="#065F46", hover_color="#047857", text_color="#D1FAE5", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=_calcular_costo_automatico).pack(fill="x", padx=16, pady=(0, 10))

        f_plan_grupo = ctk.CTkFrame(pags_h[2], fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        f_plan_grupo.pack(fill="x", padx=38, pady=6)

        f_pl_sub = ctk.CTkFrame(f_plan_grupo, fg_color="transparent")
        f_pl_sub.pack(fill="x", padx=16, pady=10)
        f_pl_sub.grid_columnconfigure(0, weight=1)
        f_pl_sub.grid_columnconfigure(1, weight=2)

        b_fr = ctk.CTkFrame(f_pl_sub, fg_color="transparent")
        b_fr.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkLabel(b_fr, text="Frecuencia de Abonos:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#EAB308").pack(anchor="w")

        frec_opciones = ["Único / Al Límite", "Semanal", "Quincenal", "Mensual"]
        frec_hab_def = hab_editar.get("frecuencia_pago") or "Único / Al Límite" if es_edicion else "Único / Al Límite"

        if not es_edicion and responsable_ini:
            habs_resp = [h for h in self.habitaciones_por_grupo.get(gid, []) if (h.get('id_cliente_responsable') or h.get('id_cliente')) and h.get("frecuencia_pago")]
            if habs_resp: frec_hab_def = habs_resp[0].get("frecuencia_pago")

        cmb_frecuencia = ctk.CTkOptionMenu(b_fr, values=frec_opciones, height=34, fg_color="#080E0B", button_color="#182B21", button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=12))
        cmb_frecuencia.pack(fill="x", pady=(2, 0))
        cmb_frecuencia.set(frec_hab_def)
        campos["frecuencia_pago"] = cmb_frecuencia

        b_badge = ctk.CTkFrame(f_pl_sub, fg_color="#064E3B", corner_radius=6, border_width=1, border_color="#047857")
        b_badge.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        lbl_plan_cuota = ctk.CTkLabel(b_badge, text="Calculando plan...", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#34D399")
        lbl_plan_cuota.pack(expand=True, padx=10, pady=6)

        def _actualizar_plan_grupo_ui(_event=None):
            try:
                c_val = float(str(ent_costo_auto.get()).replace(",", "").replace("$", "").strip() or 0.0)
                a_val = float(str(ent_abono_auto.get()).replace(",", "").replace("$", "").strip() or 0.0)
                s_pdt = max(0.0, c_val - a_val)
                f_lim = campos["fecha_limite_pago"].get().strip() if "fecha_limite_pago" in campos else ""
                f_frec = cmb_frecuencia.get()

                cuota, n_pagos, f_prox, _ = Utilidades.calcular_plan_pagos(s_pdt, None, f_lim, f_frec)

                if s_pdt <= 0.01:
                    lbl_plan_cuota.configure(text="Habitación liquidada", text_color="#34D399")
                elif f_frec == "Único / Al Límite":
                    lbl_plan_cuota.configure(text=f"Pago único al límite: ${s_pdt:,.2f}", text_color="#F0FDF4")
                else:
                    lbl_plan_cuota.configure(text=f"Plan: {n_pagos} pagos de ${cuota:,.2f} ({f_frec}) | Próx: {f_prox.strftime('%d/%m/%Y')}", text_color="#EAB308")
            except Exception:
                lbl_plan_cuota.configure(text="Ingresa tarifa y fechas válidas", text_color="#6B8E7B")

        cmb_frecuencia.configure(command=lambda e: _actualizar_plan_grupo_ui())
        ent_costo_auto.bind("<KeyRelease>", lambda e: _actualizar_plan_grupo_ui(), add="+")
        ent_abono_auto.bind("<KeyRelease>", lambda e: _actualizar_plan_grupo_ui(), add="+")

        _input_wiz_h(pags_h[2], "2. Fecha Límite Liquidación Clientes (DD/MM/YYYY)", "fecha_limite_pago", fecha_lim_def, "DD/MM/AAAA (Ej. 19/08/2026)")
        campos["fecha_limite_pago"].bind("<KeyRelease>", lambda e: _actualizar_plan_grupo_ui(), add="+")

        _input_wiz_h(pags_h[2], "3. Notas de la Habitación (Opcional)", "notas", hab_editar.get("notas", "") if es_edicion else "")

        footer = ctk.CTkFrame(modal, height=58, fg_color="#101C16", corner_radius=0)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        estado_h = {"paso": 0}
        titulos_h = [
            "Titular, Contacto, Responsable, Referente y Asesor",
            "Acompañantes y Clasificación por Edad",
            "Costo, Abono, Plan de Pagos y Notas",
        ]

        def _guardar_hab_final():
            titular = getattr(campos["titular"], "get_text", getattr(campos["titular"], "get", lambda: ""))().strip()
            tel_titular = campos["telefono_titular"].get().strip()
            correo_titular = campos["correo_titular"].get().strip()
            resp_str = getattr(campos["responsable"], "get_text", getattr(campos["responsable"], "get", lambda: ""))().strip()
            ref_str = getattr(campos["referente"], "get_text", getattr(campos["referente"], "get", lambda: ""))().strip()

            if not titular:
                messagebox.showwarning("Dato requerido", "Ingresa el nombre del titular de la habitación.")
                _ir_paso_h(0)
                return

            try:
                costo = float(str(campos["costo_habitacion"].get()).replace(",", "").replace("$", "").strip() or 0)
                if es_edicion:
                    abonado = float(hab_editar.get("monto_abonado") or 0.0)
                else:
                    abonado = float(str(campos["monto_abonado"].get()).replace(",", "").replace("$", "").strip() or 0)
            except ValueError:
                messagebox.showwarning("Importes inválidos", "Verifica que el costo y el abono sean numéricos.")
                _ir_paso_h(2)
                return

            desc_ref_actual = float(hab_editar.get("descuento_referidos") or 0.0) if es_edicion else 0.0
            saldo = max(0.0, (costo - desc_ref_actual) - abonado)
            estado_pago = "Liquidado" if saldo <= 0.01 else f"${saldo:,.2f} Pdt."
            hoy_str = datetime.now().strftime("%Y-%m-%d")

            acomp_str = self._empaquetar_filas_adultos(lista_adultos_widgets)
            juniors_str, menores_str, infantes_str = self._empaquetar_menores_clasificados(lista_ninos_widgets, edad_max_inf, edad_max_men)

            id_resp_final = Utilidades.verificar_o_crear_cliente(resp_str, "", "") if resp_str else None
            id_ref_final = Utilidades.verificar_o_crear_cliente(ref_str, "", "") if ref_str else None

            f_lim_str = campos["fecha_limite_pago"].get().strip()
            f_lim_db = Utilidades.str_to_db_date(f_lim_str) if f_lim_str else None
            frecuencia_pactada = cmb_frecuencia.get().strip()

            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                asesor_asignado_final = SessionManager.nombre_asesor
            else:
                asesor_asignado_final = cmb_asesor.get().strip() or "Asesor 1"

            payload_h = {
                "id_grupo": gid,
                "titular": titular,
                "id_cliente_responsable": id_resp_final,
                "id_referente": id_ref_final,
                "tipo_habitacion": cmb_tipo_hab.get().strip() or "Doble",
                "tipo_tarifa": cmb_tipo_tarifa.get().strip() or "Tarifa Normal",
                "asesor": asesor_asignado_final,
                "acompanantes": acomp_str,
                "juniors": juniors_str,
                "menores": menores_str,
                "infantes": infantes_str,
                "costo_habitacion": costo,
                "monto_abonado": abonado,
                "saldo_pendiente": saldo,
                "estado_pago": estado_pago,
                "fecha_limite_pago": f_lim_db,
                "fecha_liquidacion": f_lim_db,
                "notas": campos["notas"].get().strip(),
                "frecuencia_pago": frecuencia_pactada
            }

            if SessionManager.es_admin():
                payload_h["operadora"] = raw_g.get("operadora", "")
                payload_h["folio"] = raw_g.get("folio", "")

            try:
                import json
                import subprocess

                id_hab_guardada = None
                id_cli = None
                folio_pago_generado = None
                reserva_str_snap = ""
                saldo_pdt_recibo = saldo

                def _guardar_hab_db_seguro(payload_guardar):
                    try:
                        if es_edicion and hab_editar.get("id"):
                            return supabase.table("habitaciones").update(payload_guardar).eq("id", hab_editar["id"]).execute()
                        else:
                            return supabase.table("habitaciones").insert(payload_guardar).execute()
                    except Exception as e_bd:
                        if "frecuencia_pago" in str(e_bd):
                            payload_guardar.pop("frecuencia_pago", None)
                            if es_edicion and hab_editar.get("id"):
                                return supabase.table("habitaciones").update(payload_guardar).eq("id", hab_editar["id"]).execute()
                            else:
                                return supabase.table("habitaciones").insert(payload_guardar).execute()
                        raise e_bd

                if es_edicion and hab_editar.get("id"):
                    id_hab_guardada = hab_editar["id"]
                    id_cli = hab_editar.get("id_cliente")
                    if id_cli:
                        datos_upd_cli = {"nombre": titular}
                        if tel_titular: datos_upd_cli["telefono"] = tel_titular
                        if correo_titular: datos_upd_cli["correo"] = correo_titular
                        supabase.table("clientes").update(datos_upd_cli).eq("id", id_cli).execute()
                    else:
                        id_cli = Utilidades.verificar_o_crear_cliente(titular, tel_titular, correo_titular)

                    payload_h["id_cliente"] = id_cli
                    if hab_editar.get("id_referente") and not id_ref_final:
                        Utilidades.revertir_referido_habitacion(id_hab_guardada)

                    _guardar_hab_db_seguro(payload_h)
                else:
                    res_cli = supabase.table("clientes").select("id, puntos, puntos_historicos, telefono, correo, asesor_asignado").ilike("nombre", titular).execute()
                    puntos_nuevos = int(costo // 1000)
                    if res_cli.data:
                        id_cli = res_cli.data[0]["id"]
                        pts_act = int(res_cli.data[0].get("puntos") or 0) + puntos_nuevos
                        pts_hist = int(res_cli.data[0].get("puntos_historicos") or 0) + puntos_nuevos
                        upd_cli = {"puntos": pts_act, "puntos_historicos": pts_hist}
                        if tel_titular: upd_cli["telefono"] = tel_titular
                        if correo_titular: upd_cli["correo"] = correo_titular
                        if not res_cli.data[0].get("asesor_asignado"):
                            upd_cli["asesor_asignado"] = SessionManager.nombre_asesor or asesor_asignado_final
                        try:
                            supabase.table("clientes").update(upd_cli).eq("id", id_cli).execute()
                        except Exception as ex_u:
                            if "asesor_asignado" in str(ex_u):
                                upd_cli.pop("asesor_asignado", None)
                                supabase.table("clientes").update(upd_cli).eq("id", id_cli).execute()
                            else:
                                raise
                    else:
                        nuevo_cli_data = {
                            "nombre": titular,
                            "telefono": tel_titular,
                            "correo": correo_titular,
                            "puntos": puntos_nuevos,
                            "puntos_historicos": puntos_nuevos,
                            "fecha_registro": hoy_str,
                            "nivel_calculado": "Bronce",
                            "nivel_referidor": "Inicial",
                            "asesor_asignado": SessionManager.nombre_asesor or asesor_asignado_final,
                        }
                        try:
                            ins_c = supabase.table("clientes").insert(nuevo_cli_data).execute()
                        except Exception as ex_c:
                            if "asesor_asignado" in str(ex_c):
                                nuevo_cli_data.pop("asesor_asignado", None)
                                ins_c = supabase.table("clientes").insert(nuevo_cli_data).execute()
                            else:
                                raise
                        id_cli = ins_c.data[0]["id"]

                    payload_h["id_cliente"] = id_cli
                    payload_h["fecha_reserva"] = hoy_str
                    payload_h["fecha_ultimo_abono"] = hoy_str if abonado > 0 else "Sin abonos"
                    res_ins_hab = _guardar_hab_db_seguro(payload_h)
                    id_hab_guardada = res_ins_hab.data[0]["id"] if res_ins_hab.data else None

                    if puntos_nuevos > 0 and id_hab_guardada:
                        Utilidades.registrar_movimiento_puntos(id_cli, puntos_nuevos, f"Reserva en Grupo {grupo['nombre']}", id_habitacion=id_hab_guardada)

                    if abonado > 0.0 and id_hab_guardada:
                        try:
                            id_pagador = id_resp_final if id_resp_final else id_cli
                            nombre_pagador = resp_str if resp_str else titular

                            if id_pagador:
                                try:
                                    res_cli_p = supabase.table("clientes").select("nombre").eq("id", id_pagador).execute()
                                    if res_cli_p.data and res_cli_p.data[0].get("nombre"):
                                        nombre_pagador = res_cli_p.data[0]["nombre"].strip()
                                except Exception: pass

                            cols_agrup = "id, titular, costo_habitacion, monto_abonado, saldo_pendiente, acompanantes, juniors, menores, infantes"
                            res_agrup = supabase.table("habitaciones").select(cols_agrup).eq("id_grupo", gid).or_(f"id_cliente_responsable.eq.{id_pagador},id_cliente.eq.{id_pagador}").execute()
                            habs_grupo_pagador = res_agrup.data or [{"saldo_pendiente": saldo, "acompanantes": acomp_str, "juniors": juniors_str, "menores": menores_str, "infantes": infantes_str}]

                            saldo_total_consolidado = sum(float(h.get("saldo_pendiente", 0.0) or 0.0) for h in habs_grupo_pagador)
                            saldo_pdt_recibo = saldo_total_consolidado

                            tot_ad = sum(1 + (len([x for x in (h.get("acompanantes") or "").split(",") if x.strip()]) if h.get("acompanantes") else 0) for h in habs_grupo_pagador)
                            tot_jr = sum(len([x for x in (h.get("juniors") or "").split(",") if x.strip()]) for h in habs_grupo_pagador)
                            tot_mn = sum(len([x for x in (h.get("menores") or "").split(",") if x.strip()]) for h in habs_grupo_pagador)
                            tot_inf = sum(len([x for x in (h.get("infantes") or "").split(",") if x.strip()]) for h in habs_grupo_pagador)

                            pax_parts = [f"{tot_ad} Adulto(s)"]
                            if tot_jr > 0: pax_parts.append(f"{tot_jr} Junior(s)")
                            if tot_mn > 0: pax_parts.append(f"{tot_mn} Menor(es)")
                            if tot_inf > 0: pax_parts.append(f"{tot_inf} Infante(s)")

                            f_in_str = Utilidades.db_to_str_date(raw_g.get("fecha_entrada")) if raw_g.get("fecha_entrada") else ""
                            f_out_str = Utilidades.db_to_str_date(raw_g.get("fecha_salida")) if raw_g.get("fecha_salida") else ""
                            f_viaje = f"Del {f_in_str} al {f_out_str}" if f_in_str and f_out_str else "Fechas por confirmar"

                            hotel_dest = raw_g.get("hotel") or raw_g.get("nombre_grupo") or grupo["nombre"]
                            nom_grupo_fmt = raw_g.get("nombre_grupo") or grupo["nombre"]
                            hot_str = f"Grupo: {nom_grupo_fmt} ({hotel_dest})" if hotel_dest and hotel_dest != nom_grupo_fmt else f"Grupo: {nom_grupo_fmt}"

                            prefijo_tit = f"Cuenta Agrupada: {nombre_pagador}" if len(habs_grupo_pagador) > 1 or (id_resp_final and id_resp_final != id_cli) else f"Titular: {nombre_pagador}"
                            reserva_str_snap = f"{prefijo_tit} | {hot_str} | Viaje: {f_viaje} | Pax Totales: {', '.join(pax_parts)}"
                            snapshot_json = json.dumps({
                                "reserva_str": reserva_str_snap,
                                "saldo_pdt": saldo_total_consolidado,
                                "asesor": payload_h["asesor"],
                                "pagador_nombre": nombre_pagador,
                                "frecuencia_pago": frecuencia_pactada
                            })

                            folio_pago_generado = Utilidades.generar_folio_inteligente("Ingreso")
                            usuario_reg = f"{SessionManager.nombre_asesor or 'Sistema'} ({SessionManager.username or 'n/a'})"
                            payload_pago_g = {
                                "folio": folio_pago_generado,
                                "tipo": "Ingreso",
                                "modalidad": "Grupal",
                                "id_habitacion": id_hab_guardada,
                                "id_grupo": gid,
                                "id_cliente_pagador": id_pagador,
                                "concepto": "Abono Inicial / Anticipo de Habitación",
                                "cantidad": abonado,
                                "fecha": hoy_str,
                                "forma_pago": "Efectivo",
                                "recibo_snapshot": snapshot_json,
                                "usuario_registro": usuario_reg,
                            }
                            for _ in range(3):
                                try:
                                    supabase.table("pagos").insert(payload_pago_g).execute()
                                    break
                                except Exception as ex_pg:
                                    err_pg = str(ex_pg)
                                    if "usuario_registro" in err_pg:
                                        payload_pago_g.pop("usuario_registro", None)
                                        continue
                                    if "id_cliente_pagador" in err_pg:
                                        payload_pago_g.pop("id_cliente_pagador", None)
                                        continue
                                    raise
                        except Exception as e_pago:
                            print(f"Error registrando abono en pagos: {e_pago}")

                Utilidades.sincronizar_descuentos_grupo(gid)
                CacheManager.invalidar_todo_operativo()

                try: modal.grab_release()
                except Exception: pass
                modal.destroy()

                def _refrescar_ui_grupo():
                    if not self.winfo_exists():
                        return
                    try:
                        cols_h = "*" if SessionManager.es_admin() else self.COLS_HABITACIONES_ASESOR
                        q_ref = supabase.table("habitaciones").select(cols_h).eq("id_grupo", gid)
                        if not SessionManager.es_admin() and SessionManager.nombre_asesor:
                            q_ref = q_ref.eq("asesor", SessionManager.nombre_asesor)
                        res_habs = q_ref.order("id", desc=False).execute()
                        self.habitaciones_por_grupo[gid] = res_habs.data or []
                        grupo["ocupadas"] = len(self.habitaciones_por_grupo[gid])
                        grupo["disponibles"] = max(0, grupo["total_hab"] - grupo["ocupadas"])
                        self.abrir_detalle_grupo(grupo, reiniciar_pag_hab=False)
                    except Exception as e_ui:
                        print(f"Error refrescando vista grupo: {e_ui}")

                self.after(50, _refrescar_ui_grupo)

                if folio_pago_generado:
                    if messagebox.askyesno(
                        "Recibo Oficial de Pago",
                        f"Se registró el abono con Folio {folio_pago_generado}.\nSaldo de la cuenta: ${saldo_pdt_recibo:,.2f}\n\n¿Deseas generar y abrir el Recibo Oficial en PDF ahora?"
                    ):
                        def _generar_y_abrir_pdf_grupo():
                            try:
                                f_fmt = Utilidades.db_to_str_date(hoy_str)
                                pdf_path = Utilidades.generar_recibo_pdf(
                                    folio=folio_pago_generado, fecha=f_fmt, reserva_str=reserva_str_snap,
                                    suma_num=abonado, concepto="Abono Inicial / Anticipo de Habitación",
                                    forma_pago="Efectivo", saldo_pdt=saldo_pdt_recibo, asesor=payload_h["asesor"]
                                )
                                if pdf_path and os.path.exists(pdf_path):
                                    if sys.platform == "win32": os.startfile(pdf_path)
                                    elif sys.platform == "darwin": subprocess.call(["open", pdf_path])
                                    else: subprocess.call(["xdg-open", pdf_path])
                            except Exception as e_pdf:
                                print(f"Error abriendo recibo PDF de grupo: {e_pdf}")
                        threading.Thread(target=_generar_y_abrir_pdf_grupo, daemon=True).start()

            except Exception as e:
                messagebox.showerror("Error", f"No se pudo guardar la habitación:\n{e}")

        if es_edicion and hab_editar.get("id"):
            def _eliminar_hab():
                if not SessionManager.es_admin() and hab_editar.get("asesor") != SessionManager.nombre_asesor:
                    messagebox.showerror("Acceso Denegado", "No tienes permisos para eliminar esta habitación.", parent=modal)
                    return

                id_eliminar = hab_editar["id"]
                try:
                    res_p = (
                        supabase.table("pagos")
                        .select("cantidad")
                        .eq("tipo", "Ingreso")
                        .eq("id_habitacion", id_eliminar)
                        .execute()
                    )
                    monto_pagos = sum(float(p.get("cantidad") or 0.0) for p in (res_p.data or []))

                    if monto_pagos > 0.01 and not SessionManager.es_admin():
                        messagebox.showerror(
                            "Acción Bloqueada por Seguridad",
                            f"Esta habitación tiene abonos activos por ${monto_pagos:,.2f}.\n"
                            "Un asesor no puede eliminar habitaciones con pagos registrados. Solicita autorización a un Administrador.",
                            parent=modal,
                        )
                        return

                    aviso_reversion = (
                        f"\n\n⚠️ Se revertirán y eliminarán pagos activos por un monto exacto de ${monto_pagos:,.2f}."
                        if monto_pagos > 0.01
                        else ""
                    )

                    if not messagebox.askyesno(
                        "Eliminar Habitación",
                        f"¿Eliminar la habitación de {hab_editar.get('titular')}?{aviso_reversion}",
                        parent=modal,
                    ):
                        return

                    FinanzasService.eliminar_entidad_operativa("habitacion", id_eliminar)

                    try: modal.grab_release()
                    except Exception: pass
                    modal.destroy()

                    def _recargar_tras_eliminar():
                        if not self.winfo_exists():
                            return
                        cols_h = "*" if SessionManager.es_admin() else self.COLS_HABITACIONES_ASESOR
                        q_ref = supabase.table("habitaciones").select(cols_h).eq("id_grupo", gid)
                        if not SessionManager.es_admin() and SessionManager.nombre_asesor:
                            q_ref = q_ref.eq("asesor", SessionManager.nombre_asesor)
                        res_habs = q_ref.order("id", desc=False).execute()
                        self.habitaciones_por_grupo[gid] = res_habs.data or []
                        grupo["ocupadas"] = len(self.habitaciones_por_grupo[gid])
                        grupo["disponibles"] = max(0, grupo["total_hab"] - grupo["ocupadas"])
                        self.abrir_detalle_grupo(grupo, reiniciar_pag_hab=False)

                    self.after(50, _recargar_tras_eliminar)
                except Exception as e:
                    messagebox.showerror("Error", f"No se pudo eliminar:\n{e}", parent=modal)

            ctk.CTkButton(footer, text="Eliminar", width=85, height=34, corner_radius=6, fg_color="#991B1B", hover_color="#B91C1C", font=GestorFuentes.fuente_titulo(size=12), command=_eliminar_hab).pack(side="left", padx=(18, 4), pady=12)

        btn_ant_h = ctk.CTkButton(footer, text="← Anterior", width=100, height=34, corner_radius=6, fg_color="#182B21", hover_color="#1E3529", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _ir_paso_h(estado_h["paso"] - 1))
        btn_ant_h.pack(side="left", padx=4, pady=12)
        btn_sig_h = ctk.CTkButton(footer, text="Siguiente →", width=130, height=34, corner_radius=6, fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", font=GestorFuentes.fuente_titulo(size=12, weight="bold"))
        btn_sig_h.pack(side="right", padx=(4, 18), pady=12)

        def _ir_paso_h(nuevo_p):
            if nuevo_p > estado_h["paso"] and estado_h["paso"] == 0:
                tit_val = getattr(campos["titular"], "get_text", getattr(campos["titular"], "get", lambda: ""))().strip()
                if not tit_val:
                    messagebox.showwarning("Campo obligatorio", "Ingresa el Nombre del Titular antes de avanzar.")
                    return
            for pf in pags_h: pf.pack_forget()
            estado_h["paso"] = max(0, min(2, nuevo_p))
            p = estado_h["paso"]
            pags_h[p].pack(fill="both", expand=True, pady=6)
            lbl_tit_h.configure(text=titulos_h[p])
            lbl_paso_h.configure(text=f"Paso {p + 1} de 3")
            btn_ant_h.configure(state="normal" if p > 0 else "disabled")
            if p == 2: _actualizar_plan_grupo_ui()
            if p < 2:
                btn_sig_h.configure(text="Siguiente →", fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", command=lambda: _ir_paso_h(p + 1))
            else:
                _calcular_costo_automatico()
                btn_sig_h.configure(text="Guardar Habitación ✓", fg_color="#065F46", hover_color="#047857", text_color="#D1FAE5", command=_guardar_hab_final)

        _ir_paso_h(0)


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaGrupos OpenTrip")
    root.geometry("1366x768")
    vista = VistaGrupos(root)
    vista.pack(fill="both", expand=True)
    vista.cargar_datos_inteligente()
    root.mainloop()