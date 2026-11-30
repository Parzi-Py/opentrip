# vistas/vista_clientes.py
import os
import re
import math
import threading
import tkinter as tk
from tkinter import messagebox
import tkinter.font as tkfont
from collections import Counter
from datetime import datetime, date
from PIL import Image, ImageDraw
import customtkinter as ctk

from cache_manager import CacheManager
from utilidades import Utilidades
from auth_manager import SessionManager
from servicios.finanzas_service import FinanzasService, PermisoDenegadoError

# =====================================================================
# IMPORTACIÓN SEGURA DE ESTILOS + AUTO-PARCHE DE CLAVES FALTANTES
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


# =====================================================================
# COMPONENTE: AUTOCOMPLETADO FLOTANTE
# =====================================================================
class CTkAutocompleteEntry(ctk.CTkEntry):
    def __init__(
        self,
        master,
        suggestions=None,
        on_select=None,
        max_results=6,
        show_on_focus=False,
        **kwargs
    ):
        super().__init__(master, **kwargs)
        self.suggestions = suggestions or []
        self.on_select = on_select
        self.max_results = max_results
        self.show_on_focus = show_on_focus
        self.popup = None
        self.selected_item = None

        self.bind("<KeyRelease>", self._on_key_release, add="+")
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.bind("<Escape>", lambda e: self.hide_popup(), add="+")
        self.bind("<Destroy>", lambda e: self.hide_popup(), add="+")

    def set_suggestions(self, suggestions):
        self.suggestions = suggestions or []

    def _normalizar_items(self):
        norm = []
        for item in self.suggestions:
            if isinstance(item, dict):
                lbl = str(item.get("label") or item.get("value") or "")
                val = str(item.get("value") or lbl)
                norm.append({"label": lbl, "value": val, "data": item.get("data", item)})
            else:
                s = str(item)
                norm.append({"label": s, "value": s, "data": s})
        return norm

    def _on_focus_in(self, event=None):
        if str(self.cget("state")) == "disabled":
            return
        if self.show_on_focus and not self.get().strip():
            items = self._normalizar_items()[: self.max_results]
            if items:
                self._mostrar_popup(items)

    def _on_key_release(self, event):
        if str(self.cget("state")) == "disabled":
            return
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Shift_L", "Shift_R"):
            return
        texto = self.get().strip().lower()
        self.selected_item = None

        todos = self._normalizar_items()
        if not texto:
            if self.show_on_focus and todos:
                self._mostrar_popup(todos[: self.max_results])
            else:
                self.hide_popup()
            return

        coincidencias = [
            it for it in todos
            if texto in it["label"].lower() or texto in it["value"].lower()
        ][: self.max_results]

        if coincidencias:
            self._mostrar_popup(coincidencias)
        else:
            self.hide_popup()

    def _mostrar_popup(self, items):
        self.hide_popup()
        if not self.winfo_exists() or str(self.cget("state")) == "disabled":
            return

        top = self.winfo_toplevel()
        self.update_idletasks()

        x = self.winfo_rootx() - top.winfo_rootx()
        y = (self.winfo_rooty() - top.winfo_rooty()) + self.winfo_height() + 2
        ancho = max(self.winfo_width(), 240)

        self.popup = ctk.CTkFrame(
            top,
            width=ancho,
            fg_color=COLORES["card_bg"],
            corner_radius=6,
            border_width=1.2,
            border_color=COLORES["sidebar_activo"],
        )

        for it in items:
            btn = ctk.CTkButton(
                self.popup,
                text=it["label"],
                anchor="w",
                height=32,
                corner_radius=4,
                fg_color="transparent",
                hover_color=COLORES["sidebar_hover"],
                text_color=COLORES["texto_blanco"],
                font=GestorFuentes.fuente_texto(size=13),
                command=lambda item=it: self._seleccionar_item(item),
            )
            btn.pack(fill="x", padx=4, pady=2)

        self.popup.place(x=x, y=y)
        self.popup.lift()

    def _seleccionar_item(self, item):
        self.delete(0, "end")
        self.insert(0, item["value"])
        self.selected_item = item["data"]
        self.hide_popup()
        try:
            self.configure(border_color=COLORES["header_tabla_bg"])
        except Exception:
            pass
        if callable(self.on_select):
            self.on_select(item["data"])

    def _on_focus_out(self, event=None):
        if self.winfo_exists():
            self.after(180, self.hide_popup)

    def hide_popup(self):
        if self.popup is not None:
            try:
                if self.popup.winfo_exists():
                    self.popup.destroy()
            except Exception:
                pass
            self.popup = None


# =====================================================================
# CLASE PRINCIPAL: VISTA CLIENTES Y RESERVAS (RBAC & ZERO TRUST)
# =====================================================================
class VistaClientes(ctk.CTkFrame):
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
        "notas, frecuencia_pago, concepto_venta, transporte, porcentaje_comision, monto_comision, viaje_cerrado"
    )

    PESOS_COL_CLIENTES = (3, 2, 2, 2, 2, 3, 2, 1, 1)
    MIN_W_CLIENTES = (180, 110, 110, 120, 100, 160, 110, 90, 85)

    PESOS_COL_RESERVAS = (3, 2, 2, 1, 2, 2, 2, 2, 3)
    MIN_W_RESERVAS = (160, 110, 130, 80, 100, 100, 105, 120, 160)

    CANALES_CAPTACION = [
        "Meta Ads Facebook",
        "Meta Ads Instagram",
        "TikTok",
        "WhatsApp Directo",
        "Recomendación/Referido",
        "Volante/Local",
        "Google Ads",
    ]

    CONCEPTOS_VENTA = [
        "Nacional Playa",
        "Nacional Ciudad",
        "Pueblo Mágico",
        "Internacional",
        "Paquete Grupal",
        "Solo Transporte",
        "Vuelo + Hotel",
    ]

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color=COLORES["main_bg"], corner_radius=0, **kwargs)
        self.master_app = master

        self._en_panel_detalle = False
        self._nav_seq_esperado = 0

        self.clientes_cache = []
        self.clientes_filtrados = []
        self.reservas_por_cliente = {}
        self.grupos_mapa = {}
        self.asesores_cache = []
        self.operadoras_cache = []
        self.cliente_actual = None

        self.pagina_actual_clientes = 1
        self.total_paginas_clientes = 1
        self.pagina_actual_reservas = 1
        self.total_paginas_reservas = 1

        self.filtro_nivel = "Todos"
        self.filtro_tipo_viaje = "Todos"
        self.filtro_estado_viaje = "Todos"
        self.filtro_fecha_desde = ""
        self.filtro_fecha_hasta = ""
        self.orden_actual = "Recientes"

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.contenedor_lista = ctk.CTkFrame(self, fg_color=COLORES["main_bg"], corner_radius=0)
        self.contenedor_detalle = ctk.CTkFrame(self, fg_color=COLORES["main_bg"], corner_radius=0)

        self._construir_vista_lista()
        self.contenedor_lista.grid(row=0, column=0, sticky="nsew")

    def tiene_panel_abierto(self) -> bool:
        return bool(self._en_panel_detalle)

    def _notificar_modo_detalle(self, en_detalle: bool):
        self._en_panel_detalle = bool(en_detalle)
        raiz = self.winfo_toplevel()
        if hasattr(raiz, "alternar_modo_detalle"):
            raiz.alternar_modo_detalle(en_detalle)
        elif hasattr(self.master_app, "alternar_modo_detalle"):
            self.master_app.alternar_modo_detalle(en_detalle)

    @staticmethod
    def _calcular_nivel_referidor_auto(referidos_acumulado):
        acum = float(referidos_acumulado or 0.0)
        if acum <= 50000:
            return "Inicial"
        elif acum <= 150000:
            return "Plata"
        else:
            return "Oro"

    @staticmethod
    def _obtener_hotel_o_transporte(hab, g_info=None):
        g_info = g_info or {}
        hot = str(hab.get("hotel") or g_info.get("hotel") or "").strip()
        trans = str(hab.get("transporte") or "").strip()

        if not hot or hot.lower() in ("solo transporte", "n/a", "ninguno", "sin hotel"):
            return f"🚌 {trans}" if trans else "🚌 Solo Transporte"
        return f"🏨 {hot}"

    @staticmethod
    def _es_viaje_cerrado(hab, g_info=None):
        g_info = g_info or {}
        if bool(hab.get("viaje_cerrado")) or str(hab.get("estado_viaje", "")).lower() == "cerrado":
            return True
        notas_str = str(hab.get("notas") or "")
        if "[VIAJE CERRADO]" in notas_str.upper():
            return True

        f_regreso_raw = hab.get("fecha_salida") or g_info.get("fecha_salida") or hab.get("fecha_entrada") or g_info.get("fecha_entrada")
        dt_regreso = Utilidades.str_to_date(f_regreso_raw)
        if dt_regreso and dt_regreso < date.today():
            return True
        return False

    def _obtener_lista_operadoras_bd(self):
        try:
            from base_datos import supabase
            res = supabase.table("operadoras").select("nombre").order("nombre", desc=False).execute()
            if res.data:
                nombres = [str(r.get("nombre")).strip() for r in res.data if r.get("nombre")]
                if nombres:
                    self.operadoras_cache = nombres
                    return nombres
        except Exception as e:
            print(f"Aviso cargando operadoras de BD: {e}")

        if self.operadoras_cache:
            return self.operadoras_cache
        return ["laoperadora.com", "Selección de hoteles", "Imacop", "Naturleon", "Euromundo"]

    def _obtener_lista_asesores_bd(self):
        try:
            from base_datos import supabase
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
    # SECCIÓN 1: VISTA PRINCIPAL DE CLIENTES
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
            text="Clientes",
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
            text="Gestión de Perfiles, Expedientes y Reservaciones",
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

        self.btn_nueva_reserva = ctk.CTkButton(
            self.right_sub,
            text="+ Nueva Reserva",
            height=38,
            width=140,
            corner_radius=6,
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=lambda: self.abrir_formulario_reserva(cliente_pre=None, reserva_editar=None),
        )
        self.btn_nueva_reserva.pack(side="left", padx=(0, 8))

        self.btn_nuevo_cliente = ctk.CTkButton(
            self.right_sub,
            text="+ Nuevo Cliente",
            height=38,
            width=135,
            corner_radius=6,
            fg_color="#16A34A",
            hover_color="#15803D",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=lambda: self.abrir_formulario_cliente(cliente_editar=None),
        )
        self.btn_nuevo_cliente.pack(side="left")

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
            placeholder_text="Buscar por Cliente o Folio...",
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

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#22C55E", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Total Clientes:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_total_cli = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_total_cli.pack(side="left", padx=(0, 18))

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#34D399", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Con Reservas:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_con_res = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#34D399", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_con_res.pack(side="left", padx=(0, 18))

        ctk.CTkLabel(self.telemetria_pills, text="●", text_color="#EAB308", font=GestorFuentes.fuente_texto(size=14)).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(self.telemetria_pills, text="Viajes Activos:", text_color="#A7C4B5", font=GestorFuentes.fuente_texto(size=13)).pack(side="left", padx=(0, 5))
        self.lbl_val_v_activos = ctk.CTkLabel(self.telemetria_pills, text="0", text_color="#EAB308", font=GestorFuentes.fuente_titulo(size=14, weight="bold"))
        self.lbl_val_v_activos.pack(side="left")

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

        for col_idx, (peso, min_w) in enumerate(zip(self.PESOS_COL_CLIENTES, self.MIN_W_CLIENTES)):
            self.header_grid.grid_columnconfigure(col_idx, weight=peso, uniform="col_cli_main", minsize=min_w)
        self.header_grid.grid_rowconfigure(0, weight=1)

        columnas = [
            ("NOMBRE DE CLIENTE", "w", (10, 0)),
            ("FECHA VIAJE", "center", (0, 0)),
            ("LÍMITE PAGO", "center", (0, 0)),
            ("ESTADO CUENTA", "center", (0, 0)),
            ("COMISIÓN", "center", (0, 0)),
            ("TRANSPORTE U HOTEL", "center", (0, 0)),
            ("VIAJES ACTIVOS", "center", (0, 0)),
            ("NIVEL", "center", (0, 0)),
            ("ACCIÓN", "center", (0, 0)),
        ]

        for idx, (texto, ancla, pad_x) in enumerate(columnas):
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
            command=self._pagina_anterior_clientes,
        )
        self.btn_pag_ant.pack(side="left", padx=14, pady=6)

        self.lbl_info_pagina = ctk.CTkLabel(
            self.pagination_footer,
            text="Página 1 de 1 • (0 clientes)",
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
            command=self._pagina_siguiente_clientes,
        )
        self.btn_pag_sig.pack(side="right", padx=14, pady=6)

    def _pagina_anterior_clientes(self):
        if self.pagina_actual_clientes > 1:
            self.pagina_actual_clientes -= 1
            self._actualizar_vista_paginada_clientes()

    def _pagina_siguiente_clientes(self):
        if self.pagina_actual_clientes < self.total_paginas_clientes:
            self.pagina_actual_clientes += 1
            self._actualizar_vista_paginada_clientes()

    def _actualizar_vista_paginada_clientes(self):
        total_items = len(self.clientes_filtrados)
        self.total_paginas_clientes = max(1, math.ceil(total_items / self.ITEMS_POR_PAGINA))
        self.pagina_actual_clientes = max(1, min(self.pagina_actual_clientes, self.total_paginas_clientes))

        inicio = (self.pagina_actual_clientes - 1) * self.ITEMS_POR_PAGINA
        fin = inicio + self.ITEMS_POR_PAGINA
        lote = self.clientes_filtrados[inicio:fin]

        con_res_cnt = sum(1 for c in self.clientes_cache if c.get("viajes", 0) > 0)
        v_activos_tot = sum(c.get("viajes_activos", 0) for c in self.clientes_cache)

        self.lbl_val_total_cli.configure(text=str(len(self.clientes_cache)))
        self.lbl_val_con_res.configure(text=str(con_res_cnt))
        self.lbl_val_v_activos.configure(text=str(v_activos_tot))

        self.lbl_info_pagina.configure(
            text=f"Página {self.pagina_actual_clientes} de {self.total_paginas_clientes} • ({total_items} clientes en consulta)"
        )
        self.btn_pag_ant.configure(state="normal" if self.pagina_actual_clientes > 1 else "disabled")
        self.btn_pag_sig.configure(state="normal" if self.pagina_actual_clientes < self.total_paginas_clientes else "disabled")

        self.renderizar_filas_clientes(lote)

    def renderizar_filas_clientes(self, lista_clientes):
        for widget in self.scroll_tabla.winfo_children():
            widget.destroy()

        fuente_celda = GestorFuentes.fuente_texto(size=14, weight="normal")
        fuente_bold = GestorFuentes.fuente_texto(size=14, weight="bold")

        if not lista_clientes:
            ctk.CTkLabel(
                self.scroll_tabla,
                text="No se encontraron clientes o folios con los criterios actuales.",
                text_color="#6B8E7B",
                font=fuente_celda,
            ).grid(row=0, column=0, pady=45)
            return

        colores_nivel = {
            "diamante": "#00E5FF",
            "platino": "#C084FC",
            "oro": "#EAB308",
            "plata": "#E2E8F0",
            "bronce": "#FDBA74",
        }

        for idx, cli in enumerate(lista_clientes):
            fila_frame = ctk.CTkFrame(
                self.scroll_tabla,
                height=50,
                corner_radius=6,
                fg_color="transparent",
            )
            fila_frame.grid(row=idx, column=0, sticky="ew", padx=8, pady=2)
            fila_frame.grid_propagate(False)

            for col_idx, (peso, min_w) in enumerate(zip(self.PESOS_COL_CLIENTES, self.MIN_W_CLIENTES)):
                fila_frame.grid_columnconfigure(col_idx, weight=peso, uniform="col_cli_main", minsize=min_w)
            fila_frame.grid_rowconfigure(0, weight=1)

            fila_frame.bind("<Enter>", lambda e, f=fila_frame: f.configure(fg_color="#192F24"))
            fila_frame.bind("<Leave>", lambda e, f=fila_frame: f.configure(fg_color="transparent"))

            ctk.CTkLabel(
                fila_frame,
                text=cli["nombre"],
                anchor="w",
                text_color="#F0FDF4",
                font=fuente_bold,
            ).grid(row=0, column=0, sticky="ew", padx=(12, 4))

            ctk.CTkLabel(
                fila_frame,
                text=cli.get("fecha_viaje_str", "Sin viajes"),
                anchor="center",
                text_color="#E2E8F0" if cli.get("viajes", 0) > 0 else "#6B8E7B",
                font=fuente_celda,
            ).grid(row=0, column=1, sticky="ew")

            ctk.CTkLabel(
                fila_frame,
                text=cli.get("fecha_limite_str", "N/A"),
                anchor="center",
                text_color="#E2E8F0" if cli.get("viajes", 0) > 0 else "#6B8E7B",
                font=fuente_celda,
            ).grid(row=0, column=2, sticky="ew")

            est_cta = cli.get("estado_cuenta_str", "Sin reservas")
            if est_cta == "Liquidado":
                col_cta = "#34D399"
            elif "Pdt." in est_cta:
                col_cta = "#EAB308"
            else:
                col_cta = "#6B8E7B"

            ctk.CTkLabel(
                fila_frame,
                text=est_cta,
                anchor="center",
                text_color=col_cta,
                font=fuente_bold,
            ).grid(row=0, column=3, sticky="ew")

            com_val = float(cli.get("comision_total") or 0.0)
            ctk.CTkLabel(
                fila_frame,
                text=f"${com_val:,.2f}",
                anchor="center",
                text_color="#FACC15" if com_val > 0 else "#6B8E7B",
                font=fuente_bold if com_val > 0 else fuente_celda,
            ).grid(row=0, column=4, sticky="ew")

            ctk.CTkLabel(
                fila_frame,
                text=cli.get("transporte_u_hotel", "Sin viajes"),
                anchor="center",
                text_color="#F0FDF4",
                font=fuente_celda,
            ).grid(row=0, column=5, sticky="ew", padx=4)

            v_activos = int(cli.get("viajes_activos", 0))
            if v_activos > 0:
                txt_va = f"✈️ {v_activos} activo{'s' if v_activos != 1 else ''}"
                col_va = "#34D399"
                fnt_va = fuente_bold
            else:
                txt_va = "— Sin activos"
                col_va = "#6B8E7B"
                fnt_va = fuente_celda

            ctk.CTkLabel(
                fila_frame,
                text=txt_va,
                anchor="center",
                text_color=col_va,
                font=fnt_va,
            ).grid(row=0, column=6, sticky="ew")

            niv_str = cli["nivel"]
            color_niv = colores_nivel.get(niv_str.lower(), "#F0FDF4")
            ctk.CTkLabel(
                fila_frame,
                text=niv_str,
                anchor="center",
                text_color=color_niv,
                font=fuente_bold,
            ).grid(row=0, column=7, sticky="ew")

            accion_container = ctk.CTkFrame(fila_frame, fg_color="transparent")
            accion_container.grid(row=0, column=8, sticky="nsew")

            btn_pill = ctk.CTkButton(
                accion_container,
                text="→",
                width=42,
                height=32,
                corner_radius=6,
                fg_color="#182B21",
                hover_color="#065F46",
                text_color="#34D399",
                font=GestorFuentes.fuente_titulo(size=16, weight="bold"),
                command=lambda c=cli: self.abrir_panel_cliente(c),
            )
            btn_pill.place(relx=0.5, rely=0.5, anchor="center")

    # =================================================================
    # SECCIÓN 2: CARGA DE DATOS INTELIGENTE (RBAC & ZERO TRUST)
    # =================================================================
    @staticmethod
    def _formatear_fecha_corta(f_str):
        if not f_str or str(f_str).strip().lower() in ("none", "null", ""):
            return "Pendiente"
        return Utilidades.db_to_str_date(str(f_str).strip())

    def cargar_datos_inteligente(self, forzar=False, nav_seq=None, callback_post_carga=None):
        seq_turno = nav_seq if nav_seq is not None else self._nav_seq_esperado
        clave_cache = f"clientes_ui_completo_{SessionManager.nombre_asesor if not SessionManager.es_admin() else 'admin'}"
        datos_cache = None if forzar else CacheManager.obtener_datos(clave_cache)
        if datos_cache is not None:
            self.clientes_cache, self.reservas_por_cliente, self.grupos_mapa = datos_cache
            self.aplicar_busqueda_y_filtros(reiniciar_pagina=False)
            if callable(callback_post_carga):
                callback_post_carga()
            return

        def _hilo_descarga():
            try:
                from base_datos import supabase

                if SessionManager.es_admin():
                    q_hab = supabase.table("habitaciones").select("*")
                else:
                    q_hab = (
                        supabase.table("habitaciones")
                        .select(self.COLS_HABITACIONES_ASESOR)
                        .eq("asesor", SessionManager.nombre_asesor or "")
                    )
                res_hab = q_hab.order("id", desc=False).execute()

                mis_habs_all = res_hab.data or []

                if not SessionManager.es_admin() and SessionManager.nombre_asesor:
                    asesor_actual = SessionManager.nombre_asesor
                    ids_permitidos = set()
                    for h in mis_habs_all:
                        if h.get("id_cliente"):
                            ids_permitidos.add(int(h["id_cliente"]))
                        if h.get("id_cliente_responsable"):
                            ids_permitidos.add(int(h["id_cliente_responsable"]))

                    clientes_map_rbac = {}

                    try:
                        res_cli_asig = supabase.table("clientes").select("*").eq("asesor_asignado", asesor_actual).execute()
                        for c_row in (res_cli_asig.data or []):
                            clientes_map_rbac[c_row["id"]] = c_row
                    except Exception:
                        pass

                    ids_faltantes = [cid for cid in ids_permitidos if cid not in clientes_map_rbac]
                    if ids_faltantes:
                        res_cli_hab = supabase.table("clientes").select("*").in_("id", ids_faltantes).execute()
                        for c_row in (res_cli_hab.data or []):
                            clientes_map_rbac[c_row["id"]] = c_row

                    lista_rbac = sorted(clientes_map_rbac.values(), key=lambda x: x.get("id") or 0)
                    res_cli = type("RBACResult", (), {"data": lista_rbac})()
                    res_grp = supabase.table("grupos").select(self.COLS_GRUPOS_ASESOR).execute()
                else:
                    res_cli = supabase.table("clientes").select("*").order("id", desc=False).execute()
                    res_grp = supabase.table(
                        "grupos"
                    ).select(
                        "id, nombre_grupo, hotel, fecha_entrada, fecha_salida, folio, operadora, "
                        "tarifa_adulto, tarifa_junior, tarifa_menor, tarifa_infante, edad_infante, edad_menor, edad_junior"
                    ).execute()

                try:
                    res_as = supabase.table("asesores").select("nombre").order("id", desc=False).execute()
                    if res_as.data:
                        self.asesores_cache = [str(a.get("nombre")).strip() for a in res_as.data if a.get("nombre")]
                except Exception:
                    pass

                try:
                    res_op = supabase.table("operadoras").select("nombre").order("nombre", desc=False).execute()
                    if res_op.data:
                        self.operadoras_cache = [str(o.get("nombre")).strip() for o in res_op.data if o.get("nombre")]
                except Exception:
                    pass

                if res_cli.data is not None:
                    mapa_grupos = {g["id"]: g for g in (res_grp.data or []) if "id" in g}
                    mapa_reservas = {}

                    for h in mis_habs_all:
                        id_c = h.get("id_cliente")
                        id_resp = h.get("id_cliente_responsable")
                        if id_c is not None:
                            mapa_reservas.setdefault(id_c, []).append(h)
                        if id_resp is not None and id_resp != id_c:
                            mapa_reservas.setdefault(id_resp, []).append(h)

                    procesados = []
                    hoy_dt = date.today()

                    for c in res_cli.data:
                        cid = c.get("id")
                        mis_habs = mapa_reservas.get(cid, [])

                        asesor_cli = c.get("asesor_asignado") or (SessionManager.nombre_asesor if SessionManager.es_asesor() else "General")
                        destinos_lista = []
                        folios_lista = []
                        fechas_viaje_dt = []
                        tiene_abiertos = False
                        tiene_cerrados = False
                        saldo_total_pendiente = 0.0
                        comision_total = 0.0
                        es_responsable_multi = False
                        viajes_activos_cnt = 0

                        viaje_mas_cercano = None
                        delta_min = None

                        for h in mis_habs:
                            if h.get("asesor"):
                                asesor_cli = h.get("asesor")
                            if h.get("id_cliente_responsable") == cid and h.get("id_cliente") != cid:
                                es_responsable_multi = True

                            gid = h.get("id_grupo")
                            g_info = mapa_grupos.get(gid, {}) if gid else {}

                            if SessionManager.es_admin():
                                fol = str(h.get("folio") or g_info.get("folio") or "").strip()
                                if fol:
                                    folios_lista.append(fol)

                            item_th = self._obtener_hotel_o_transporte(h, g_info)
                            if item_th:
                                destinos_lista.append(item_th)

                            f_in_raw = h.get("fecha_entrada") or g_info.get("fecha_entrada")
                            dt_in = Utilidades.str_to_date(f_in_raw)
                            if dt_in:
                                fechas_viaje_dt.append(dt_in)

                            if self._es_viaje_cerrado(h, g_info):
                                tiene_cerrados = True
                            else:
                                tiene_abiertos = True

                            saldo_total_pendiente += float(h.get("saldo_pendiente") or 0.0)

                            monto_c = float(h.get("monto_comision") or 0.0)
                            if monto_c <= 0:
                                pct_c = float(h.get("porcentaje_comision") or h.get("comision_pct") or 0.0)
                                costo_h = float(h.get("costo_habitacion") or 0.0)
                                monto_c = costo_h * (pct_c / 100.0)
                            comision_total += monto_c

                            f_sal_raw_act = h.get("fecha_salida") or g_info.get("fecha_salida") or f_in_raw
                            dt_sal_act = Utilidades.str_to_date(f_sal_raw_act)
                            if dt_sal_act and dt_sal_act >= hoy_dt:
                                viajes_activos_cnt += 1

                            dt_ref_candidato = dt_in or dt_sal_act
                            if dt_ref_candidato:
                                delta_dias = (dt_ref_candidato - hoy_dt).days
                                prioridad = (0, delta_dias) if delta_dias >= 0 else (1, -delta_dias)
                                if delta_min is None or prioridad < delta_min[0]:
                                    delta_min = (prioridad,)
                                    viaje_mas_cercano = {
                                        "hab": h,
                                        "g_info": g_info,
                                        "dt_ref": dt_ref_candidato,
                                    }

                        if viaje_mas_cercano:
                            hab_cercano = viaje_mas_cercano["hab"]
                            g_info_cercano = viaje_mas_cercano["g_info"]

                            f_viaje_raw = hab_cercano.get("fecha_entrada") or g_info_cercano.get("fecha_entrada")
                            fecha_viaje_str = self._formatear_fecha_corta(f_viaje_raw)

                            f_lim_raw = hab_cercano.get("fecha_limite_pago") or hab_cercano.get("fecha_liquidacion")
                            fecha_limite_str = self._formatear_fecha_corta(f_lim_raw)

                            transporte_u_hotel = self._obtener_hotel_o_transporte(hab_cercano, g_info_cercano)

                            gid_cerc = hab_cercano.get("id_grupo")
                            es_grupal_cerc = bool(
                                gid_cerc
                                or str(hab_cercano.get("concepto_venta", "")).lower() == "paquete grupal"
                            )
                            tipo_viaje_str = "Grupal" if es_grupal_cerc else "Individual"
                        else:
                            fecha_viaje_str = "Sin viajes"
                            fecha_limite_str = "N/A"
                            transporte_u_hotel = "Sin viajes"
                            tipo_viaje_str = "Sin viajes"

                        if not mis_habs:
                            estado_cuenta_str = "Sin reservas"
                        elif saldo_total_pendiente <= 0.01:
                            estado_cuenta_str = "Liquidado"
                        else:
                            estado_cuenta_str = f"${saldo_total_pendiente:,.2f} Pdt."

                        destino_frecuente = (
                            Counter(destinos_lista).most_common(1)[0][0]
                            if destinos_lista
                            else "Sin viajes"
                        )

                        ref_acum = float(c.get("referidos_acumulado") or 0.0)
                        niv_embajador = self._calcular_nivel_referidor_auto(ref_acum)

                        if ref_acum > 0:
                            tipo_cuenta = f"Embajador ({niv_embajador})"
                        elif es_responsable_multi or len(mis_habs) > 1:
                            tipo_cuenta = "Familiar / Grupal"
                        elif len(mis_habs) == 1:
                            tipo_cuenta = "Titular"
                        else:
                            tipo_cuenta = "Prospecto"

                        pts_disp = int(c.get("puntos") or 0)
                        pts_hist = int(c.get("puntos_historicos") or pts_disp)
                        nivel_str = Utilidades.calcular_nivel_lealtad(pts_hist)

                        procesados.append(
                            {
                                "id": cid,
                                "nombre": c.get("nombre") or "Sin Nombre",
                                "asesor": asesor_cli,
                                "telefono": c.get("telefono") or "",
                                "telefono_adicional": c.get("telefono_adicional") or "",
                                "correo": c.get("correo") or "",
                                "tipo_cuenta": tipo_cuenta,
                                "viajes": len(mis_habs),
                                "viajes_activos": viajes_activos_cnt,
                                "puntos": pts_disp,
                                "puntos_historicos": pts_hist,
                                "saldo_favor": float(c.get("saldo_favor") or 0.0),
                                "referidos_acumulado": ref_acum,
                                "nivel_referidor": niv_embajador,
                                "nivel": nivel_str,
                                "destino_frecuente": destino_frecuente,
                                "fecha_viaje_str": fecha_viaje_str,
                                "fecha_limite_str": fecha_limite_str,
                                "estado_cuenta_str": estado_cuenta_str,
                                "comision_total": comision_total,
                                "transporte_u_hotel": transporte_u_hotel,
                                "tipo_viaje": tipo_viaje_str,
                                "folios_lista": folios_lista,
                                "fechas_viaje_dt": fechas_viaje_dt,
                                "tiene_abiertos": tiene_abiertos,
                                "tiene_cerrados": tiene_cerrados,
                                "raw": c,
                            }
                        )

                    CacheManager.guardar_datos(
                        clave_cache,
                        (procesados, mapa_reservas, mapa_grupos),
                        len(procesados),
                    )

                    def _aplicar_en_ui():
                        if not self.winfo_exists():
                            return
                        if nav_seq is not None and self._nav_seq_esperado != seq_turno:
                            return
                        self.clientes_cache = procesados
                        self.reservas_por_cliente = mapa_reservas
                        self.grupos_mapa = mapa_grupos
                        self.aplicar_busqueda_y_filtros(reiniciar_pagina=False)
                        if callable(callback_post_carga):
                            callback_post_carga()

                    if self.winfo_exists():
                        self.after(0, _aplicar_en_ui)
                    return
            except Exception as e:
                print(f"Aviso en carga de clientes: {e}")

            def _fallback_ui():
                if not self.winfo_exists():
                    return
                if nav_seq is not None and self._nav_seq_esperado != seq_turno:
                    return
                self.clientes_cache = []
                self.reservas_por_cliente = {}
                self.grupos_mapa = {}
                self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
                if callable(callback_post_carga):
                    callback_post_carga()

            if self.winfo_exists():
                self.after(0, _fallback_ui)

        threading.Thread(target=_hilo_descarga, daemon=True).start()

    def aplicar_busqueda_y_filtros(self, reiniciar_pagina=True):
        termino = self.entry_buscar.get().strip().lower() if hasattr(self, "entry_buscar") else ""
        dt_desde = Utilidades.str_to_date(self.filtro_fecha_desde) if self.filtro_fecha_desde else None
        dt_hasta = Utilidades.str_to_date(self.filtro_fecha_hasta) if self.filtro_fecha_hasta else None

        resultado = []

        for c in self.clientes_cache:
            if termino:
                en_nombre = termino in c["nombre"].lower()
                en_folio = SessionManager.es_admin() and any(termino in f.lower() for f in c.get("folios_lista", []))
                if not (en_nombre or en_folio):
                    continue

            if self.filtro_nivel != "Todos" and c["nivel"].lower() != self.filtro_nivel.lower():
                continue

            if self.filtro_tipo_viaje != "Todos" and c.get("tipo_viaje", "").lower() != self.filtro_tipo_viaje.lower():
                continue

            if self.filtro_estado_viaje == "Abiertos" and not c.get("tiene_abiertos", False):
                continue
            if self.filtro_estado_viaje == "Cerrados" and not c.get("tiene_cerrados", False):
                continue

            if dt_desde or dt_hasta:
                fechas_cli = c.get("fechas_viaje_dt", [])
                if not fechas_cli:
                    continue
                cumple_fecha = False
                for dt_v in fechas_cli:
                    ok_ini = (dt_v >= dt_desde) if dt_desde else True
                    ok_fin = (dt_v <= dt_hasta) if dt_hasta else True
                    if ok_ini and ok_fin:
                        cumple_fecha = True
                        break
                if not cumple_fecha:
                    continue

            resultado.append(c)

        if self.orden_actual == "Nombre (A-Z)":
            resultado.sort(key=lambda x: x["nombre"].lower())
        elif self.orden_actual == "Mayor Comisión":
            resultado.sort(key=lambda x: x.get("comision_total", 0.0), reverse=True)
        elif self.orden_actual == "Más Viajes":
            resultado.sort(key=lambda x: x["viajes"], reverse=True)
        else:
            resultado.sort(key=lambda x: x.get("id") or 0, reverse=True)

        self.clientes_filtrados = resultado
        if reiniciar_pagina:
            self.pagina_actual_clientes = 1
        self._actualizar_vista_paginada_clientes()

    def forzar_recarga(self):
        CacheManager.invalidar_todo_operativo()
        if hasattr(self, "entry_buscar"):
            self.entry_buscar.delete(0, "end")
        self.pagina_actual_clientes = 1
        self.cargar_datos_inteligente(forzar=True)

    def volver_a_lista_clientes(self):
        self.cliente_actual = None
        self._notificar_modo_detalle(False)
        self.contenedor_detalle.grid_forget()
        self.contenedor_lista.grid(row=0, column=0, sticky="nsew")
        self.cargar_datos_inteligente()

    def abrir_panel_cliente_por_id(self, id_cliente, forzar_recarga=True):
        """Reabre el panel del cliente tras regresar de Finanzas con los saldos actualizados."""
        def _buscar_y_abrir():
            if not self.winfo_exists():
                return
            cli_obj = next((c for c in self.clientes_cache if c.get("id") == id_cliente), None)
            if cli_obj is not None:
                self.abrir_panel_cliente(cli_obj, reiniciar_pag_res=False)
            else:
                self.volver_a_lista_clientes()

        if forzar_recarga:
            self.cargar_datos_inteligente(forzar=True, callback_post_carga=_buscar_y_abrir)
        else:
            _buscar_y_abrir()

    # =================================================================
    # SECCIÓN 3: MODAL DE FILTROS
    # =================================================================
    def abrir_modal_filtro(self):
        modal = ctk.CTkToplevel(self)
        modal.title("Filtrar y Ordenar Clientes / Viajes")
        modal.geometry("460x540")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 230
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 270
        modal.geometry(f"460x540+{max(0, x)}+{max(0, y)}")

        ctk.CTkLabel(
            modal,
            text="Filtros de Clientes y Viajes",
            font=GestorFuentes.fuente_titulo(size=20, weight="bold"),
            text_color="#F0FDF4",
        ).pack(pady=(20, 14))

        ctk.CTkLabel(modal, text="Estado del Viaje:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(
            anchor="w", padx=35, pady=(4, 2)
        )
        cmb_estado_v = ctk.CTkOptionMenu(
            modal,
            values=["Todos", "Abiertos", "Cerrados"],
            height=34,
            fg_color="#101C16",
            button_color="#182B21",
            font=GestorFuentes.fuente_texto(size=13),
        )
        cmb_estado_v.set(self.filtro_estado_viaje)
        cmb_estado_v.pack(fill="x", padx=35, pady=(0, 10))

        ctk.CTkLabel(
            modal,
            text="Filtrar por Fecha de Viaje (DD/MM/YYYY):",
            font=GestorFuentes.fuente_texto(size=13),
            text_color="#A7C4B5"
        ).pack(anchor="w", padx=35, pady=(4, 2))

        f_fechas = ctk.CTkFrame(modal, fg_color="transparent")
        f_fechas.pack(fill="x", padx=35, pady=(0, 10))
        f_fechas.grid_columnconfigure((0, 1), weight=1)

        ent_f_desde = ctk.CTkEntry(
            f_fechas,
            placeholder_text="Desde (DD/MM/YYYY)",
            height=34,
            fg_color="#080E0B",
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_texto(size=13),
        )
        ent_f_desde.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        if self.filtro_fecha_desde:
            ent_f_desde.insert(0, self.filtro_fecha_desde)

        ent_f_hasta = ctk.CTkEntry(
            f_fechas,
            placeholder_text="Hasta (DD/MM/YYYY)",
            height=34,
            fg_color="#080E0B",
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_texto(size=13),
        )
        ent_f_hasta.grid(row=0, column=1, padx=(5, 0), sticky="ew")
        if self.filtro_fecha_hasta:
            ent_f_hasta.insert(0, self.filtro_fecha_hasta)

        ctk.CTkLabel(modal, text="Tipo de Viaje:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(
            anchor="w", padx=35, pady=(4, 2)
        )
        cmb_tipo = ctk.CTkOptionMenu(
            modal,
            values=["Todos", "Grupal", "Individual"],
            height=34,
            fg_color="#101C16",
            button_color="#182B21",
            font=GestorFuentes.fuente_texto(size=13),
        )
        cmb_tipo.set(self.filtro_tipo_viaje)
        cmb_tipo.pack(fill="x", padx=35, pady=(0, 10))

        ctk.CTkLabel(modal, text="Nivel Jarapoints:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(
            anchor="w", padx=35, pady=(4, 2)
        )
        cmb_niv = ctk.CTkOptionMenu(
            modal,
            values=["Todos", "Bronce", "Plata", "Oro", "Platino", "Diamante"],
            height=34,
            fg_color="#101C16",
            button_color="#182B21",
            font=GestorFuentes.fuente_texto(size=13),
        )
        cmb_niv.set(self.filtro_nivel)
        cmb_niv.pack(fill="x", padx=35, pady=(0, 10))

        ctk.CTkLabel(modal, text="Ordenar por:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(
            anchor="w", padx=35, pady=(4, 2)
        )
        cmb_orden = ctk.CTkOptionMenu(
            modal,
            values=["Recientes", "Nombre (A-Z)", "Mayor Comisión", "Más Viajes"],
            height=34,
            fg_color="#101C16",
            button_color="#182B21",
            font=GestorFuentes.fuente_texto(size=13),
        )
        cmb_orden.set(self.orden_actual)
        cmb_orden.pack(fill="x", padx=35, pady=(0, 18))

        frame_btns = ctk.CTkFrame(modal, fg_color="transparent")
        frame_btns.pack(fill="x", padx=35, pady=8)

        def _limpiar():
            self.filtro_nivel = "Todos"
            self.filtro_tipo_viaje = "Todos"
            self.filtro_estado_viaje = "Todos"
            self.filtro_fecha_desde = ""
            self.filtro_fecha_hasta = ""
            self.orden_actual = "Recientes"
            self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
            modal.destroy()

        def _aplicar():
            self.filtro_estado_viaje = cmb_estado_v.get()
            self.filtro_fecha_desde = ent_f_desde.get().strip()
            self.filtro_fecha_hasta = ent_f_hasta.get().strip()
            self.filtro_tipo_viaje = cmb_tipo.get()
            self.filtro_nivel = cmb_niv.get()
            self.orden_actual = cmb_orden.get()
            self.aplicar_busqueda_y_filtros(reiniciar_pagina=True)
            modal.destroy()

        ctk.CTkButton(
            frame_btns,
            text="Restablecer",
            height=36,
            fg_color="#182B21",
            hover_color="#1E3529",
            font=GestorFuentes.fuente_titulo(size=13),
            command=_limpiar,
        ).pack(side="left", expand=True, padx=(0, 6))

        ctk.CTkButton(
            frame_btns,
            text="Aplicar Filtros",
            height=36,
            fg_color="#16A34A",
            hover_color="#15803D",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=_aplicar,
        ).pack(side="right", expand=True, padx=(6, 0))

    # =================================================================
    # SECCIÓN 4: PANEL DETALLE DEL CLIENTE (EXPEDIENTE RBAC)
    # =================================================================
    def abrir_panel_cliente(self, cliente, reiniciar_pag_res=True):
        cid = cliente.get("id")
        mis_reservas = self.reservas_por_cliente.get(cid, [])

        if not SessionManager.es_admin():
            raw_cli = cliente.get("raw") or {}
            es_asignado_directo = (raw_cli.get("asesor_asignado") == SessionManager.nombre_asesor)
            es_propio_hab = any(h.get("asesor") == SessionManager.nombre_asesor for h in mis_reservas)
            if not es_asignado_directo and not es_propio_hab:
                messagebox.showerror(
                    "Acceso Restringido",
                    "No tienes permisos para consultar expedientes de clientes de otros asesores.",
                    parent=self.winfo_toplevel()
                )
                return

        self._notificar_modo_detalle(True)

        self.cliente_actual = cliente
        if reiniciar_pag_res:
            self.pagina_actual_reservas = 1

        self.contenedor_lista.grid_forget()
        for w in self.contenedor_detalle.winfo_children():
            w.destroy()

        self.contenedor_detalle.grid(row=0, column=0, sticky="nsew")
        self.contenedor_detalle.grid_rowconfigure(0, weight=0)
        self.contenedor_detalle.grid_rowconfigure(1, weight=0)
        self.contenedor_detalle.grid_rowconfigure(2, weight=0)
        self.contenedor_detalle.grid_rowconfigure(3, weight=1)
        self.contenedor_detalle.grid_rowconfigure(4, weight=0)
        self.contenedor_detalle.grid_columnconfigure(0, weight=1)

        cliente["nivel"] = Utilidades.calcular_nivel_lealtad(int(cliente.get("puntos_historicos") or 0))

        fecha_lim_hotel_kpi = cliente.get("fecha_limite_str", "Sin reservas")
        sub_hotel_kpi = cliente.get("transporte_u_hotel", f"Nivel: {cliente['nivel']}")

        topbar_det = ctk.CTkFrame(self.contenedor_detalle, height=62, corner_radius=0, fg_color="#09110D", border_width=1, border_color="#1E3529")
        topbar_det.grid(row=0, column=0, sticky="ew")
        topbar_det.grid_propagate(False)

        topbar_det.grid_columnconfigure(0, weight=0, minsize=110)
        topbar_det.grid_columnconfigure(1, weight=1)
        topbar_det.grid_columnconfigure(2, weight=0)
        topbar_det.grid_rowconfigure(0, weight=1)

        btn_volver = ctk.CTkButton(
            topbar_det,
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
            command=self.volver_a_lista_clientes,
        )
        btn_volver.grid(row=0, column=0, padx=(20, 14), pady=12, sticky="w")

        info_tit_frame = ctk.CTkFrame(topbar_det, fg_color="transparent")
        info_tit_frame.grid(row=0, column=1, padx=6, pady=8, sticky="w")

        lbl_nombre_tit = ctk.CTkLabel(
            info_tit_frame,
            text=cliente["nombre"],
            anchor="w",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=19, weight="bold"),
        )
        lbl_nombre_tit.pack(side="left", padx=(0, 10))

        tel_p = cliente.get("telefono") or "Sin número"
        tel_s = cliente.get("telefono_adicional") or ""
        partes_contacto = [f"📞 {tel_p}"]
        if tel_s and tel_s != "N/A":
            partes_contacto.append(f"📱 {tel_s}")
        texto_contacto_resaltado = " • ".join(partes_contacto)

        badge_contacto = ctk.CTkFrame(
            info_tit_frame,
            fg_color="#13241C",
            corner_radius=6,
            border_width=1,
            border_color="#1E3529",
        )
        badge_contacto.pack(side="left")

        ctk.CTkLabel(
            badge_contacto,
            text=texto_contacto_resaltado,
            text_color="#EAB308",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
        ).pack(padx=10, pady=3)

        ctrl_det = ctk.CTkFrame(topbar_det, fg_color="transparent")
        ctrl_det.grid(row=0, column=2, padx=(6, 20), pady=12, sticky="e")

        ctk.CTkButton(
            ctrl_det,
            text="+ Nueva Reserva",
            height=38,
            corner_radius=6,
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=lambda: self.abrir_formulario_reserva(cliente_pre=cliente, reserva_editar=None),
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            ctrl_det,
            text="Ajustar Puntos",
            height=38,
            corner_radius=6,
            fg_color="#78350F",
            hover_color="#92400E",
            text_color="#FEF3C7",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self.abrir_modal_ajustar_puntos(cliente),
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            ctrl_det,
            text="Editar Cliente",
            height=38,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=12),
            command=lambda: self.abrir_formulario_cliente(cliente_editar=cliente),
        ).pack(side="left", padx=4)

        if SessionManager.es_admin():
            ctk.CTkButton(
                ctrl_det,
                text="Eliminar",
                height=38,
                width=80,
                corner_radius=6,
                fg_color="#991B1B",
                hover_color="#B91C1C",
                text_color="#FEE2E2",
                font=GestorFuentes.fuente_titulo(size=12),
                command=lambda: self.eliminar_cliente(cliente),
            ).pack(side="left", padx=4)

        cards_wrapper = ctk.CTkFrame(self.contenedor_detalle, fg_color="transparent", height=95)
        cards_wrapper.grid(row=1, column=0, sticky="ew", padx=20, pady=12)
        cards_wrapper.grid_propagate(False)
        cards_wrapper.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="kpi_cli")
        cards_wrapper.grid_rowconfigure(0, weight=1)

        datos_tarjetas = [
            ("PUNTOS DISPONIBLES", f"{cliente['puntos']} pts", f"Históricos: {cliente['puntos_historicos']} pts", "#EAB308"),
            ("SALDO A FAVOR", f"${cliente['saldo_favor']:,.2f}", f"Embajador: {cliente.get('nivel_referidor', 'Inicial')}", "#34D399"),
            ("RESERVAS REGISTRADAS", f"{len(mis_reservas)}", f"Cuenta: {cliente['tipo_cuenta']}", "#22C55E"),
            ("FECHA LÍMITE PAGO HOTEL", fecha_lim_hotel_kpi, sub_hotel_kpi, "#F0FDF4"),
        ]

        for idx_c, (titulo_kpi, valor_kpi, sub_kpi, col_val) in enumerate(datos_tarjetas):
            card = ctk.CTkFrame(
                cards_wrapper,
                corner_radius=8,
                fg_color="#101C16",
                border_width=1,
                border_color="#1E3529",
            )
            card.grid(row=0, column=idx_c, sticky="nsew", padx=4 if idx_c not in (0, 3) else 0)

            ctk.CTkLabel(
                card,
                text=titulo_kpi,
                text_color="#6B8E7B",
                font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
            ).pack(anchor="w", padx=14, pady=(8, 0))

            ctk.CTkLabel(
                card,
                text=valor_kpi,
                text_color=col_val,
                font=GestorFuentes.fuente_texto(size=18, weight="bold"),
            ).pack(anchor="w", padx=14)

            ctk.CTkLabel(
                card,
                text=sub_kpi,
                text_color="#A7C4B5",
                font=GestorFuentes.fuente_texto(size=11),
            ).pack(anchor="w", padx=14, pady=(0, 6))

        self.wrapper_res = ctk.CTkFrame(self.contenedor_detalle, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        self.wrapper_res.grid(row=2, column=0, rowspan=2, sticky="nsew", padx=20, pady=(0, 14))
        self.wrapper_res.grid_rowconfigure(0, weight=0)
        self.wrapper_res.grid_rowconfigure(1, weight=1)
        self.wrapper_res.grid_rowconfigure(2, weight=0)
        self.wrapper_res.grid_columnconfigure(0, weight=1)

        h_bar = ctk.CTkFrame(self.wrapper_res, height=42, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        h_bar.grid(row=0, column=0, sticky="ew")
        h_bar.grid_propagate(False)

        h_grid = ctk.CTkFrame(h_bar, fg_color="transparent")
        h_grid.pack(fill="both", expand=True, padx=14)

        for c_idx, (peso, mw) in enumerate(zip(self.PESOS_COL_RESERVAS, self.MIN_W_RESERVAS)):
            h_grid.grid_columnconfigure(c_idx, weight=peso, uniform="col_res_cli", minsize=mw)
        h_grid.grid_rowconfigure(0, weight=1)

        cols_res = [
            ("HOTEL O TRANSPORTE", "w"),
            ("OPERADORA", "center"),
            ("TITULAR / CONTACTO", "w"),
            ("FOLIO", "center"),
            ("SALIDA", "center"),
            ("REGRESO", "center"),
            ("LÍMITE PAGO", "center"),
            ("ESTADO / DEUDA", "center"),
            ("ACCIONES", "center"),
        ]
        for c_idx, (t_col, anc) in enumerate(cols_res):
            ctk.CTkLabel(
                h_grid,
                text=t_col,
                anchor=anc,
                text_color="#6B8E7B",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            ).grid(row=0, column=c_idx, sticky="ew", padx=(8, 0) if c_idx == 0 else 0)

        self.scroll_res = ctk.CTkScrollableFrame(
            self.wrapper_res,
            corner_radius=0,
            fg_color="#101C16",
            scrollbar_button_color="#1E3529",
            scrollbar_button_hover_color="#284737"
        )
        self.scroll_res.grid(row=1, column=0, sticky="nsew")
        self.scroll_res.grid_columnconfigure(0, weight=1)

        barra_pag_r = ctk.CTkFrame(self.wrapper_res, height=40, corner_radius=0, fg_color="#13241C", border_width=1, border_color="#1E3529")
        barra_pag_r.grid(row=2, column=0, sticky="ew")
        barra_pag_r.grid_propagate(False)

        pag_r_box = ctk.CTkFrame(barra_pag_r, fg_color="transparent")
        pag_r_box.pack(expand=True)

        total_res = len(mis_reservas)
        self.total_paginas_reservas = max(1, math.ceil(total_res / self.ITEMS_POR_PAGINA))
        self.pagina_actual_reservas = max(1, min(self.pagina_actual_reservas, self.total_paginas_reservas))

        def _res_ant():
            if self.pagina_actual_reservas > 1:
                self.pagina_actual_reservas -= 1
                self.abrir_panel_cliente(cliente, reiniciar_pag_res=False)

        def _res_sig():
            if self.pagina_actual_reservas < self.total_paginas_reservas:
                self.pagina_actual_reservas += 1
                self.abrir_panel_cliente(cliente, reiniciar_pag_res=False)

        ctk.CTkButton(
            pag_r_box,
            text="« Anterior",
            width=80,
            height=28,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=11),
            state="normal" if self.pagina_actual_reservas > 1 else "disabled",
            command=_res_ant,
        ).pack(side="left", padx=10)

        ctk.CTkLabel(
            pag_r_box,
            text=f"Página {self.pagina_actual_reservas} de {self.total_paginas_reservas} • ({total_res} reservas)",
            text_color="#A7C4B5",
            font=GestorFuentes.fuente_texto(size=12),
        ).pack(side="left", padx=14)

        ctk.CTkButton(
            pag_r_box,
            text="Siguiente »",
            width=80,
            height=28,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            border_width=1,
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_titulo(size=11),
            state="normal" if self.pagina_actual_reservas < self.total_paginas_reservas else "disabled",
            command=_res_sig,
        ).pack(side="left", padx=10)

        fuente_celda_r = GestorFuentes.fuente_texto(size=13, weight="normal")
        if not mis_reservas:
            ctk.CTkLabel(
                self.scroll_res,
                text="Este cliente aún no tiene reservas registradas. Haz clic en '+ Nueva Reserva'.",
                text_color="#6B8E7B",
                font=fuente_celda_r,
            ).grid(row=0, column=0, pady=40)
            return

        ini_r = (self.pagina_actual_reservas - 1) * self.ITEMS_POR_PAGINA
        lote_res = mis_reservas[ini_r : ini_r + self.ITEMS_POR_PAGINA]
        hoy_dt = date.today()

        for r_idx, hab in enumerate(lote_res):
            num_viaje_global = ini_r + r_idx + 1

            gid = hab.get("id_grupo")
            g_info = self.grupos_mapa.get(gid, {}) if gid else {}
            es_grupal = bool(gid)

            f_in_raw = hab.get("fecha_entrada") or g_info.get("fecha_entrada")
            dt_in = Utilidades.str_to_date(f_in_raw)
            proximo_a_salir = False
            if dt_in:
                dias_para_salida = (dt_in - hoy_dt).days
                proximo_a_salir = 0 <= dias_para_salida <= 30

            if proximo_a_salir:
                fg_fila = "#1E3A2F"
                fg_hover = "#244A3C"
            elif es_grupal:
                fg_fila = "#15251D"
                fg_hover = "#1C2D47"
            else:
                fg_fila = "transparent"
                fg_hover = "#192F24"

            f_res = ctk.CTkFrame(self.scroll_res, height=52, corner_radius=6, fg_color=fg_fila)
            f_res.grid(row=r_idx, column=0, sticky="ew", padx=8, pady=2)
            f_res.grid_propagate(False)

            for c_idx, (peso, mw) in enumerate(zip(self.PESOS_COL_RESERVAS, self.MIN_W_RESERVAS)):
                f_res.grid_columnconfigure(c_idx, weight=peso, uniform="col_res_cli", minsize=mw)
            f_res.grid_rowconfigure(0, weight=1)

            f_res.bind("<Enter>", lambda e, f=f_res, hc=fg_hover: f.configure(fg_color=hc))
            f_res.bind("<Leave>", lambda e, f=f_res, fc=fg_fila: f.configure(fg_color=fc))

            hotel_o_transporte = self._obtener_hotel_o_transporte(hab, g_info)
            operadora_str = (hab.get("operadora") or g_info.get("operadora") or "N/A") if SessionManager.es_admin() else "Restringido"
            titular_str = hab.get("titular") or cliente["nombre"]
            tel_tit_fila = cliente.get("telefono") or "S/T"
            folio_str = (hab.get("folio") or g_info.get("folio") or "S/F") if SessionManager.es_admin() else "—"

            fecha_ida_str = self._formatear_fecha_corta(f_in_raw)
            fecha_reg_raw = hab.get("fecha_salida") or g_info.get("fecha_salida") or f_in_raw
            fecha_reg_str = self._formatear_fecha_corta(fecha_reg_raw)

            fecha_lim_raw = hab.get("fecha_limite_pago") or hab.get("fecha_liquidacion")
            fecha_lim_str = self._formatear_fecha_corta(fecha_lim_raw)

            saldo_val = float(hab.get("saldo_pendiente") or 0.0)
            es_liquidado = saldo_val <= 0.01 or str(hab.get("estado_pago", "")).lower().startswith("liquidado")
            esta_cerrado = self._es_viaje_cerrado(hab, g_info)

            chip = "👥" if es_grupal else "👤"
            prefijo_num = f"#{num_viaje_global}"
            texto_dest = f"{prefijo_num} {chip} {hotel_o_transporte}"

            lbl_dest = ctk.CTkLabel(
                f_res,
                text=texto_dest,
                anchor="w",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_texto(size=13, weight="bold"),
                cursor="hand2",
            )
            lbl_dest.grid(row=0, column=0, sticky="ew", padx=(12, 4))
            lbl_dest.bind("<Button-1>", lambda e, h_it=hab: self.abrir_formulario_reserva(cliente_pre=cliente, reserva_editar=h_it))

            ctk.CTkLabel(
                f_res,
                text=operadora_str,
                anchor="center",
                text_color="#FACC15" if SessionManager.es_admin() else "#6B8E7B",
                font=GestorFuentes.fuente_texto(size=13, weight="bold"),
            ).grid(row=0, column=1, sticky="ew", padx=2)

            ctk.CTkLabel(
                f_res,
                text=f"{titular_str}\n📞 {tel_tit_fila}",
                anchor="w",
                justify="left",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_texto(size=12),
            ).grid(row=0, column=2, sticky="ew", padx=4)

            ctk.CTkLabel(
                f_res,
                text=folio_str,
                anchor="center",
                text_color="#A7C4B5",
                font=fuente_celda_r,
            ).grid(row=0, column=3, sticky="ew")

            txt_ida = f"🚀 {fecha_ida_str}" if proximo_a_salir else fecha_ida_str
            ctk.CTkLabel(
                f_res,
                text=txt_ida,
                anchor="center",
                text_color="#34D399" if proximo_a_salir else "#F0FDF4",
                font=GestorFuentes.fuente_texto(size=13, weight="bold") if proximo_a_salir else fuente_celda_r,
            ).grid(row=0, column=4, sticky="ew")

            ctk.CTkLabel(
                f_res,
                text=fecha_reg_str,
                anchor="center",
                text_color="#F0FDF4",
                font=fuente_celda_r,
            ).grid(row=0, column=5, sticky="ew")

            ctk.CTkLabel(
                f_res,
                text=fecha_lim_str,
                anchor="center",
                text_color="#F0FDF4",
                font=fuente_celda_r,
            ).grid(row=0, column=6, sticky="ew")

            color_deuda = "#34D399" if es_liquidado else "#EAB308"
            texto_deuda = "Liquidado" if es_liquidado else f"${saldo_val:,.2f} Pdt."
            tag_viaje = "🔒 Cerrado" if esta_cerrado else "🟢 Abierto"
            ctk.CTkLabel(
                f_res,
                text=f"{texto_deuda}\n{tag_viaje}",
                anchor="center",
                text_color=color_deuda,
                font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            ).grid(row=0, column=7, sticky="ew")

            acc_box = ctk.CTkFrame(f_res, fg_color="transparent")
            acc_box.grid(row=0, column=8, sticky="nsew")

            btn_pagos = ctk.CTkButton(
                acc_box,
                text="Pagos →",
                width=72,
                height=28,
                corner_radius=6,
                fg_color="#065F46",
                hover_color="#047857",
                text_color="#D1FAE5",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda id_h=hab.get("id"): self.ir_a_pestana_pagos(id_h),
            )
            btn_pagos.pack(side="left", padx=(4, 2), pady=10)

            btn_toggle_cierre = ctk.CTkButton(
                acc_box,
                text="🔒" if not esta_cerrado else "🔓",
                width=32,
                height=28,
                corner_radius=6,
                fg_color="#182B21" if not esta_cerrado else "#16A34A",
                hover_color="#1E3529",
                font=GestorFuentes.fuente_titulo(size=12),
                command=lambda h_row=hab, cerr=esta_cerrado: self._alternar_cierre_manual_viaje(h_row, not cerr),
            )
            btn_toggle_cierre.pack(side="left", padx=2, pady=10)

            puede_eliminar = SessionManager.es_admin() or (
                SessionManager.es_asesor()
                and hab.get("asesor") == SessionManager.nombre_asesor
            )
            if puede_eliminar:
                btn_eliminar_res = ctk.CTkButton(
                    acc_box,
                    text="🗑",
                    width=32,
                    height=28,
                    corner_radius=6,
                    fg_color="#991B1B",
                    hover_color="#B91C1C",
                    font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                    command=lambda h_row=hab: self.eliminar_reserva(h_row),
                )
                btn_eliminar_res.pack(side="left", padx=(2, 4), pady=10)

    def _alternar_cierre_manual_viaje(self, hab, cerrar=True):
        id_hab = hab.get("id")
        if not id_hab:
            return
        accion_txt = "CERRAR" if cerrar else "REABRIR"
        if not messagebox.askyesno(
            "Estado del Viaje",
            f"¿Deseas {accion_txt} manualmente este viaje?",
        ):
            return

        notas_actuales = str(hab.get("notas") or "").replace("[VIAJE CERRADO]", "").strip()
        nuevas_notas = f"[VIAJE CERRADO] {notas_actuales}".strip() if cerrar else notas_actuales

        try:
            from base_datos import supabase
            try:
                supabase.table("habitaciones").update({
                    "viaje_cerrado": cerrar,
                    "notas": nuevas_notas,
                }).eq("id", id_hab).execute()
            except Exception:
                supabase.table("habitaciones").update({"notas": nuevas_notas}).eq("id", id_hab).execute()

            hab["viaje_cerrado"] = cerrar
            hab["notas"] = nuevas_notas
            CacheManager.invalidar_todo_operativo()
            self.cargar_datos_inteligente(forzar=True)
            if self.cliente_actual:
                self.abrir_panel_cliente(self.cliente_actual, reiniciar_pag_res=False)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo actualizar el estado del viaje:\n{e}")

    # =================================================================
    # SECCIÓN 4.5: ELIMINAR RESERVA (RPC ATÓMICO + VALIDACIÓN PAGOS)
    # =================================================================
    def eliminar_reserva(self, hab):
        id_hab = hab.get("id")
        if not id_hab:
            messagebox.showerror(
                "Error",
                "Esta reserva no tiene un ID válido para eliminar.",
                parent=self.winfo_toplevel(),
            )
            return

        if not SessionManager.es_admin():
            asesor_hab = hab.get("asesor")
            if asesor_hab and asesor_hab != SessionManager.nombre_asesor:
                messagebox.showerror(
                    "Acceso Denegado",
                    f"Esta reserva pertenece al asesor '{asesor_hab}'. "
                    "Solo él o el Administrador pueden eliminarla.",
                    parent=self.winfo_toplevel(),
                )
                return

        top_lvl = self.winfo_toplevel()

        # Verificar pagos activos reales en la base de datos
        monto_pagos_activos = float(hab.get("monto_abonado") or 0.0)
        try:
            from base_datos import supabase
            res_p = supabase.table("pagos").select("cantidad").eq("id_habitacion", id_hab).eq("tipo", "Ingreso").execute()
            if res_p.data is not None:
                monto_pagos_activos = sum(float(p.get("cantidad") or 0.0) for p in res_p.data)
        except Exception:
            pass

        if monto_pagos_activos > 0.009 and not SessionManager.es_admin():
            messagebox.showerror(
                "Operación Bloqueada (RBAC)",
                f"Esta reserva tiene abonos activos por ${monto_pagos_activos:,.2f}.\n\n"
                "Por seguridad contable, solo un Administrador puede eliminar reservas con pagos registrados.",
                parent=top_lvl,
            )
            return

        folio = (hab.get("folio") or "S/F") if SessionManager.es_admin() else f"#{id_hab}"
        titular = hab.get("titular") or "Sin titular"
        hotel = hab.get("hotel") or hab.get("transporte") or "Sin destino"
        saldo = float(hab.get("saldo_pendiente") or 0.0)

        aviso_pagos = (
            f"\n⚠️ REVERSIÓN CONTABLE: Se eliminarán y revertirán ${monto_pagos_activos:,.2f} en pagos activos registrados.\n"
            if monto_pagos_activos > 0.009
            else "\n• Sin abonos activos registrados.\n"
        )

        if not messagebox.askyesno(
            "Confirmar Eliminación Atómica de Reserva",
            f"¿Estás seguro de ELIMINAR esta reserva?\n\n"
            f"• Titular: {titular}\n"
            f"• Referencia: {folio}\n"
            f"• Destino/Hotel: {hotel}\n"
            f"• Saldo pendiente: ${saldo:,.2f}"
            f"{aviso_pagos}\n"
            "Se eliminarán en una sola transacción atómica:\n"
            "  - Pagos vinculados a esta habitación\n"
            "  - Movimientos de puntos y referidos (ledger)\n"
            "  - Recálculo automático de cuentas agrupadas\n\n"
            "Esta acción NO se puede deshacer.",
            parent=top_lvl,
        ):
            return

        try:
            FinanzasService.eliminar_entidad_operativa("habitacion", id_hab)

            if self.cliente_actual:
                cid_actual = self.cliente_actual.get("id")
                self.abrir_panel_cliente_por_id(cid_actual, forzar_recarga=True)
            else:
                self.cargar_datos_inteligente(forzar=True)

            messagebox.showinfo(
                "Reserva Eliminada",
                f"La reserva {folio} fue eliminada de forma atómica.",
                parent=top_lvl,
            )
        except PermisoDenegadoError as e:
            messagebox.showerror("Acceso Denegado", str(e), parent=top_lvl)
        except Exception as e:
            messagebox.showerror(
                "Error al Eliminar",
                f"No se pudo eliminar la reserva (transacción revertida):\n{e}",
                parent=top_lvl,
            )

    def ir_a_pestana_pagos(self, id_habitacion):
        if not id_habitacion:
            return
        origen_nav = None
        if self.cliente_actual and self.cliente_actual.get("id") is not None:
            origen_nav = {"vista": "clientes", "id": self.cliente_actual["id"]}

        raiz = self.winfo_toplevel()
        if hasattr(raiz, "mostrar_estado_cuenta"):
            raiz.mostrar_estado_cuenta(id_habitacion, origen=origen_nav)
        elif hasattr(self.master_app, "mostrar_estado_cuenta"):
            self.master_app.mostrar_estado_cuenta(id_habitacion, origen=origen_nav)

    # =================================================================
    # SECCIÓN 5: FORMULARIO PAGINADO DE CLIENTE
    # =================================================================
    def abrir_formulario_cliente(self, cliente_editar=None):
        es_edicion = cliente_editar is not None
        raw = cliente_editar["raw"] if es_edicion else {}

        modal = ctk.CTkToplevel(self)
        modal.title("Editar Cliente" if es_edicion else "Nuevo Cliente +")
        modal.geometry("600x520")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 300
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 260
        modal.geometry(f"600x520+{max(0, x)}+{max(0, y)}")

        header = ctk.CTkFrame(modal, height=64, fg_color="#101C16", corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        lbl_tit = ctk.CTkLabel(
            header,
            text="Paso 1: Identificación y Contacto",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color="#F0FDF4",
        )
        lbl_tit.pack(side="left", padx=24)

        lbl_paso = ctk.CTkLabel(
            header,
            text="Paso 1 de 2",
            font=GestorFuentes.fuente_texto(size=13),
            text_color="#EAB308",
        )
        lbl_paso.pack(side="right", padx=24)

        body = ctk.CTkFrame(modal, fg_color="#080E0B", corner_radius=0)
        body.pack(fill="both", expand=True)

        paginas = [ctk.CTkFrame(body, fg_color="transparent") for _ in range(2)]
        campos = {}

        def _campo(parent, label, clave, val_def="", placeholder="", validate_fn=None):
            f = ctk.CTkFrame(parent, fg_color="transparent")
            f.pack(fill="x", padx=38, pady=8)
            ctk.CTkLabel(f, text=label, font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
            e = ctk.CTkEntry(
                f,
                height=36,
                placeholder_text=placeholder,
                fg_color="#09110D",
                border_color="#284737",
                text_color="#F0FDF4",
                font=GestorFuentes.fuente_texto(size=13),
            )
            if validate_fn is not None:
                vcmd = (self.register(validate_fn), "%P")
                e.configure(validate="key", validatecommand=vcmd)
            e.pack(fill="x", pady=(2, 0))
            if val_def is not None and str(val_def) != "":
                e.insert(0, str(val_def))
            campos[clave] = e
            return e

        _campo(
            paginas[0],
            "1. Nombre Completo (*) [Obligatorio]",
            "nombre",
            raw.get("nombre", ""),
            "Ej. María Guadalupe Mendoza",
        )
        _campo(
            paginas[0],
            "2. Teléfono / WhatsApp",
            "telefono",
            raw.get("telefono", ""),
            "Ej. 33 1234 5678",
        )
        _campo(
            paginas[0],
            "3. Teléfono Adicional",
            "telefono_adicional",
            raw.get("telefono_adicional", ""),
            "Ej. 33 9876 5432 (Opcional)",
        )
        _campo(
            paginas[0],
            "4. Correo Electrónico",
            "correo",
            raw.get("correo", ""),
            "cliente@correo.com",
        )

        _campo(
            paginas[1],
            "1. Puntos Disponibles (Jarapoints)",
            "puntos",
            raw.get("puntos", 0),
            "0",
            validate_fn=Utilidades.validar_solo_numeros,
        )
        ent_pts_hist = _campo(
            paginas[1],
            "2. Puntos Históricos Acumulados",
            "puntos_historicos",
            raw.get("puntos_historicos", 0),
            "0",
            validate_fn=Utilidades.validar_solo_numeros,
        )
        _campo(
            paginas[1],
            "3. Saldo a Favor en Monedero ($)",
            "saldo_favor",
            raw.get("saldo_favor", 0.0),
            "0.00",
            validate_fn=Utilidades.validar_decimales,
        )

        f_info_auto = ctk.CTkFrame(paginas[1], fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        f_info_auto.pack(fill="x", padx=38, pady=(12, 4))
        lbl_preview_nivel = ctk.CTkLabel(
            f_info_auto,
            text="",
            font=GestorFuentes.fuente_texto(size=13),
            text_color="#EAB308",
        )
        lbl_preview_nivel.pack(padx=14, pady=10)

        def _actualizar_preview_nivel(_event=None):
            try:
                ph = int(ent_pts_hist.get().strip() or 0)
            except ValueError:
                ph = 0
            niv_auto = Utilidades.calcular_nivel_lealtad(ph)
            ref_ac = float(raw.get("referidos_acumulado") or 0.0)
            niv_emb = self._calcular_nivel_referidor_auto(ref_ac)
            lbl_preview_nivel.configure(
                text=f"Cálculo automático: Nivel Lealtad → {niv_auto}  |  Embajador → {niv_emb}"
            )

        ent_pts_hist.bind("<KeyRelease>", _actualizar_preview_nivel)
        _actualizar_preview_nivel()

        footer = ctk.CTkFrame(modal, height=58, fg_color="#101C16", corner_radius=0)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        estado_wiz = {"paso": 0}

        def _num(val, tipo=float):
            try:
                return tipo(str(val).replace(",", "").replace("$", "").strip() or 0)
            except ValueError:
                return tipo(0)

        def _guardar_cliente():
            if not Utilidades.validar_campos_llenos([campos["nombre"]]):
                messagebox.showwarning("Campo obligatorio", "Por favor ingresa el Nombre Completo del cliente.")
                _ir_paso(0)
                return

            nombre = campos["nombre"].get().strip()
            pts_disp = _num(campos["puntos"].get(), int)
            pts_hist = _num(campos["puntos_historicos"].get(), int)
            if pts_hist < pts_disp:
                pts_hist = pts_disp

            saldo_fav = _num(campos["saldo_favor"].get(), float)
            ref_acum = float(raw.get("referidos_acumulado") or 0.0)

            nivel_calculado_auto = Utilidades.calcular_nivel_lealtad(pts_hist)
            nivel_referidor_auto = self._calcular_nivel_referidor_auto(ref_acum)

            if not messagebox.askyesno(
                "Confirmar Guardado de Cliente",
                f"¿Estás seguro de guardar los datos del cliente '{nombre}'?\n\n"
                f"• Nivel Jarapoints asignado automáticamente: {nivel_calculado_auto}\n"
                f"• Nivel Embajador asignado automáticamente: {nivel_referidor_auto}",
            ):
                return

            payload = {
                "nombre": nombre,
                "telefono": campos["telefono"].get().strip(),
                "telefono_adicional": campos["telefono_adicional"].get().strip(),
                "correo": campos["correo"].get().strip(),
                "fecha_registro": raw.get("fecha_registro") or datetime.now().strftime("%Y-%m-%d"),
                "puntos": pts_disp,
                "puntos_historicos": pts_hist,
                "saldo_favor": saldo_fav,
                "nivel_calculado": nivel_calculado_auto,
                "nivel_referidor": nivel_referidor_auto,
                "asesor_asignado": raw.get("asesor_asignado") if es_edicion else SessionManager.nombre_asesor,
            }

            try:
                from base_datos import supabase

                def _guardar_cliente_seguro(p_data):
                    p = p_data.copy()
                    for _ in range(3):
                        try:
                            if es_edicion and raw.get("id"):
                                return supabase.table("clientes").update(p).eq("id", raw["id"]).execute()
                            else:
                                return supabase.table("clientes").insert(p).execute()
                        except Exception as ex_col:
                            err_s = str(ex_col)
                            if "telefono_adicional" in err_s:
                                p.pop("telefono_adicional", None)
                                continue
                            if "asesor_asignado" in err_s:
                                p.pop("asesor_asignado", None)
                                continue
                            raise ex_col

                _guardar_cliente_seguro(payload)

                CacheManager.invalidar_todo_operativo()
                modal.destroy()
                self.cargar_datos_inteligente(forzar=True)
                if self.cliente_actual and es_edicion:
                    self.volver_a_lista_clientes()
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo guardar el cliente:\n{e}")

        ctk.CTkButton(
            footer,
            text="Cancelar",
            width=90,
            height=34,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            font=GestorFuentes.fuente_titulo(size=12),
            command=modal.destroy,
        ).pack(side="left", padx=(20, 6), pady=12)

        btn_ant = ctk.CTkButton(
            footer,
            text="← Anterior",
            width=100,
            height=34,
            corner_radius=6,
            fg_color="#182B21",
            hover_color="#1E3529",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: _ir_paso(0),
        )
        btn_ant.pack(side="left", padx=6, pady=12)

        btn_sig = ctk.CTkButton(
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
        btn_sig.pack(side="right", padx=(6, 20), pady=12)

        btn_omitir = ctk.CTkButton(
            footer,
            text="Guardar Directo ✓",
            width=135,
            height=34,
            corner_radius=6,
            fg_color="transparent",
            hover_color="#182B21",
            border_width=1,
            border_color="#284737",
            text_color="#EAB308",
            font=GestorFuentes.fuente_titulo(size=12),
            command=_guardar_cliente,
        )

        def _ir_paso(p):
            if p > 0 and not Utilidades.validar_campos_llenos([campos["nombre"]]):
                messagebox.showwarning("Dato obligatorio", "Ingresa el Nombre Completo del cliente antes de avanzar.")
                return
            for pf in paginas:
                pf.pack_forget()
            estado_wiz["paso"] = p
            paginas[p].pack(fill="both", expand=True, pady=12)

            lbl_tit.configure(
                text="Paso 1: Identificación y Contacto" if p == 0 else "Paso 2: Balance y Monedero"
            )
            lbl_paso.configure(text=f"Paso {p + 1} de 2")
            btn_ant.configure(state="normal" if p > 0 else "disabled")
            btn_omitir.pack(side="right", padx=6, pady=12)

            if p == 0:
                btn_sig.configure(
                    text="Siguiente →",
                    fg_color="#16A34A",
                    hover_color="#15803D",
                    text_color="#FFFFFF",
                    command=lambda: _ir_paso(1),
                )
            else:
                _actualizar_preview_nivel()
                btn_sig.configure(
                    text="Guardar Cliente ✓",
                    fg_color="#065F46",
                    hover_color="#047857",
                    text_color="#D1FAE5",
                    command=_guardar_cliente,
                )

        _ir_paso(0)

    # =================================================================
    # SECCIÓN 6: FORMULARIO PAGINADO DE RESERVA
    # =================================================================
    def abrir_formulario_reserva(self, cliente_pre=None, reserva_editar=None):
        es_edicion = reserva_editar is not None
        raw_r = reserva_editar if es_edicion else {}

        if es_edicion and not SessionManager.es_admin():
            asesor_r = raw_r.get("asesor")
            if asesor_r and asesor_r != SessionManager.nombre_asesor:
                messagebox.showerror(
                    "Acceso Denegado",
                    f"Esta reserva pertenece al asesor '{asesor_r}'. Solo él o el Administrador pueden editarla.",
                    parent=self.winfo_toplevel()
                )
                return

        gid_actual = raw_r.get("id_grupo")
        g_info = self.grupos_mapa.get(gid_actual, {}) if gid_actual else {}

        edad_max_inf = int(g_info.get("edad_infante") or 2)
        edad_max_men = int(g_info.get("edad_menor") or 12)
        edad_max_jr = int(g_info.get("edad_junior") or 17)

        lista_asesores = self._obtener_lista_asesores_bd()
        lista_operadoras = self._obtener_lista_operadoras_bd()

        sugerencias_clientes = [
            {
                "label": f"{c['nombre']}  ({c['telefono'] or 'Sin Tel'}) — {c['nivel']}",
                "value": c["nombre"],
                "data": c,
            }
            for c in self.clientes_cache
        ]
        mapa_clientes_por_id = {c["id"]: c for c in self.clientes_cache if c.get("id")}
        mapa_clientes_por_nombre = {c["nombre"].strip().lower(): c for c in self.clientes_cache if c.get("nombre")}

        id_cli_ini = raw_r.get("id_cliente") or (cliente_pre["id"] if cliente_pre else None)
        cli_obj_ini = mapa_clientes_por_id.get(id_cli_ini) or cliente_pre or {}

        estado_seleccion = {
            "id_cliente": id_cli_ini,
            "id_responsable": raw_r.get("id_cliente_responsable") or id_cli_ini,
            "id_referente": raw_r.get("id_referente"),
        }

        modal = ctk.CTkToplevel(self)
        modal.title("Editar Reserva" if es_edicion else "Nueva Reserva +")
        modal.geometry("800x760")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 400
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 380
        modal.geometry(f"800x760+{max(0, x)}+{max(0, y)}")

        header = ctk.CTkFrame(modal, height=64, fg_color="#101C16", corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        lbl_tit = ctk.CTkLabel(
            header,
            text="Paso 1: Cliente, Contacto, Canal y Asesor",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color="#F0FDF4",
        )
        lbl_tit.pack(side="left", padx=24)

        lbl_paso = ctk.CTkLabel(
            header,
            text="Paso 1 de 4",
            font=GestorFuentes.fuente_texto(size=13),
            text_color="#EAB308",
        )
        lbl_paso.pack(side="right", padx=24)

        body = ctk.CTkFrame(modal, fg_color="#080E0B", corner_radius=0)
        body.pack(fill="both", expand=True)

        paginas = [ctk.CTkFrame(body, fg_color="transparent") for _ in range(4)]
        campos = {}

        # PASO 1
        titular_def = raw_r.get("titular") or cli_obj_ini.get("nombre", "")

        f_p1_1 = ctk.CTkFrame(paginas[0], fg_color="transparent")
        f_p1_1.pack(fill="x", padx=38, pady=(8, 4))
        ctk.CTkLabel(f_p1_1, text="1. Nombre del Titular / Cliente (*) [Obligatorio]", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")

        def _al_seleccionar_titular(cli_data):
            if not isinstance(cli_data, dict):
                return
            estado_seleccion["id_cliente"] = cli_data.get("id")
            if cli_data.get("telefono"):
                campos["telefono"].delete(0, "end")
                campos["telefono"].insert(0, str(cli_data.get("telefono")))
            if cli_data.get("telefono_adicional"):
                campos["telefono_adicional"].delete(0, "end")
                campos["telefono_adicional"].insert(0, str(cli_data.get("telefono_adicional")))
            if cli_data.get("correo"):
                campos["correo"].delete(0, "end")
                campos["correo"].insert(0, str(cli_data.get("correo")))

            ent_resp = campos.get("responsable_pago")
            if ent_resp is not None:
                nom_tit = str(cli_data.get("nombre", "")).strip()
                nom_resp_actual = ent_resp.get().strip()
                if (not nom_resp_actual) or (nom_resp_actual.lower() == str(titular_def).lower()):
                    ent_resp.delete(0, "end")
                    ent_resp.insert(0, nom_tit)
                    estado_seleccion["id_responsable"] = cli_data.get("id")

        ent_titular = CTkAutocompleteEntry(
            f_p1_1, suggestions=sugerencias_clientes, on_select=_al_seleccionar_titular,
            height=36, placeholder_text="Escribe para buscar cliente o registrar nuevo titular...",
            fg_color="#09110D", border_color="#284737",
            text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13)
        )
        ent_titular.pack(fill="x", pady=(2, 0))
        if titular_def:
            ent_titular.insert(0, str(titular_def))
        campos["titular"] = ent_titular

        f_p1_23 = ctk.CTkFrame(paginas[0], fg_color="transparent")
        f_p1_23.pack(fill="x", padx=38, pady=4)
        f_p1_23.grid_columnconfigure((0, 1), weight=1)

        box_tel1 = ctk.CTkFrame(f_p1_23, fg_color="transparent")
        box_tel1.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_tel1, text="2. Número Teléfono / WhatsApp (*) [Obligatorio]", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_tel1 = ctk.CTkEntry(box_tel1, height=36, placeholder_text="Ej. 33 1234 5678", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_tel1.pack(fill="x", pady=(2, 0))
        if cli_obj_ini.get("telefono"):
            ent_tel1.insert(0, str(cli_obj_ini.get("telefono")))
        campos["telefono"] = ent_tel1

        box_tel2 = ctk.CTkFrame(f_p1_23, fg_color="transparent")
        box_tel2.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_tel2, text="3. Número Adicional (Opcional)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_tel2 = ctk.CTkEntry(box_tel2, height=36, placeholder_text="Ej. 33 9876 5432", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_tel2.pack(fill="x", pady=(2, 0))
        if cli_obj_ini.get("telefono_adicional"):
            ent_tel2.insert(0, str(cli_obj_ini.get("telefono_adicional")))
        campos["telefono_adicional"] = ent_tel2

        f_p1_45 = ctk.CTkFrame(paginas[0], fg_color="transparent")
        f_p1_45.pack(fill="x", padx=38, pady=4)
        f_p1_45.grid_columnconfigure((0, 1), weight=1)

        box_correo = ctk.CTkFrame(f_p1_45, fg_color="transparent")
        box_correo.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_correo, text="4. Correo Electrónico (Opcional)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_correo = ctk.CTkEntry(box_correo, height=36, placeholder_text="cliente@correo.com", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_correo.pack(fill="x", pady=(2, 0))
        if cli_obj_ini.get("correo"):
            ent_correo.insert(0, str(cli_obj_ini.get("correo")))
        campos["correo"] = ent_correo

        box_contacto_wa = ctk.CTkFrame(f_p1_45, fg_color="transparent")
        box_contacto_wa.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_contacto_wa, text="5. Nombre Contacto (Agenda / WhatsApp)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_contacto_wa = ctk.CTkEntry(box_contacto_wa, height=36, placeholder_text="Ej. Lupita Vallarta", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_contacto_wa.pack(fill="x", pady=(2, 0))
        if raw_r.get("nombre_contacto"):
            ent_contacto_wa.insert(0, str(raw_r.get("nombre_contacto")))
        campos["nombre_contacto"] = ent_contacto_wa

        f_p1_67 = ctk.CTkFrame(paginas[0], fg_color="transparent")
        f_p1_67.pack(fill="x", padx=38, pady=4)
        f_p1_67.grid_columnconfigure((0, 1), weight=1)

        box_canal = ctk.CTkFrame(f_p1_67, fg_color="transparent")
        box_canal.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_canal, text="6. Canal de Captación / ¿Cómo reservó?", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_canal = CTkAutocompleteEntry(box_canal, suggestions=self.CANALES_CAPTACION, show_on_focus=True, height=36, placeholder_text="Selecciona o escribe...", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_canal.pack(fill="x", pady=(2, 0))
        ent_canal.insert(0, str(raw_r.get("canal_captacion") or raw_r.get("como_reservo") or "WhatsApp Directo"))
        campos["canal_captacion"] = ent_canal

        box_resp = ctk.CTkFrame(f_p1_67, fg_color="transparent")
        box_resp.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_resp, text="7. Responsable de Pago (Por defecto titular)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")

        def _al_seleccionar_responsable(cli_data):
            if isinstance(cli_data, dict):
                estado_seleccion["id_responsable"] = cli_data.get("id")

        ent_responsable = CTkAutocompleteEntry(
            box_resp,
            suggestions=sugerencias_clientes,
            on_select=_al_seleccionar_responsable,
            height=36,
            placeholder_text="Escribe para buscar responsable de pago...",
            fg_color="#09110D",
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_texto(size=13),
        )
        ent_responsable.pack(fill="x", pady=(2, 0))

        resp_id_ini = estado_seleccion.get("id_responsable")
        resp_nom_ini = (
            mapa_clientes_por_id[resp_id_ini]["nombre"]
            if resp_id_ini in mapa_clientes_por_id
            else titular_def
        )
        if resp_nom_ini:
            ent_responsable.insert(0, str(resp_nom_ini))
        campos["responsable_pago"] = ent_responsable

        def _sync_titular_a_responsable(_e=None):
            nom_t = ent_titular.get().strip()
            if not nom_t:
                return
            cli_match = mapa_clientes_por_nombre.get(nom_t.lower())
            if cli_match:
                _al_seleccionar_titular(cli_match)
            else:
                nom_resp_actual = ent_responsable.get().strip()
                if not nom_resp_actual:
                    ent_responsable.delete(0, "end")
                    ent_responsable.insert(0, nom_t)
                    estado_seleccion["id_responsable"] = None

        ent_titular.bind("<FocusOut>", _sync_titular_a_responsable, add="+")

        f_p1_8 = ctk.CTkFrame(paginas[0], fg_color="transparent")
        f_p1_8.pack(fill="x", padx=38, pady=4)
        ctk.CTkLabel(f_p1_8, text="8. Asesor Asignado *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            asesor_actual = SessionManager.nombre_asesor
            lista_asesores_despliegue = [asesor_actual]
        else:
            asesor_actual = (
                raw_r.get("asesor")
                or (cliente_pre.get("asesor") if cliente_pre and cliente_pre.get("asesor") != "General" else None)
                or (lista_asesores[0] if lista_asesores else "Asesor 1")
            )
            if asesor_actual and asesor_actual not in lista_asesores:
                lista_asesores = [asesor_actual] + lista_asesores
            lista_asesores_despliegue = lista_asesores

        cmb_asesor = ctk.CTkOptionMenu(
            f_p1_8, values=lista_asesores_despliegue, height=36, fg_color="#09110D",
            button_color="#182B21", button_hover_color="#1E3529",
            font=GestorFuentes.fuente_texto(size=13)
        )
        cmb_asesor.pack(fill="x", pady=(2, 0))
        cmb_asesor.set(asesor_actual)

        if SessionManager.es_asesor():
            cmb_asesor.configure(state="disabled")
        else:
            cmb_asesor.configure(state="normal")

        campos["asesor"] = cmb_asesor

        # PASO 2
        f_p2_1 = ctk.CTkFrame(paginas[1], fg_color="transparent")
        f_p2_1.pack(fill="x", padx=38, pady=(6, 4))
        ctk.CTkLabel(f_p2_1, text="1. Destino (*) [Obligatorio]", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_destino = ctk.CTkEntry(f_p2_1, height=36, placeholder_text="Ej. Puerto Vallarta / Riviera Maya", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_destino.pack(fill="x", pady=(2, 0))
        ent_destino.insert(0, str(raw_r.get("destino") or g_info.get("nombre_grupo") or ""))
        campos["destino"] = ent_destino

        f_p2_mod = ctk.CTkFrame(paginas[1], fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        f_p2_mod.pack(fill="x", padx=38, pady=6)
        top_mod = ctk.CTkFrame(f_p2_mod, fg_color="transparent")
        top_mod.pack(fill="x", padx=14, pady=(8, 4))
        ctk.CTkLabel(top_mod, text="Modalidad de Reserva:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#EAB308").pack(side="left")

        seg_modalidad = ctk.CTkSegmentedButton(top_mod, values=["Solo Hotel", "Solo Transporte"], selected_color="#16A34A", selected_hover_color="#15803D", font=GestorFuentes.fuente_titulo(size=12, weight="bold"))
        seg_modalidad.pack(side="right")

        f_p2_23 = ctk.CTkFrame(f_p2_mod, fg_color="transparent")
        f_p2_23.pack(fill="x", padx=14, pady=(0, 10))
        f_p2_23.grid_columnconfigure((0, 1), weight=1)

        box_hotel = ctk.CTkFrame(f_p2_23, fg_color="transparent")
        box_hotel.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_hotel, text="2. Hotel (* si elige Solo Hotel)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_hotel = ctk.CTkEntry(box_hotel, height=36, placeholder_text="Nombre del Hotel", fg_color="#080E0B", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_hotel.pack(fill="x", pady=(2, 0))
        campos["hotel"] = ent_hotel

        box_trans = ctk.CTkFrame(f_p2_23, fg_color="transparent")
        box_trans.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_trans, text="3. Transporte (* si elige Solo Transporte)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_transporte = CTkAutocompleteEntry(box_trans, suggestions=["Autobús Charter", "Vuelo Redondo", "Camioneta Sprinter VIP"], show_on_focus=True, height=36, placeholder_text="Tipo de Transporte...", fg_color="#080E0B", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_transporte.pack(fill="x", pady=(2, 0))
        campos["transporte"] = ent_transporte

        def _cambiar_modalidad_exclusiva(valor_mod):
            if valor_mod == "Solo Hotel":
                ent_hotel.configure(state="normal", fg_color="#080E0B")
                ent_transporte.hide_popup()
                ent_transporte.delete(0, "end")
                ent_transporte.configure(state="disabled", fg_color="#09110D")
            else:
                ent_transporte.configure(state="normal", fg_color="#080E0B")
                ent_hotel.delete(0, "end")
                ent_hotel.configure(state="disabled", fg_color="#09110D")
                if "cmb_tipo_hab" in locals():
                    cmb_tipo_hab.set("N/A - Solo Transporte")

        seg_modalidad.configure(command=_cambiar_modalidad_exclusiva)
        hotel_ini_raw = str(raw_r.get("hotel") or g_info.get("hotel") or "").strip()
        trans_ini_raw = str(raw_r.get("transporte") or "").strip()
        if (hotel_ini_raw.lower() == "solo transporte") or (trans_ini_raw and not hotel_ini_raw):
            seg_modalidad.set("Solo Transporte")
            ent_transporte.insert(0, trans_ini_raw or "Autobús Charter")
            _cambiar_modalidad_exclusiva("Solo Transporte")
        else:
            seg_modalidad.set("Solo Hotel")
            if hotel_ini_raw and hotel_ini_raw.lower() != "solo transporte":
                ent_hotel.insert(0, hotel_ini_raw)
            _cambiar_modalidad_exclusiva("Solo Hotel")

        f_p2_45 = ctk.CTkFrame(paginas[1], fg_color="transparent")
        f_p2_45.pack(fill="x", padx=38, pady=4)
        f_p2_45.grid_columnconfigure((0, 1), weight=1)

        box_op = ctk.CTkFrame(f_p2_45, fg_color="transparent")
        box_op.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_op, text="4. Operadora Mayorista", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_operadora = CTkAutocompleteEntry(box_op, suggestions=lista_operadoras, show_on_focus=True, height=36, placeholder_text="laoperadora.com, Imacop, etc.", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_operadora.pack(fill="x", pady=(2, 0))
        if SessionManager.es_admin():
            ent_operadora.insert(0, str(raw_r.get("operadora") or g_info.get("operadora") or "laoperadora.com"))
        else:
            ent_operadora.insert(0, "laoperadora.com")
        campos["operadora"] = ent_operadora

        box_folio = ctk.CTkFrame(f_p2_45, fg_color="transparent")
        box_folio.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_folio, text="5. Folio Reserva / Asiento", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_folio = ctk.CTkEntry(box_folio, height=36, placeholder_text="Ej. LOC-84920", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_folio.pack(fill="x", pady=(2, 0))
        if SessionManager.es_admin():
            ent_folio.insert(0, str(raw_r.get("folio") or g_info.get("folio") or "Pendiente"))
        else:
            ent_folio.insert(0, "Pendiente")
        campos["folio"] = ent_folio

        f_p2_67 = ctk.CTkFrame(paginas[1], fg_color="transparent")
        f_p2_67.pack(fill="x", padx=38, pady=4)
        f_p2_67.grid_columnconfigure((0, 1), weight=1)

        box_f_ida = ctk.CTkFrame(f_p2_67, fg_color="transparent")
        box_f_ida.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_f_ida, text="6. Fecha Salida (DD/MM/YYYY) *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_fecha_viaje = ctk.CTkEntry(box_f_ida, height=36, placeholder_text="DD/MM/YYYY", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_fecha_viaje.pack(fill="x", pady=(2, 0))
        f_in_raw = raw_r.get("fecha_entrada") or g_info.get("fecha_entrada") or "01/11/2026"
        ent_fecha_viaje.insert(0, Utilidades.db_to_str_date(str(f_in_raw)))
        campos["fecha_entrada"] = ent_fecha_viaje

        box_f_reg = ctk.CTkFrame(f_p2_67, fg_color="transparent")
        box_f_reg.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_f_reg, text="7. Fecha Regreso (DD/MM/YYYY) *", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_fecha_regreso = ctk.CTkEntry(box_f_reg, height=36, placeholder_text="DD/MM/YYYY", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_fecha_regreso.pack(fill="x", pady=(2, 0))
        f_out_raw = raw_r.get("fecha_salida") or g_info.get("fecha_salida") or "04/11/2026"
        ent_fecha_regreso.insert(0, Utilidades.db_to_str_date(str(f_out_raw)))
        campos["fecha_salida"] = ent_fecha_regreso

        # PASO 3
        vcmd_dec = (self.register(Utilidades.validar_decimales), "%P")

        f_p3_12 = ctk.CTkFrame(paginas[2], fg_color="transparent")
        f_p3_12.pack(fill="x", padx=38, pady=(8, 4))
        f_p3_12.grid_columnconfigure((0, 1), weight=1)

        box_tar = ctk.CTkFrame(f_p3_12, fg_color="transparent")
        box_tar.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_tar, text="1. Tarifa Total / Costo ($) (*) [Obligatorio]", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_tarifa = ctk.CTkEntry(box_tar, height=36, validate="key", validatecommand=vcmd_dec, fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_tarifa.pack(fill="x", pady=(2, 0))
        ent_tarifa.insert(0, str(raw_r.get("costo_habitacion", 0.0)))
        campos["costo_habitacion"] = ent_tarifa

        box_abo = ctk.CTkFrame(f_p3_12, fg_color="transparent")
        box_abo.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_abo, text="2. Monto Abonado Inicial ($)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_abonado = ctk.CTkEntry(box_abo, height=36, validate="key", validatecommand=vcmd_dec, fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_abonado.pack(fill="x", pady=(2, 0))
        ent_abonado.insert(0, str(raw_r.get("monto_abonado", 0.0)))
        if es_edicion:
            ent_abonado.configure(state="readonly", fg_color="#101C16", text_color="#34D399")
        campos["monto_abonado"] = ent_abonado

        f_p3_plan = ctk.CTkFrame(paginas[2], fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        f_p3_plan.pack(fill="x", padx=38, pady=6)

        f_plan_sub = ctk.CTkFrame(f_p3_plan, fg_color="transparent")
        f_plan_sub.pack(fill="x", padx=14, pady=10)
        f_plan_sub.grid_columnconfigure(0, weight=1)
        f_plan_sub.grid_columnconfigure(1, weight=2)

        box_frec = ctk.CTkFrame(f_plan_sub, fg_color="transparent")
        box_frec.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkLabel(box_frec, text="Frecuencia de Abonos:", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#EAB308").pack(anchor="w")

        frec_opciones = ["Único / Al Límite", "Semanal", "Quincenal", "Mensual"]
        frec_def = raw_r.get("frecuencia_pago") or "Único / Al Límite"
        if frec_def not in frec_opciones:
            frec_def = "Único / Al Límite"

        cmb_frecuencia = ctk.CTkOptionMenu(
            box_frec, values=frec_opciones, height=34,
            fg_color="#080E0B", button_color="#182B21",
            button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=13)
        )
        cmb_frecuencia.pack(fill="x", pady=(2, 0))
        cmb_frecuencia.set(frec_def)
        campos["frecuencia_pago"] = cmb_frecuencia

        box_badge_plan = ctk.CTkFrame(f_plan_sub, fg_color="#064E3B", corner_radius=6, border_width=1, border_color="#047857")
        box_badge_plan.grid(row=0, column=1, sticky="nsew", padx=(5, 0))

        lbl_plan_cuota = ctk.CTkLabel(
            box_badge_plan, text="Calculando plan...",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#34D399"
        )
        lbl_plan_cuota.pack(expand=True, padx=12, pady=6)

        def _actualizar_plan_pagos_ui(_event=None):
            try:
                c_val = float(str(ent_tarifa.get()).replace(",", "").replace("$", "").strip() or 0.0)
                a_val = float(str(ent_abonado.get()).replace(",", "").replace("$", "").strip() or 0.0)
                s_pdt = max(0.0, c_val - a_val)
                f_lim = ent_fl_cli.get().strip() if "fecha_limite_pago" in campos else ""
                f_frec = cmb_frecuencia.get()

                cuota, n_pagos, f_prox, _ = Utilidades.calcular_plan_pagos(s_pdt, None, f_lim, f_frec)

                if s_pdt <= 0.01:
                    lbl_plan_cuota.configure(text="Reserva liquidada (Sin saldo pendiente)", text_color="#34D399")
                elif f_frec == "Único / Al Límite":
                    lbl_plan_cuota.configure(text=f"Pago único al límite: ${s_pdt:,.2f}", text_color="#F0FDF4")
                else:
                    f_prox_str = f_prox.strftime("%d/%m/%Y")
                    lbl_plan_cuota.configure(
                        text=f"Plan pactado: {n_pagos} pagos de ${cuota:,.2f} ({f_frec}) | Próx: {f_prox_str}",
                        text_color="#EAB308"
                    )
            except Exception:
                lbl_plan_cuota.configure(text="Ingresa tarifa y fechas válidas", text_color="#6B8E7B")

        cmb_frecuencia.configure(command=lambda e: _actualizar_plan_pagos_ui())

        f_p3_34 = ctk.CTkFrame(paginas[2], fg_color="transparent")
        f_p3_34.pack(fill="x", padx=38, pady=4)
        f_p3_34.grid_columnconfigure((0, 1), weight=1)

        box_pct_com = ctk.CTkFrame(f_p3_34, fg_color="transparent")
        box_pct_com.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_pct_com, text="3. Porcentaje de Comisión (%)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_pct_com = ctk.CTkEntry(box_pct_com, height=36, validate="key", validatecommand=vcmd_dec, fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_pct_com.pack(fill="x", pady=(2, 0))
        ent_pct_com.insert(0, str(raw_r.get("porcentaje_comision") or raw_r.get("comision_pct") or "10"))
        campos["porcentaje_comision"] = ent_pct_com

        box_monto_com = ctk.CTkFrame(f_p3_34, fg_color="transparent")
        box_monto_com.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_monto_com, text="4. Monto de Comisión ($) [Tiempo real]", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_monto_com = ctk.CTkEntry(box_monto_com, height=36, fg_color="#101C16", border_color="#284737", text_color="#34D399", font=GestorFuentes.fuente_texto(size=13, weight="bold"))
        ent_monto_com.pack(fill="x", pady=(2, 0))
        campos["monto_comision"] = ent_monto_com

        def _recalcular_comision_tiempo_real(_event=None):
            try:
                t_val = float(ent_tarifa.get().replace(",", "").replace("$", "").strip() or 0.0)
            except ValueError:
                t_val = 0.0
            try:
                p_val = float(ent_pct_com.get().replace(",", "").replace("%", "").strip() or 0.0)
            except ValueError:
                p_val = 0.0
            monto_c = t_val * (p_val / 100.0)
            ent_monto_com.configure(state="normal")
            ent_monto_com.delete(0, "end")
            ent_monto_com.insert(0, f"{monto_c:.2f}")
            ent_monto_com.configure(state="readonly")
            _actualizar_plan_pagos_ui()

        ent_tarifa.bind("<KeyRelease>", _recalcular_comision_tiempo_real, add="+")
        ent_abonado.bind("<KeyRelease>", _recalcular_comision_tiempo_real, add="+")
        ent_pct_com.bind("<KeyRelease>", _recalcular_comision_tiempo_real, add="+")
        _recalcular_comision_tiempo_real()

        f_p3_56 = ctk.CTkFrame(paginas[2], fg_color="transparent")
        f_p3_56.pack(fill="x", padx=38, pady=4)
        f_p3_56.grid_columnconfigure((0, 1), weight=1)

        box_fl_hotel = ctk.CTkFrame(f_p3_56, fg_color="transparent")
        box_fl_hotel.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_fl_hotel, text="5. Fecha Límite Pago Hotel (DD/MM/YYYY)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_fl_hotel = ctk.CTkEntry(box_fl_hotel, height=36, placeholder_text="DD/MM/YYYY", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_fl_hotel.pack(fill="x", pady=(2, 0))
        fl_hotel_ini = str(raw_r.get("fecha_liquidacion") or raw_r.get("fecha_limite_hotel") or "")
        if fl_hotel_ini:
            ent_fl_hotel.insert(0, Utilidades.db_to_str_date(fl_hotel_ini))
        campos["fecha_limite_hotel"] = ent_fl_hotel

        box_fl_cli = ctk.CTkFrame(f_p3_56, fg_color="transparent")
        box_fl_cli.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_fl_cli, text="6. Fecha Límite Pago Cliente (DD/MM/YYYY)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_fl_cli = ctk.CTkEntry(box_fl_cli, height=36, placeholder_text="DD/MM/YYYY", fg_color="#09110D", border_color="#284737", text_color="#EAB308", font=GestorFuentes.fuente_texto(size=13))
        ent_fl_cli.pack(fill="x", pady=(2, 0))
        campos["fecha_limite_pago"] = ent_fl_cli

        def _autosugerir_fecha_limite_cliente(_event=None):
            f_viaje_txt = ent_fecha_viaje.get().strip()
            sugerida_ddmmyyyy = Utilidades.calcular_fecha_limite_pago(f_viaje_txt)
            if sugerida_ddmmyyyy:
                ent_fl_cli.delete(0, "end")
                ent_fl_cli.insert(0, sugerida_ddmmyyyy)
                if not ent_fl_hotel.get().strip():
                    ent_fl_hotel.insert(0, sugerida_ddmmyyyy)
            _actualizar_plan_pagos_ui()

        if raw_r.get("fecha_limite_pago"):
            ent_fl_cli.insert(0, Utilidades.db_to_str_date(str(raw_r.get("fecha_limite_pago"))))
        else:
            _autosugerir_fecha_limite_cliente()

        ent_fl_cli.bind("<KeyRelease>", lambda e: _actualizar_plan_pagos_ui(), add="+")
        ent_fecha_viaje.bind("<KeyRelease>", _autosugerir_fecha_limite_cliente, add="+")
        ent_fecha_viaje.bind("<FocusOut>", _autosugerir_fecha_limite_cliente, add="+")

        f_p3_7 = ctk.CTkFrame(paginas[2], fg_color="transparent")
        f_p3_7.pack(fill="x", padx=38, pady=4)
        f_p3_7.grid_columnconfigure((0, 1), weight=1)

        box_ref = ctk.CTkFrame(f_p3_7, fg_color="transparent")
        box_ref.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_ref, text="7. Cliente Referidor / Embajador (Opcional)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")

        def _al_seleccionar_referidor(cli_data):
            if isinstance(cli_data, dict):
                estado_seleccion["id_referente"] = cli_data.get("id")

        ent_referidor = CTkAutocompleteEntry(box_ref, suggestions=sugerencias_clientes, on_select=_al_seleccionar_referidor, height=36, placeholder_text="Cliente que recomendó...", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_referidor.pack(fill="x", pady=(2, 0))
        ref_id_ini = estado_seleccion.get("id_referente")
        if ref_id_ini and ref_id_ini in mapa_clientes_por_id:
            ent_referidor.insert(0, mapa_clientes_por_id[ref_id_ini]["nombre"])
        campos["cliente_referidor"] = ent_referidor

        box_concepto = ctk.CTkFrame(f_p3_7, fg_color="transparent")
        box_concepto.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_concepto, text="Concepto / Tipo de Viaje", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        cmb_concepto = ctk.CTkOptionMenu(box_concepto, values=self.CONCEPTOS_VENTA, height=36, fg_color="#09110D", button_color="#182B21", button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=13))
        cmb_concepto.pack(fill="x", pady=(2, 0))
        concepto_ini = str(raw_r.get("concepto_venta") or ("Paquete Grupal" if gid_actual else "Nacional Playa"))
        if concepto_ini not in self.CONCEPTOS_VENTA:
            cmb_concepto.configure(values=self.CONCEPTOS_VENTA + [concepto_ini])
        cmb_concepto.set(concepto_ini)
        campos["concepto_venta"] = cmb_concepto

        # PASO 4
        scroll_pasajeros = ctk.CTkScrollableFrame(paginas[3], fg_color="transparent")
        scroll_pasajeros.pack(fill="both", expand=True, padx=16, pady=4)

        lista_adultos_widgets = []
        lista_ninos_widgets = []

        card_adultos = ctk.CTkFrame(scroll_pasajeros, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        card_adultos.pack(fill="x", padx=20, pady=(6, 10))
        top_ad = ctk.CTkFrame(card_adultos, fg_color="transparent")
        top_ad.pack(fill="x", padx=16, pady=(10, 4))
        ctk.CTkLabel(top_ad, text="1. Adultos (Acompañantes adicionales al titular)", font=GestorFuentes.fuente_titulo(size=14, weight="bold"), text_color="#F0FDF4").pack(side="left")

        cont_filas_adultos = ctk.CTkFrame(card_adultos, fg_color="transparent")
        cont_filas_adultos.pack(fill="x", padx=16, pady=(0, 10))

        def _agregar_fila_adulto(nom_val=""):
            fila = ctk.CTkFrame(cont_filas_adultos, fg_color="transparent")
            fila.pack(fill="x", pady=2)
            num_idx = len(lista_adultos_widgets) + 1
            lbl_num = ctk.CTkLabel(fila, text=f"Adulto #{num_idx}", width=75, anchor="w", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), text_color="#EAB308")
            lbl_num.pack(side="left", padx=(0, 4))
            ent_nom = ctk.CTkEntry(fila, placeholder_text="Nombre completo del acompañante adulto", height=34, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_nom.pack(side="left", fill="x", expand=True, padx=4)
            if nom_val:
                ent_nom.insert(0, nom_val)

            info_w = {"frame": fila, "entry_nombre": ent_nom, "lbl_num": lbl_num}

            def _quitar_adulto():
                if info_w in lista_adultos_widgets:
                    lista_adultos_widgets.remove(info_w)
                fila.destroy()
                for idx_r, w_rest in enumerate(lista_adultos_widgets, start=1):
                    w_rest["lbl_num"].configure(text=f"Adulto #{idx_r}")

            ctk.CTkButton(fila, text="✕", width=30, height=30, corner_radius=6, fg_color="#991B1B", hover_color="#B91C1C", command=_quitar_adulto).pack(side="left", padx=(4, 0))
            lista_adultos_widgets.append(info_w)

        ctk.CTkButton(top_ad, text="+ Agregar Adulto", width=145, height=30, corner_radius=6, fg_color="#065F46", hover_color="#047857", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _agregar_fila_adulto("")).pack(side="right")

        card_ninos = ctk.CTkFrame(scroll_pasajeros, fg_color="#101C16", corner_radius=8, border_width=1, border_color="#1E3529")
        card_ninos.pack(fill="x", padx=20, pady=6)
        top_ni = ctk.CTkFrame(card_ninos, fg_color="transparent")
        top_ni.pack(fill="x", padx=16, pady=(10, 2))
        ctk.CTkLabel(top_ni, text="2. Juniors / Menores / Infantes (Clasificación por Edad)", font=GestorFuentes.fuente_titulo(size=14, weight="bold"), text_color="#EAB308").pack(side="left")

        ctk.CTkLabel(card_ninos, text=f"Infante (0 a {edad_max_inf} años) | Menor ({edad_max_inf + 1} a {edad_max_men} años) | Junior ({edad_max_men + 1} a {edad_max_jr} años)", font=GestorFuentes.fuente_texto(size=12), text_color="#6B8E7B").pack(anchor="w", padx=16, pady=(0, 6))

        cont_filas_ninos = ctk.CTkFrame(card_ninos, fg_color="transparent")
        cont_filas_ninos.pack(fill="x", padx=16, pady=(0, 10))

        def _agregar_fila_nino_auto(nom_val="", edad_val="", cat_origen="menor"):
            fila = ctk.CTkFrame(cont_filas_ninos, fg_color="transparent")
            fila.pack(fill="x", pady=2)
            ent_nom = ctk.CTkEntry(fila, placeholder_text="Nombre completo", height=34, fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_nom.pack(side="left", fill="x", expand=True, padx=(0, 6))
            if nom_val:
                ent_nom.insert(0, nom_val)

            ent_ed = ctk.CTkEntry(fila, placeholder_text="Edad", width=70, height=34, justify="center", validate="key", validatecommand=(self.register(Utilidades.validar_solo_numeros), "%P"), fg_color="#080E0B", border_color="#284737", font=GestorFuentes.fuente_texto(size=13))
            ent_ed.pack(side="left", padx=4)
            if edad_val != "":
                ent_ed.insert(0, str(edad_val))

            lbl_badge_cat = ctk.CTkLabel(fila, text="Escribe edad", width=90, height=28, corner_radius=6, fg_color="#13241C", text_color="#F0FDF4", font=GestorFuentes.fuente_titulo(size=11, weight="bold"))
            lbl_badge_cat.pack(side="left", padx=6)

            info_nino = {"frame": fila, "entry_nombre": ent_nom, "entry_edad": ent_ed, "lbl_badge": lbl_badge_cat, "categoria_origen": cat_origen}

            def _actualizar_etiqueta_edad(_event=None):
                ed_str = ent_ed.get().strip()
                if not ed_str:
                    lbl_badge_cat.configure(text=cat_origen.capitalize(), fg_color="#854D0E", text_color="#FEF08A")
                    return
                cat = self._clasificar_por_edad(ed_str, edad_max_inf, edad_max_men, fallback=cat_origen)
                if cat == "infante":
                    lbl_badge_cat.configure(text="Infante", fg_color="#065F46", text_color="#BFDBFE")
                elif cat == "menor":
                    lbl_badge_cat.configure(text="Menor", fg_color="#854D0E", text_color="#FEF08A")
                else:
                    lbl_badge_cat.configure(text="Junior", fg_color="#065F46", text_color="#D1FAE5")

            ent_ed.bind("<KeyRelease>", _actualizar_etiqueta_edad)
            _actualizar_etiqueta_edad()

            def _quitar_nino():
                if info_nino in lista_ninos_widgets:
                    lista_ninos_widgets.remove(info_nino)
                fila.destroy()

            ctk.CTkButton(fila, text="✕", width=30, height=30, corner_radius=6, fg_color="#991B1B", hover_color="#B91C1C", command=_quitar_nino).pack(side="left", padx=(4, 0))
            lista_ninos_widgets.append(info_nino)

        ctk.CTkButton(top_ni, text="+ Agregar Jr / Menor / Infante", width=195, height=30, corner_radius=6, fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _agregar_fila_nino_auto("", "", "menor")).pack(side="right")

        acomp_ini = self._desglosar_cadena_pasajeros(raw_r.get("acompanantes", "") if es_edicion else "", con_edad=False)
        if not es_edicion and not acomp_ini:
            acomp_ini = [{"nombre": ""}]
        for ad_item in acomp_ini:
            _agregar_fila_adulto(ad_item.get("nombre", ""))

        if es_edicion:
            for n_item in (self._desglosar_cadena_pasajeros(raw_r.get("juniors", ""), con_edad=True, categoria_fija="junior") +
                           self._desglosar_cadena_pasajeros(raw_r.get("menores", ""), con_edad=True, categoria_fija="menor") +
                           self._desglosar_cadena_pasajeros(raw_r.get("infantes", ""), con_edad=True, categoria_fija="infante")):
                _agregar_fila_nino_auto(n_item.get("nombre", ""), n_item.get("edad", ""), n_item.get("categoria_origen", "menor"))

        f_p4_34 = ctk.CTkFrame(scroll_pasajeros, fg_color="transparent")
        f_p4_34.pack(fill="x", padx=20, pady=6)
        f_p4_34.grid_columnconfigure((0, 1), weight=1)

        tipos_hab_opciones = ["Doble", "Triple", "Cuádruple", "Sencilla", "Familiar", "N/A - Solo Transporte"]
        box_th = ctk.CTkFrame(f_p4_34, fg_color="transparent")
        box_th.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkLabel(box_th, text="3. Tipo de Habitación", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        cmb_tipo_hab = ctk.CTkOptionMenu(box_th, values=tipos_hab_opciones, height=36, fg_color="#09110D", button_color="#182B21", button_hover_color="#1E3529", font=GestorFuentes.fuente_texto(size=13))
        cmb_tipo_hab.pack(fill="x", pady=(2, 0))
        th_actual = str(raw_r.get("tipo_habitacion") or ("N/A - Solo Transporte" if seg_modalidad.get() == "Solo Transporte" else "Doble"))
        if th_actual not in tipos_hab_opciones:
            cmb_tipo_hab.configure(values=tipos_hab_opciones + [th_actual])
        cmb_tipo_hab.set(th_actual)

        box_tt = ctk.CTkFrame(f_p4_34, fg_color="transparent")
        box_tt.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        ctk.CTkLabel(box_tt, text="4. Tipo de Tarifa (Editable manualmente)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        ent_tipo_tarifa = ctk.CTkEntry(box_tt, height=36, placeholder_text="Escribe el tipo de tarifa...", fg_color="#09110D", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        ent_tipo_tarifa.pack(fill="x", pady=(2, 0))
        ent_tipo_tarifa.insert(0, str(raw_r.get("tipo_tarifa") or "Tarifa Normal"))
        campos["tipo_tarifa"] = ent_tipo_tarifa

        f_p4_cierre = ctk.CTkFrame(scroll_pasajeros, fg_color="transparent")
        f_p4_cierre.pack(fill="x", padx=20, pady=(6, 4))
        sw_cerrar_manual = ctk.CTkSwitch(f_p4_cierre, text="5. Marcar viaje como Cerrado manualmente", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), progress_color="#991B1B")
        sw_cerrar_manual.pack(anchor="w")
        if self._es_viaje_cerrado(raw_r, g_info) and es_edicion:
            sw_cerrar_manual.select()

        f_p4_6 = ctk.CTkFrame(scroll_pasajeros, fg_color="transparent")
        f_p4_6.pack(fill="x", padx=20, pady=(4, 12))
        ctk.CTkLabel(f_p4_6, text="6. Notas de la Reserva (Observaciones libres)", font=GestorFuentes.fuente_titulo(size=13, weight="bold"), text_color="#F0FDF4").pack(anchor="w")
        txt_notas = ctk.CTkTextbox(f_p4_6, height=76, fg_color="#09110D", border_width=1, border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        txt_notas.pack(fill="x", pady=(2, 0))
        notas_limpias_ini = str(raw_r.get("notas") or "").replace("[VIAJE CERRADO]", "").strip()
        if notas_limpias_ini:
            txt_notas.insert("1.0", notas_limpias_ini)
        campos["notas_textbox"] = txt_notas

        footer = ctk.CTkFrame(modal, height=58, fg_color="#101C16", corner_radius=0)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        estado_r = {"paso": 0}
        titulos_r = [
            "Paso 1: Cliente, Contacto, Canal y Asesor",
            "Paso 2: Destino, Hotel o Transporte y Fechas",
            "Paso 3: Finanzas, Plan de Pagos por Frecuencia y Comisiones",
            "Paso 4: Pasajeros, Tarifa Manual y Observaciones",
        ]

        def _num(val, tipo=float):
            try:
                return tipo(str(val).replace(",", "").replace("$", "").strip() or 0)
            except ValueError:
                return tipo(0)

        def _validar_paso_actual(paso_idx):
            if paso_idx == 0:
                if not Utilidades.validar_campos_llenos([campos["titular"], campos["telefono"]]):
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Campos obligatorios", "El Nombre del Titular y el Teléfono son obligatorios.", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
            elif paso_idx == 1:
                if not Utilidades.validar_campos_llenos([campos["destino"], campos["fecha_entrada"], campos["fecha_salida"]]):
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Campos obligatorios", "Destino, Salida y Regreso son obligatorios.", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
                mod_actual = seg_modalidad.get()
                if mod_actual == "Solo Hotel" and not Utilidades.validar_campos_llenos([campos["hotel"]]):
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Hotel obligatorio", "En modalidad 'Solo Hotel' debes ingresar el nombre del Hotel.", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
                elif mod_actual != "Solo Hotel" and not Utilidades.validar_campos_llenos([campos["transporte"]]):
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Transporte obligatorio", "En modalidad 'Solo Transporte' debes ingresar el tipo de Transporte.", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
                if not Utilidades.str_to_date(campos["fecha_entrada"].get().strip()) or not Utilidades.str_to_date(campos["fecha_salida"].get().strip()):
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Fecha inválida", "Ingresa fechas válidas (DD/MM/YYYY).", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
            elif paso_idx == 2:
                if not Utilidades.validar_campos_llenos([campos["costo_habitacion"]]) or _num(campos["costo_habitacion"].get(), float) <= 0:
                    campos["costo_habitacion"].configure(border_color="red")
                    modal.attributes("-topmost", False)
                    messagebox.showwarning("Tarifa obligatoria", "Ingresa una Tarifa Total mayor a $0.00.", parent=modal)
                    modal.attributes("-topmost", True)
                    return False
                campos["costo_habitacion"].configure(border_color="#284737")
            return True

        def _guardar_reserva_final():
            for p_check in (0, 1, 2):
                if not _validar_paso_actual(p_check):
                    _ir_paso_r(p_check, forzar=True)
                    return

            titular = campos["titular"].get().strip()
            tel_1 = campos["telefono"].get().strip()
            tel_2 = campos["telefono_adicional"].get().strip()
            correo_cli = campos["correo"].get().strip()
            destino = campos["destino"].get().strip()

            mod_actual = seg_modalidad.get()
            hotel_final = campos["hotel"].get().strip() if mod_actual == "Solo Hotel" else "Solo Transporte"
            transporte_final = "" if mod_actual == "Solo Hotel" else campos["transporte"].get().strip()

            costo = _num(campos["costo_habitacion"].get(), float)
            pct_com = _num(campos["porcentaje_comision"].get(), float)
            monto_com = round(costo * (pct_com / 100.0), 2)

            if es_edicion:
                abonado = float(raw_r.get("monto_abonado") or 0.0)
            else:
                abonado = _num(campos["monto_abonado"].get(), float)

            desc_ref_actual = float(raw_r.get("descuento_referidos") or 0.0) if es_edicion else 0.0
            saldo = max(0.0, (costo - desc_ref_actual) - abonado)
            estado_pago = "Liquidado" if saldo <= 0.01 else f"${saldo:,.2f} Pdt."
            hoy_str = datetime.now().strftime("%Y-%m-%d")

            modal.attributes("-topmost", False)
            confirmar = messagebox.askyesno(
                "Confirmar Guardado de Reserva",
                f"¿Estás seguro de guardar los cambios para la reserva de {titular} por un total de ${costo:,.2f}?",
                parent=modal
            )
            if not confirmar:
                modal.attributes("-topmost", True)
                return

            id_cli = estado_seleccion.get("id_cliente")
            cli_match = mapa_clientes_por_nombre.get(titular.lower())
            if not id_cli and cli_match:
                id_cli = cli_match["id"]
            if not id_cli:
                id_cli = Utilidades.verificar_o_crear_cliente(titular, tel_1, correo_cli)
                if id_cli and SessionManager.nombre_asesor:
                    try:
                        from base_datos import supabase
                        supabase.table("clientes").update({
                            "asesor_asignado": SessionManager.nombre_asesor
                        }).eq("id", id_cli).is_("asesor_asignado", "null").execute()
                    except Exception:
                        pass

            if id_cli:
                try:
                    from base_datos import supabase
                    datos_c = {"nombre": titular, "telefono": tel_1, "correo": correo_cli}
                    if tel_2:
                        datos_c["telefono_adicional"] = tel_2
                    try:
                        supabase.table("clientes").update(datos_c).eq("id", id_cli).execute()
                    except Exception:
                        datos_c.pop("telefono_adicional", None)
                        supabase.table("clientes").update(datos_c).eq("id", id_cli).execute()
                except Exception:
                    pass

            nom_resp = campos["responsable_pago"].get().strip()
            id_resp = estado_seleccion.get("id_responsable")
            if nom_resp:
                resp_match = mapa_clientes_por_nombre.get(nom_resp.lower())
                if resp_match:
                    id_resp = resp_match["id"]
                elif nom_resp.lower() == titular.lower():
                    id_resp = id_cli
                else:
                    id_resp = Utilidades.verificar_o_crear_cliente(nom_resp, "", "")
            else:
                id_resp = id_cli
                ent_responsable.delete(0, "end")
                ent_responsable.insert(0, titular)
            estado_seleccion["id_responsable"] = id_resp

            nom_operadora = campos["operadora"].get().strip()
            if nom_operadora and SessionManager.es_admin():
                Utilidades.verificar_o_crear_operadora(nom_operadora)

            nom_ref = campos["cliente_referidor"].get().strip()
            id_referente = estado_seleccion.get("id_referente")
            if not nom_ref:
                id_referente = None
            elif not id_referente:
                ref_match = mapa_clientes_por_nombre.get(nom_ref.lower())
                if ref_match:
                    id_referente = ref_match["id"]

            acomp_str = self._empaquetar_filas_adultos(lista_adultos_widgets)
            juniors_str, menores_str, infantes_str = self._empaquetar_menores_clasificados(lista_ninos_widgets, edad_max_inf, edad_max_men)

            notas_libres = campos["notas_textbox"].get("1.0", "end").strip().replace("[VIAJE CERRADO]", "").strip()
            if bool(sw_cerrar_manual.get()):
                notas_libres = f"[VIAJE CERRADO] {notas_libres}".strip()

            canal_sel = campos["canal_captacion"].get().strip()
            frecuencia_pactada = cmb_frecuencia.get().strip()

            tags_respaldo = []
            if canal_sel and "[Canal:" not in notas_libres:
                tags_respaldo.append(f"[Canal: {canal_sel}]")
            if frecuencia_pactada and "[Frecuencia:" not in notas_libres:
                tags_respaldo.append(f"[Frecuencia: {frecuencia_pactada}]")
            if tags_respaldo:
                notas_libres = f"{' '.join(tags_respaldo)} {notas_libres}".strip()

            fecha_entrada_db = Utilidades.str_to_db_date(campos["fecha_entrada"].get().strip())
            fecha_salida_db = Utilidades.str_to_db_date(campos["fecha_salida"].get().strip()) or fecha_entrada_db
            fecha_lim_cli_db = Utilidades.str_to_db_date(campos["fecha_limite_pago"].get().strip())
            fecha_lim_hot_db = Utilidades.str_to_db_date(campos["fecha_limite_hotel"].get().strip()) or fecha_lim_cli_db

            tipo_tarifa_manual = campos["tipo_tarifa"].get().strip() or "Tarifa Normal"

            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                asesor_asignado = SessionManager.nombre_asesor
            else:
                asesor_asignado = cmb_asesor.get().strip()

            payload_h = {
                "id_cliente": id_cli,
                "id_cliente_responsable": id_resp,
                "id_referente": id_referente,
                "titular": titular,
                "destino": destino,
                "hotel": hotel_final,
                "fecha_entrada": fecha_entrada_db,
                "fecha_salida": fecha_salida_db,
                "fecha_limite_pago": fecha_lim_cli_db,
                "fecha_liquidacion": fecha_lim_hot_db,
                "costo_habitacion": costo,
                "monto_abonado": abonado,
                "saldo_pendiente": saldo,
                "estado_pago": estado_pago,
                "tipo_habitacion": cmb_tipo_hab.get().strip() or ("N/A - Solo Transporte" if mod_actual == "Solo Transporte" else "Doble"),
                "tipo_tarifa": tipo_tarifa_manual,
                "asesor": asesor_asignado,
                "acompanantes": acomp_str,
                "juniors": juniors_str,
                "menores": menores_str,
                "infantes": infantes_str,
                "notas": notas_libres,
                "canal_captacion": canal_sel,
                "frecuencia_pago": frecuencia_pactada
            }

            if SessionManager.es_admin() or not es_edicion:
                payload_h["operadora"] = nom_operadora
                payload_h["folio"] = campos["folio"].get().strip() or "Pendiente"

            campos_extendidos = {
                "nombre_contacto": campos["nombre_contacto"].get().strip(),
                "concepto_venta": "Solo Transporte" if mod_actual == "Solo Transporte" else campos["concepto_venta"].get().strip(),
                "transporte": transporte_final,
                "porcentaje_comision": pct_com,
                "monto_comision": monto_com,
                "viaje_cerrado": bool(sw_cerrar_manual.get()),
            }

            try:
                from base_datos import supabase
                import json
                import subprocess
                import sys as _sys

                payload_completo = {**payload_h, **campos_extendidos}
                id_hab_guardada = raw_r.get("id") if es_edicion else None
                folio_pago_generado = None
                reserva_str_snap = ""
                saldo_pdt_recibo = saldo

                def _guardar_en_habitaciones_robusto(payload):
                    p = payload.copy()
                    for _ in range(len(payload) + 1):
                        try:
                            if es_edicion and id_hab_guardada:
                                return supabase.table("habitaciones").update(p).eq("id", id_hab_guardada).execute()
                            else:
                                return supabase.table("habitaciones").insert(p).execute()
                        except Exception as ex:
                            err_msg = str(ex)
                            match = re.search(r"Could not find the '([^']+)' column", err_msg)
                            if match:
                                col_erronea = match.group(1)
                                p.pop(col_erronea, None)
                                continue
                            match2 = re.search(r"column habitaciones\.([a-zA-Z0-9_]+) does not exist", err_msg)
                            if match2:
                                col_erronea = match2.group(1)
                                p.pop(col_erronea, None)
                                continue
                            raise ex
                    raise RuntimeError("No se pudo completar la operación en Supabase tras depurar columnas.")

                if es_edicion and id_hab_guardada:
                    if raw_r.get("id_referente") and not id_referente:
                        Utilidades.revertir_referido_habitacion(id_hab_guardada)
                    _guardar_en_habitaciones_robusto(payload_completo)
                else:
                    payload_completo["fecha_reserva"] = hoy_str
                    payload_completo["fecha_ultimo_abono"] = hoy_str if abonado > 0 else "Sin abonos"
                    res_ins = _guardar_en_habitaciones_robusto(payload_completo)
                    if res_ins.data:
                        id_hab_guardada = res_ins.data[0].get("id")

                    puntos_nuevos = int(costo // 1000)
                    if id_cli and puntos_nuevos > 0:
                        etiqueta_pts = transporte_final if mod_actual == "Solo Transporte" else hotel_final
                        Utilidades.registrar_movimiento_puntos(id_cli, puntos_nuevos, f"Reserva en {destino} ({etiqueta_pts})", fecha_movimiento=hoy_str, id_habitacion=id_hab_guardada)

                if id_referente and id_hab_guardada:
                    if gid_actual:
                        Utilidades.sincronizar_descuentos_grupo(gid_actual)
                    else:
                        Utilidades.procesar_referido_externo(id_referente, id_hab_guardada)
                elif gid_actual:
                    Utilidades.sincronizar_descuentos_grupo(gid_actual)

                if not es_edicion and abonado > 0.0 and id_hab_guardada:
                    try:
                        id_pagador = id_resp if id_resp else id_cli
                        nombre_pagador = nom_resp if nom_resp else titular
                        if id_pagador:
                            try:
                                res_cli_p = supabase.table("clientes").select("nombre").eq("id", id_pagador).execute()
                                if res_cli_p.data and res_cli_p.data[0].get("nombre"):
                                    nombre_pagador = res_cli_p.data[0]["nombre"].strip()
                            except Exception:
                                pass

                        hot_dest = hotel_final if mod_actual == "Solo Hotel" else (transporte_final or destino)
                        f_viaje = f"Del {campos['fecha_entrada'].get().strip()} al {campos['fecha_salida'].get().strip()}"
                        prefijo_tit = (
                            f"Titular: {nombre_pagador} (Hab. {titular})"
                            if nombre_pagador.lower() != titular.lower()
                            else f"Titular: {nombre_pagador}"
                        )
                        pax_txt = Utilidades.calcular_texto_pasajeros([payload_h])

                        reserva_str_snap = f"{prefijo_tit} | {hot_dest} | Viaje: {f_viaje} | Pax: {pax_txt}"
                        snapshot_json = json.dumps({
                            "reserva_str": reserva_str_snap,
                            "saldo_pdt": f"{saldo:.2f}",
                            "asesor": asesor_asignado,
                            "pagador_nombre": nombre_pagador,
                            "frecuencia_pago": frecuencia_pactada,
                            "id_hab_objetivo": id_hab_guardada
                        }, ensure_ascii=False)

                        folio_pago_generado = Utilidades.generar_folio_inteligente("Ingreso")
                        usuario_reg = f"{SessionManager.nombre_asesor or 'Sistema'} ({SessionManager.username or 'n/a'})"
                        payload_pago = {
                            "folio": folio_pago_generado,
                            "tipo": "Ingreso",
                            "modalidad": "Individual" if not gid_actual else "Grupal",
                            "id_habitacion": id_hab_guardada,
                            "id_grupo": gid_actual,
                            "id_cliente_pagador": id_pagador,
                            "concepto": "Abono Inicial / Anticipo de Reserva",
                            "cantidad": abonado,
                            "fecha": fecha_entrada_db or hoy_str,
                            "forma_pago": "Efectivo",
                            "recibo_snapshot": snapshot_json,
                            "usuario_registro": usuario_reg,
                        }
                        for _ in range(3):
                            try:
                                supabase.table("pagos").insert(payload_pago).execute()
                                break
                            except Exception as ex_p:
                                err_sp = str(ex_p)
                                if "usuario_registro" in err_sp:
                                    payload_pago.pop("usuario_registro", None)
                                    continue
                                if "id_cliente_pagador" in err_sp:
                                    payload_pago.pop("id_cliente_pagador", None)
                                    continue
                                raise
                    except Exception as e_pago:
                        print(f"Error registrando abono en pagos: {e_pago}")

                CacheManager.invalidar_todo_operativo()

                try:
                    modal.grab_release()
                except Exception:
                    pass
                modal.destroy()

                if self.cliente_actual:
                    self.abrir_panel_cliente_por_id(self.cliente_actual.get("id"), forzar_recarga=True)
                else:
                    self.cargar_datos_inteligente(forzar=True)

                if folio_pago_generado:
                    if messagebox.askyesno(
                        "Recibo Oficial de Pago",
                        f"Se registró el abono con Folio {folio_pago_generado}.\nSaldo de la habitación: ${saldo_pdt_recibo:,.2f}\n\n¿Deseas generar y abrir el Recibo Oficial en PDF ahora?",
                        parent=self.winfo_toplevel()
                    ):
                        def _generar_pdf_hilo():
                            try:
                                f_fmt = Utilidades.db_to_str_date(hoy_str)
                                pdf_path = Utilidades.generar_recibo_pdf(
                                    folio=folio_pago_generado, fecha=f_fmt, reserva_str=reserva_str_snap,
                                    suma_num=abonado, concepto="Abono Inicial / Anticipo de Reserva",
                                    forma_pago="Efectivo", saldo_pdt=saldo_pdt_recibo, asesor=asesor_asignado
                                )
                                if pdf_path and os.path.exists(pdf_path):
                                    if _sys.platform == "win32":
                                        os.startfile(pdf_path)
                                    elif _sys.platform == "darwin":
                                        subprocess.call(["open", pdf_path])
                                    else:
                                        subprocess.call(["xdg-open", pdf_path])
                            except Exception as e_pdf:
                                print(f"Error abriendo PDF: {e_pdf}")
                        threading.Thread(target=_generar_pdf_hilo, daemon=True).start()

            except Exception as e:
                modal.attributes("-topmost", False)
                messagebox.showerror("Error", f"No se pudo guardar la reserva:\n{e}", parent=modal)
                modal.attributes("-topmost", True)

        ctk.CTkButton(footer, text="Cancelar", width=90, height=34, corner_radius=6, fg_color="#182B21", hover_color="#1E3529", font=GestorFuentes.fuente_titulo(size=12), command=modal.destroy).pack(side="left", padx=(20, 6), pady=12)
        btn_ant = ctk.CTkButton(footer, text="← Anterior", width=100, height=34, corner_radius=6, fg_color="#182B21", hover_color="#1E3529", font=GestorFuentes.fuente_titulo(size=12, weight="bold"), command=lambda: _ir_paso_r(estado_r["paso"] - 1, forzar=True))
        btn_ant.pack(side="left", padx=6, pady=12)
        btn_sig = ctk.CTkButton(footer, text="Siguiente →", width=135, height=34, corner_radius=6, fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", font=GestorFuentes.fuente_titulo(size=12, weight="bold"))
        btn_sig.pack(side="right", padx=(6, 20), pady=12)

        def _ir_paso_r(nuevo_p, forzar=False):
            if not forzar and nuevo_p > estado_r["paso"] and not _validar_paso_actual(estado_r["paso"]):
                return
            for pf in paginas:
                pf.pack_forget()
            estado_r["paso"] = max(0, min(3, nuevo_p))
            p = estado_r["paso"]
            paginas[p].pack(fill="both", expand=True, pady=6)
            lbl_tit.configure(text=titulos_r[p])
            lbl_paso.configure(text=f"Paso {p + 1} de 4")
            btn_ant.configure(state="normal" if p > 0 else "disabled")
            if p == 2:
                _actualizar_plan_pagos_ui()
            if p < 3:
                btn_sig.configure(text="Siguiente →", fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF", command=lambda: _ir_paso_r(p + 1))
            else:
                btn_sig.configure(text="Guardar Reserva ✓", fg_color="#065F46", hover_color="#047857", text_color="#D1FAE5", command=_guardar_reserva_final)

        _ir_paso_r(0, forzar=True)

    # =================================================================
    # SECCIÓN 7: AJUSTE RÁPIDO DE PUNTOS Y ELIMINACIÓN ATÓMICA
    # =================================================================
    def abrir_modal_ajustar_puntos(self, cliente):
        modal = ctk.CTkToplevel(self)
        modal.title(f"Ajustar Jarapoints — {cliente['nombre']}")
        modal.geometry("440x340")
        modal.configure(fg_color="#09110D")
        modal.attributes("-topmost", True)
        modal.grab_set()

        x = self.winfo_rootx() + (self.winfo_width() // 2) - 220
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 170
        modal.geometry(f"440x340+{max(0, x)}+{max(0, y)}")

        ctk.CTkLabel(
            modal,
            text=f"Puntos Actuales: {cliente['puntos']} pts ({cliente['nivel']})",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color="#EAB308",
        ).pack(pady=(22, 14))

        ctk.CTkLabel(modal, text="Cantidad a sumar o restar (ej. 50 o -20):", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(
            anchor="w", padx=36
        )
        e_cant = ctk.CTkEntry(modal, height=36, fg_color="#080E0B", border_color="#284737", text_color="#F0FDF4", font=GestorFuentes.fuente_texto(size=13))
        e_cant.pack(fill="x", padx=36, pady=(4, 12))

        ctk.CTkLabel(modal, text="Motivo del ajuste:", font=GestorFuentes.fuente_texto(size=13), text_color="#A7C4B5").pack(anchor="w", padx=36)
        e_mot = ctk.CTkEntry(
            modal,
            height=36,
            placeholder_text="Ej. Bono Paradise Week / Canje",
            fg_color="#080E0B",
            border_color="#284737",
            text_color="#F0FDF4",
            font=GestorFuentes.fuente_texto(size=13),
        )
        e_mot.pack(fill="x", padx=36, pady=(4, 20))

        def _aplicar_ajuste():
            try:
                delta = int(e_cant.get().strip())
                if delta == 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Valor inválido", "Ingresa un número entero distinto de 0 (positivo o negativo).")
                return

            motivo = e_mot.get().strip() or "Ajuste manual"
            try:
                Utilidades.registrar_movimiento_puntos(cliente["id"], delta, motivo)

                nuevos_pts = max(0, int(cliente["puntos"]) + delta)
                nuevos_hist = int(cliente["puntos_historicos"]) + (delta if delta > 0 else 0)
                cliente["puntos"] = nuevos_pts
                cliente["puntos_historicos"] = nuevos_hist
                cliente["nivel"] = Utilidades.calcular_nivel_lealtad(nuevos_hist)

                CacheManager.invalidar_todo_operativo()
                modal.destroy()
                self.abrir_panel_cliente(cliente, reiniciar_pag_res=False)
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo aplicar el ajuste:\n{e}")

        ctk.CTkButton(
            modal,
            text="Guardar Ajuste ✓",
            height=38,
            corner_radius=6,
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=_aplicar_ajuste,
        ).pack(fill="x", padx=36)

    def eliminar_cliente(self, cliente):
        if not SessionManager.es_admin():
            messagebox.showerror(
                "Acceso Denegado",
                "Solo los administradores tienen permiso para eliminar clientes.",
                parent=self.winfo_toplevel(),
            )
            return

        cid = cliente.get("id")
        if not cid:
            return

        top_lvl = self.winfo_toplevel()

        # Verificar pagos activos vinculados a las habitaciones propias del cliente
        monto_pagos_activos = 0.0
        try:
            from base_datos import supabase
            res_h = supabase.table("habitaciones").select("id, monto_abonado").eq("id_cliente", cid).execute()
            ids_h = [h["id"] for h in (res_h.data or []) if h.get("id")]
            monto_pagos_activos = sum(float(h.get("monto_abonado") or 0.0) for h in (res_h.data or []))
            if ids_h:
                res_p = supabase.table("pagos").select("cantidad").in_("id_habitacion", ids_h).eq("tipo", "Ingreso").execute()
                if res_p.data is not None:
                    monto_pagos_activos = sum(float(p.get("cantidad") or 0.0) for p in res_p.data)
        except Exception:
            pass

        aviso_pagos = (
            f"\n⚠️ REVERSIÓN CONTABLE: Este cliente tiene ${monto_pagos_activos:,.2f} en pagos activos registrados que se eliminarán y revertirán.\n"
            if monto_pagos_activos > 0.009
            else "\n• Sin pagos activos registrados.\n"
        )

        confirmar = messagebox.askyesno(
            "Confirmar Eliminación Atómica de Cliente",
            f"¿Estás seguro de eliminar al cliente '{cliente['nombre']}' de la base de datos?"
            f"{aviso_pagos}\n"
            "Se ejecutará en una sola transacción atómica:\n"
            "  - Eliminación de sus reservas propias, pagos, puntos y referidos\n"
            "  - Desvinculación como responsable/referente en terceros\n"
            "  - Recálculo automático de habitaciones restantes en cuentas agrupadas\n\n"
            "¿Deseas continuar?",
            parent=top_lvl,
        )
        if not confirmar:
            return

        try:
            FinanzasService.eliminar_entidad_operativa("cliente", cid)
            self.volver_a_lista_clientes()
            messagebox.showinfo(
                "Éxito",
                f"Cliente '{cliente['nombre']}' eliminado de forma atómica.",
                parent=top_lvl,
            )
        except PermisoDenegadoError as e:
            messagebox.showerror("Acceso Denegado", str(e), parent=top_lvl)
        except Exception as e:
            messagebox.showerror(
                "Error",
                f"No se pudo eliminar el cliente (transacción revertida):\n{e}",
                parent=top_lvl,
            )


# =====================================================================
# PRUEBA INDEPENDIENTE
# =====================================================================
if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaClientes OpenTrip")
    root.geometry("1366x768")
    vista = VistaClientes(root)
    vista.pack(fill="both", expand=True)
    vista.cargar_datos_inteligente()
    root.mainloop()