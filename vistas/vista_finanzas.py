# vistas/vista_finanzas.py
import os
import sys
import time
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox as mb
from datetime import datetime
from decimal import Decimal
import customtkinter as ctk

from cache_manager import CacheManager
from utilidades import Utilidades
from auth_manager import SessionManager
from ui_alertas import AlertasUX
from ui_componentes import ReservaAutocompleteEntry
from estilos import COLORES, GestorFuentes, IconosUI
from servicios.finanzas_service import (
    FinanzasService,
    Moneda,
    PermisoDenegadoError,
    ReglaNegocioFinanzasError,
    TOPE_MONEDERO_PCT,
    DOS_DECIMALES,
)

# =============================================================================
# ESQUEMA VISUAL ERGONÓMICO ERP (COMPATIBLE CON MAIN.PY Y VISTA_CLIENTES.PY)
# =============================================================================
TEMA_ERP = {
    "topbar_bg": "#0B130F",
    "telemetria_bg": "#0D1712",
    "main_bg": "#080E0B",
    "card_bg": "#101C16",
    "card_border": "#1E3529",
    "header_tabla_bg": "#13241C",
    "fila_hover": "#192F24",
    "fila_ingreso_bg": "#0D2419",
    "fila_egreso_bg": "#241913",
    "input_bg": "#09110D",
    "input_border": "#234232",
    "texto_blanco": "#F0FDF4",
    "texto_gris": "#A7C4B5",
    "texto_muted": "#6B8E7B",
    "verde_exito": "#22C55E",
    "badge_verde_bg": "#064E3B",
    "btn_verde_bg": "#065F46",
    "btn_verde_hover": "#047857",
    "rojo_alerta": "#F87171",
    "btn_rojo_bg": "#991B1B",
    "btn_rojo_hover": "#B91C1C",
    "amarillo_aviso": "#FACC15",
    "azul_info": "#EAB308",
    "btn_azul_bg": "#16A34A",
    "btn_azul_hover": "#15803D",
    "btn_sec_bg": "#182B21",
    "btn_sec_hover": "#233E30",
    "morado_cuenta": "#CA8A04",
    "morado_hover": "#EAB308",
}


def _truncar_texto(texto: str, max_chars: int = 28) -> str:
    txt = str(texto or "").strip()
    if len(txt) <= max_chars:
        return txt
    return txt[: max_chars - 1].rstrip() + "…"


# =============================================================================
# MODAL: REGISTRO DE INGRESO (ABONO / EXTRAORDINARIO)
# =============================================================================
class ModalRegistroIngreso(ctk.CTkToplevel):
    def __init__(self, parent_view, id_hab_predefinida=None, on_success_callback=None):
        super().__init__(parent_view)
        self.parent_view = parent_view
        self.on_success_callback = on_success_callback

        self.title("Registrar Ingreso (Abono / Extraordinario)")
        self.geometry("550x840")
        self.configure(fg_color=TEMA_ERP["topbar_bg"])
        self.attributes("-topmost", True)
        self.grab_set()

        x = parent_view.winfo_rootx() + (parent_view.winfo_width() // 2) - 275
        y = parent_view.winfo_rooty() + (parent_view.winfo_height() // 2) - 420
        self.geometry(f"550x840+{max(0, x)}+{max(0, y)}")

        self.id_hab_objetivo_inicial = id_hab_predefinida
        self.id_hab_ingreso_activa = id_hab_predefinida
        self.id_grupo_ingreso_activa = None

        self.saldo_hab_actual = Decimal("0.00")
        self.saldo_consolidado_actual = Decimal("0.00")
        self.saldo_maximo_permitido = Decimal("0.00")
        self.costo_hab_actual = Decimal("0.00")
        self.costo_consolidado_actual = Decimal("0.00")
        self.costo_total_reserva_activa = Decimal("0.00")

        self.cliente_id_activo = None
        self.saldo_favor_disponible = Decimal("0.00")
        self._nombre_payer_activo = "Responsable"
        self.pagadores_mapa = {}
        self.viajes_opciones = {}
        self._viaje_sel_data = {}

        self._construir_ui(id_hab_predefinida)

    def _construir_ui(self, id_hab_predefinida):
        header = ctk.CTkFrame(
            self,
            height=58,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=0,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="Registrar Abono / Ingreso",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(side="left", padx=22)

        body = ctk.CTkScrollableFrame(self, fg_color=TEMA_ERP["main_bg"], corner_radius=0)
        body.pack(fill="both", expand=True)

        self.switch_var = ctk.IntVar(value=0)
        self.switch_extra = ctk.CTkSwitch(
            body,
            text="Ingreso Extraordinario (Sin ligar a reserva)",
            variable=self.switch_var,
            font=GestorFuentes.fuente_texto(size=13),
            text_color=TEMA_ERP["texto_gris"],
            progress_color=TEMA_ERP["btn_azul_bg"],
            command=self._toggle_extraordinario,
        )
        if SessionManager.es_admin():
            self.switch_extra.pack(pady=(14, 8), padx=24, anchor="w")

        self.f_buscador = ctk.CTkFrame(body, fg_color="transparent")
        self.f_selector_viaje = ctk.CTkFrame(body, fg_color="transparent")

        ctk.CTkLabel(
            self.f_selector_viaje,
            text="Selecciona el Viaje / Habitación a abonar:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["amarillo_aviso"],
        ).pack(fill="x", pady=(4, 2))

        self.combo_viajes = ctk.CTkOptionMenu(
            self.f_selector_viaje,
            values=["— Elige un viaje —"],
            height=36,
            font=GestorFuentes.fuente_texto(size=13),
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            command=self._on_cambiar_viaje,
        )
        self.combo_viajes.pack(fill="x", pady=(0, 6))

        # Selector del pagador real que realiza el abono
        self.f_pagador_real = ctk.CTkFrame(self.f_selector_viaje, fg_color="transparent")
        self.f_pagador_real.pack(fill="x", pady=(2, 6))

        ctk.CTkLabel(
            self.f_pagador_real,
            text="Cliente / Pagador Real (Recibo):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["texto_gris"],
        ).pack(fill="x", pady=(0, 2))

        self.combo_pagador_real = ctk.CTkOptionMenu(
            self.f_pagador_real,
            values=["— Titular de la habitación —"],
            height=34,
            font=GestorFuentes.fuente_texto(size=13),
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            command=self._on_cambiar_pagador_real,
        )
        self.combo_pagador_real.pack(fill="x")

        # Checkbox opcional para aplicar excedente a toda la cuenta agrupada
        self.var_aplicar_consolidado = ctk.IntVar(value=0)
        self.chk_consolidado = ctk.CTkCheckBox(
            self.f_selector_viaje,
            text="Aplicar excedente a toda la cuenta agrupada",
            variable=self.var_aplicar_consolidado,
            font=GestorFuentes.fuente_texto(size=12, weight="bold"),
            text_color=TEMA_ERP["azul_info"],
            fg_color=TEMA_ERP["btn_azul_bg"],
            hover_color=TEMA_ERP["btn_azul_hover"],
            command=self._on_toggle_consolidado,
        )

        self.card_saldo = ctk.CTkFrame(
            body,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=8,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.lbl_saldo = ctk.CTkLabel(
            self.card_saldo,
            text="Saldo Pendiente de la Habitación: $0.00",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["amarillo_aviso"],
            justify="left",
        )
        self.lbl_saldo.pack(padx=14, pady=10, fill="x")

        self.frame_campos = ctk.CTkFrame(body, fg_color="transparent")
        self.frame_campos.pack(fill="x", pady=(4, 0))

        ctk.CTkLabel(
            self.frame_campos,
            text="Monto a Abonar ($):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_monto = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            validate="key",
            validatecommand=self.parent_view.v_decimal,
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=14),
        )
        self.ent_monto.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Forma de Pago:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.combo_forma = ctk.CTkOptionMenu(
            self.frame_campos,
            height=36,
            values=["Efectivo", "Transferencia", "Tarjeta de Crédito", "Tarjeta de Débito", "Saldo a Favor"],
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
            command=self._actualizar_aviso_monedero,
        )
        self.combo_forma.pack(fill="x", padx=24, pady=(2, 6))

        self.lbl_monedero_info = ctk.CTkLabel(
            self.frame_campos,
            text="",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["verde_exito"],
        )
        self.lbl_monedero_info.pack(fill="x", padx=24, pady=(0, 4))

        ctk.CTkLabel(
            self.frame_campos,
            text="Fecha de Pago (DD/MM/YYYY):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_fecha = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_fecha.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.ent_fecha.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Concepto:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_concepto = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            placeholder_text="Ej. Anticipo 1, Abono Quincenal o Liquidación",
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_concepto.pack(fill="x", padx=24, pady=(2, 12))

        self.lbl_error = ctk.CTkLabel(
            body,
            text="",
            text_color=TEMA_ERP["rojo_alerta"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
        )
        self.lbl_error.pack(padx=24, pady=(0, 4))

        if id_hab_predefinida:
            self.f_selector_viaje.pack(fill="x", padx=24, before=self.frame_campos)
            self.card_saldo.pack(fill="x", padx=24, pady=(2, 10), before=self.frame_campos)
            self._refrescar_tarjeta_cliente(id_hab_predefinida)
        else:
            self.f_buscador.pack(fill="x", padx=24, pady=(8, 0), before=self.frame_campos)
            self.f_selector_viaje.pack(fill="x", padx=24, before=self.frame_campos)
            self.card_saldo.pack(fill="x", padx=24, pady=(2, 10), before=self.frame_campos)
            ctk.CTkLabel(
                self.f_buscador,
                text="Buscar Reserva (Por Titular, Grupo o Folio):",
                anchor="w",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                text_color=TEMA_ERP["texto_blanco"],
            ).pack(fill="x")
            self.ent_buscador = ReservaAutocompleteEntry(
                self.f_buscador, on_select_callback=self._al_seleccionar_reserva, tipo_busqueda="Ingreso"
            )
            self.ent_buscador.pack(fill="x", pady=(2, 8))

        self.btn_guardar = ctk.CTkButton(
            body,
            text="Registrar Ingreso Seguro ✓",
            fg_color=TEMA_ERP["btn_verde_bg"],
            hover_color=TEMA_ERP["btn_verde_hover"],
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            height=42,
            corner_radius=6,
            command=self._guardar_ingreso,
        )
        self.btn_guardar.pack(fill="x", padx=24, pady=(6, 18))

    def _toggle_extraordinario(self):
        if self.switch_var.get() == 1:
            self.f_buscador.pack_forget()
            self.f_selector_viaje.pack_forget()
            self.card_saldo.pack_forget()
            self.id_hab_ingreso_activa = None
        else:
            if hasattr(self, "ent_buscador"):
                self.f_buscador.pack(fill="x", padx=24, before=self.frame_campos)
            self.f_selector_viaje.pack(fill="x", padx=24, before=self.frame_campos)
            self.card_saldo.pack(fill="x", padx=24, pady=(2, 10), before=self.frame_campos)

    def _actualizar_aviso_monedero(self, choice):
        if choice == "Saldo a Favor":
            max_80 = (self.costo_total_reserva_activa * TOPE_MONEDERO_PCT).quantize(DOS_DECIMALES)
            sug_monto = min(self.saldo_maximo_permitido, self.saldo_favor_disponible, max_80)
            self.lbl_monedero_info.configure(
                text=f"Monedero: {Moneda.formatear(self.saldo_favor_disponible)} | Tope 80%: {Moneda.formatear(max_80)}"
            )
            self.ent_monto.delete(0, "end")
            self.ent_monto.insert(0, str(sug_monto))
        else:
            self.lbl_monedero_info.configure(text="")

    def _on_cambiar_pagador_real(self, etiqueta_pagador):
        info_pag = self.pagadores_mapa.get(etiqueta_pagador)
        if info_pag:
            self.cliente_id_activo = info_pag.get("id")
            self._nombre_payer_activo = info_pag.get("nombre") or self._nombre_payer_activo
            self.saldo_favor_disponible = Moneda.a_decimal(info_pag.get("saldo_favor"))
            if self._viaje_sel_data:
                self._viaje_sel_data["id_cliente_pagador"] = self.cliente_id_activo
                self._viaje_sel_data["nombre_pagador_real"] = self._nombre_payer_activo
            self._actualizar_resumen_saldo()
            if self.combo_forma.get() == "Saldo a Favor":
                self._actualizar_aviso_monedero("Saldo a Favor")

    def _on_toggle_consolidado(self):
        es_consolidado = self.var_aplicar_consolidado.get() == 1
        if self._viaje_sel_data:
            self._viaje_sel_data["aplicar_consolidado"] = es_consolidado
        self._actualizar_resumen_saldo()

    def _actualizar_resumen_saldo(self):
        if not self._viaje_sel_data:
            return
        es_consolidado = self.var_aplicar_consolidado.get() == 1
        habs = self._viaje_sel_data.get("habitaciones_del_viaje") or []
        hab_obj = self._viaje_sel_data.get("hab_objetivo") or {}

        if es_consolidado and len(habs) > 1:
            self.saldo_maximo_permitido = self.saldo_consolidado_actual
            self.costo_total_reserva_activa = self.costo_consolidado_actual
            alcance_txt = f"Cuenta Agrupada ({len(habs)} habs.)"
        else:
            self.saldo_maximo_permitido = self.saldo_hab_actual
            self.costo_total_reserva_activa = self.costo_hab_actual
            tit_h = hab_obj.get("titular") or "Habitación"
            alcance_txt = f"Hab. #{self.id_hab_ingreso_activa} ({tit_h})"

        tipo_txt = "👥 Grupo" if self._viaje_sel_data.get("es_grupal") else "👤 Individual"
        g_nom = (self._viaje_sel_data.get("g_info") or {}).get("nombre_grupo") or ""
        hotel_txt = (
            hab_obj.get("hotel")
            or (self._viaje_sel_data.get("g_info") or {}).get("hotel")
            or hab_obj.get("destino")
            or "S/H"
        )
        extra = f" / {g_nom}" if g_nom else ""

        self.lbl_saldo.configure(
            text=(
                f"{tipo_txt}{extra} — {hotel_txt} [{alcance_txt}]\n"
                f"Saldo Aplicable: {Moneda.formatear(self.saldo_maximo_permitido)}  |  "
                f"Monedero ({self._nombre_payer_activo}): {Moneda.formatear(self.saldo_favor_disponible)}"
            )
        )
        self.ent_monto.delete(0, "end")
        if self.saldo_maximo_permitido > Decimal("0.00"):
            self.ent_monto.insert(0, str(self.saldo_maximo_permitido))

    def _etiqueta_viaje(self, hab, g_info, saldo_viaje: Decimal, saldo_hab: Decimal, total_habs: int) -> str:
        h_hotel = hab.get("hotel") or ""
        h_dest = hab.get("destino") or ""
        h_folio = hab.get("folio") or "S/F"
        tit_h = hab.get("titular") or "Titular"

        if hab.get("id_grupo"):
            g_nom = (g_info or {}).get("nombre_grupo") or f"Grupo #{hab.get('id_grupo')}"
            base = f"👥 [Grupo] {g_nom} • Hab #{hab.get('id')} ({tit_h})"
        else:
            base = f"👤 [Individual] {h_hotel or h_dest or 'Hotel'} ({tit_h})"

        if total_habs > 1:
            return f"{base} — Hab: {Moneda.formatear(saldo_hab)} | Total: {Moneda.formatear(saldo_viaje)}"
        return f"{base} — Folio {h_folio} — Saldo: {Moneda.formatear(saldo_hab)}"

    def _aplicar_viaje_seleccionado(self, viaje_dict):
        if not viaje_dict:
            return

        habs = viaje_dict["habs"]
        # Conservar la habitación específica desde la que se abrió el modal si pertenece a este viaje
        hab_objetivo = next(
            (h for h in habs if h["id"] == self.id_hab_objetivo_inicial),
            viaje_dict["ancla"],
        )
        id_hab_especifica = hab_objetivo["id"]

        self.id_hab_ingreso_activa = id_hab_especifica
        self.id_grupo_ingreso_activa = viaje_dict["id_grupo"]

        self.saldo_hab_actual = Moneda.a_decimal(hab_objetivo.get("saldo_pendiente"))
        self.saldo_consolidado_actual = viaje_dict["saldo"]

        costo_h_esp = Moneda.a_decimal(hab_objetivo.get("costo_habitacion")) + Moneda.a_decimal(
            hab_objetivo.get("costo_transporte")
        )
        self.costo_hab_actual = costo_h_esp
        self.costo_consolidado_actual = viaje_dict["costo"]

        # Preseleccionar al cliente de la habitación específica como pagador por defecto (si existe en catálogo)
        id_cli_hab = hab_objetivo.get("id_cliente")
        if id_cli_hab:
            et_cli = next(
                (et for et, info in self.pagadores_mapa.items() if info.get("id") == id_cli_hab),
                None,
            )
            if et_cli:
                self.combo_pagador_real.set(et_cli)
                info_p = self.pagadores_mapa[et_cli]
                self.cliente_id_activo = info_p.get("id")
                self._nombre_payer_activo = info_p.get("nombre") or hab_objetivo.get("titular") or self._nombre_payer_activo
                self.saldo_favor_disponible = Moneda.a_decimal(info_p.get("saldo_favor"))

        # Mostrar u ocultar checkbox de excedente consolidado según si hay varias habitaciones
        self.var_aplicar_consolidado.set(0)
        if len(habs) > 1:
            self.chk_consolidado.pack(anchor="w", pady=(2, 4))
        else:
            self.chk_consolidado.pack_forget()

        self._viaje_sel_data = {
            "id_hab_principal": id_hab_especifica,
            "id_grupo": viaje_dict["id_grupo"],
            "es_grupal": viaje_dict["tipo"] == "grupo",
            "habitaciones_del_viaje": habs,
            "hab_objetivo": hab_objetivo,
            "g_info": viaje_dict.get("g_info") or {},
            "saldo_total_viaje": viaje_dict["saldo"],
            "costo_total_viaje": viaje_dict["costo"],
            "id_payer": self.cliente_id_activo,
            "nombre_payer": self._nombre_payer_activo,
            "id_cliente_pagador": self.cliente_id_activo,
            "nombre_pagador_real": self._nombre_payer_activo,
            "aplicar_consolidado": False,
        }

        self._actualizar_resumen_saldo()

    def _on_cambiar_viaje(self, etiqueta):
        vj = self.viajes_opciones.get(etiqueta)
        if vj:
            self._aplicar_viaje_seleccionado(vj)

    def _al_seleccionar_reserva(self, item):
        self.id_hab_objetivo_inicial = item[0]
        self.id_hab_ingreso_activa = item[0]
        self._refrescar_tarjeta_cliente(self.id_hab_ingreso_activa)

    def _refrescar_tarjeta_cliente(self, id_h):
        try:
            cat = FinanzasService.obtener_catalogo_viajes_pagador(id_h)
            self.cliente_id_activo = cat["id_payer"]
            self._nombre_payer_activo = cat["nombre_payer"]
            self.saldo_favor_disponible = cat["saldo_favor"]

            # Poblar selector de pagadores disponibles
            self.pagadores_mapa.clear()
            etiquetas_pagadores = []
            for p_item in (cat.get("pagadores_disponibles") or []):
                p_id = p_item.get("id")
                p_nom = (p_item.get("nombre") or f"Cliente #{p_id}").strip()
                et_p = f"{p_nom} (ID #{p_id})"
                self.pagadores_mapa[et_p] = p_item
                etiquetas_pagadores.append(et_p)

            if etiquetas_pagadores:
                self.combo_pagador_real.configure(values=etiquetas_pagadores)
                self.combo_pagador_real.set(etiquetas_pagadores[0])
            else:
                et_def = f"{self._nombre_payer_activo}"
                self.pagadores_mapa[et_def] = {
                    "id": self.cliente_id_activo,
                    "nombre": self._nombre_payer_activo,
                    "saldo_favor": float(self.saldo_favor_disponible),
                }
                self.combo_pagador_real.configure(values=[et_def])
                self.combo_pagador_real.set(et_def)

            self.viajes_opciones.clear()
            etiquetas = []
            for vj in cat["viajes"]:
                hab_esp = next((h for h in vj["habs"] if h["id"] == id_h), vj["ancla"])
                saldo_h_esp = Moneda.a_decimal(hab_esp.get("saldo_pendiente"))
                et = self._etiqueta_viaje(hab_esp, vj["g_info"], vj["saldo"], saldo_h_esp, len(vj["habs"]))
                if et in self.viajes_opciones:
                    et = f"{et} [#{hab_esp['id']}]"
                self.viajes_opciones[et] = vj
                etiquetas.append(et)

            if not etiquetas:
                self.combo_viajes.configure(values=["— Sin viajes disponibles —"])
                self.combo_viajes.set("— Sin viajes disponibles —")
                self.lbl_saldo.configure(text="Este cliente no tiene viajes activos para abonar.")
                return

            self.combo_viajes.configure(values=etiquetas)
            etiqueta_obj = next(
                (
                    et
                    for et in etiquetas
                    if any(h["id"] == id_h for h in self.viajes_opciones[et]["habs"])
                ),
                etiquetas[0],
            )
            self.combo_viajes.set(etiqueta_obj)
            self._aplicar_viaje_seleccionado(self.viajes_opciones[etiqueta_obj])
        except PermisoDenegadoError as e:
            self.lbl_error.configure(text=str(e))
        except Exception as e:
            self.lbl_error.configure(text=f"Error al cargar viajes: {e}")

    def _guardar_ingreso(self):
        es_extraordinario = self.switch_var.get() == 1
        if not es_extraordinario and not self.id_hab_ingreso_activa:
            self.lbl_error.configure(text="Error: Selecciona una reserva válida.")
            return

        if not Utilidades.validar_campos_llenos([self.ent_monto, self.ent_fecha, self.ent_concepto]):
            self.lbl_error.configure(text="Error: Llena todos los campos obligatorios.")
            return

        try:
            monto = Moneda.a_decimal(self.ent_monto.get())
        except ReglaNegocioFinanzasError:
            self.lbl_error.configure(text="Error: Formato de monto inválido.")
            return

        if monto <= Decimal("0.00"):
            self.lbl_error.configure(text="Error: El monto debe ser mayor a $0.00.")
            return

        if not es_extraordinario and monto > self.saldo_maximo_permitido:
            alcance = "de la cuenta agrupada" if self.var_aplicar_consolidado.get() == 1 else "de esta habitación"
            self.lbl_error.configure(
                text=f"Error: El abono supera el saldo pendiente {alcance} ({Moneda.formatear(self.saldo_maximo_permitido)})."
            )
            return

        forma = self.combo_forma.get()
        if forma == "Saldo a Favor" and not es_extraordinario:
            if not self.cliente_id_activo:
                self.lbl_error.configure(text="Error: Cliente no identificado para usar Monedero.")
                return
            if monto > self.saldo_favor_disponible:
                self.lbl_error.configure(
                    text=f"Error: El saldo a favor disponible es {Moneda.formatear(self.saldo_favor_disponible)}."
                )
                return
            max_80 = (self.costo_total_reserva_activa * TOPE_MONEDERO_PCT).quantize(DOS_DECIMALES)
            if self.costo_total_reserva_activa > Decimal("0.00") and monto > max_80:
                mb.showwarning(
                    "Tope de Saldo a Favor",
                    f"Por políticas de la agencia, solo se puede liquidar hasta el 80% del valor del viaje con Saldo a Favor ({Moneda.formatear(max_80)}).",
                    parent=self,
                )
                self.ent_monto.delete(0, "end")
                self.ent_monto.insert(0, str(max_80))
                return

        fecha_db = Utilidades.str_to_db_date(self.ent_fecha.get())
        concepto = self.ent_concepto.get().strip()

        if self._viaje_sel_data:
            self._viaje_sel_data["id_hab_principal"] = self.id_hab_ingreso_activa
            self._viaje_sel_data["id_cliente_pagador"] = self.cliente_id_activo
            self._viaje_sel_data["nombre_pagador_real"] = self._nombre_payer_activo
            self._viaje_sel_data["aplicar_consolidado"] = self.var_aplicar_consolidado.get() == 1

        try:
            self.btn_guardar.configure(state="disabled", text="Procesando transacción...")
            usuario_reg = f"{SessionManager.nombre_asesor or 'Sistema'} ({SessionManager.username or 'n/a'})"
            folio = FinanzasService.registrar_ingreso_transaccional(
                monto=monto,
                forma_pago=forma,
                fecha_db=fecha_db,
                concepto=concepto,
                es_extraordinario=es_extraordinario,
                viaje_data=self._viaje_sel_data,
            )
            if folio:
                try:
                    from base_datos import supabase
                    supabase.table("pagos").update({
                        "usuario_registro": usuario_reg
                    }).eq("folio", folio).execute()
                except Exception:
                    pass

            self.destroy()
            if self.on_success_callback:
                self.on_success_callback(folio, es_extraordinario)
        except PermisoDenegadoError as e:
            self.btn_guardar.configure(state="normal", text="Registrar Ingreso Seguro ✓")
            mb.showerror("Acceso Denegado (Zero Trust)", str(e), parent=self)
        except Exception as e:
            self.btn_guardar.configure(state="normal", text="Registrar Ingreso Seguro ✓")
            self.lbl_error.configure(text=f"Error transaccional: {e}")


# =============================================================================
# MODAL: REGISTRO DE EGRESO (PAGO A OPERADORA / EXTRAORDINARIO)
# =============================================================================
class ModalRegistroEgreso(ctk.CTkToplevel):
    def __init__(self, parent_view, id_hab_predefinida=None, id_grupo_predefinido=None, on_success_callback=None):
        super().__init__(parent_view)
        self.parent_view = parent_view
        self.on_success_callback = on_success_callback
        self.id_hab_egreso = id_hab_predefinida
        self.id_grupo_egreso = id_grupo_predefinido

        self.title("Registrar Egreso (Pago a Operadora / Extraordinario)")
        self.geometry("520x680")
        self.configure(fg_color=TEMA_ERP["topbar_bg"])
        self.attributes("-topmost", True)
        self.grab_set()

        x = parent_view.winfo_rootx() + (parent_view.winfo_width() // 2) - 260
        y = parent_view.winfo_rooty() + (parent_view.winfo_height() // 2) - 340
        self.geometry(f"520x680+{max(0, x)}+{max(0, y)}")

        self._construir_ui(id_hab_predefinida, id_grupo_predefinido)

    def _construir_ui(self, id_hab_predefinida, id_grupo_predefinido):
        header = ctk.CTkFrame(
            self,
            height=58,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=0,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="Pago a Operadora / Egreso",
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(side="left", padx=22)

        body = ctk.CTkFrame(self, fg_color=TEMA_ERP["main_bg"], corner_radius=0)
        body.pack(fill="both", expand=True)

        self.switch_var = ctk.IntVar(value=0)
        self.switch_extra = ctk.CTkSwitch(
            body,
            text="Egreso Extraordinario (Sin ligar a reserva/operadora)",
            variable=self.switch_var,
            font=GestorFuentes.fuente_texto(size=13),
            text_color=TEMA_ERP["texto_gris"],
            progress_color=TEMA_ERP["btn_rojo_bg"],
            command=self._toggle_extraordinario,
        )
        self.switch_extra.pack(pady=(14, 8), padx=24, anchor="w")

        self.lbl_resumen = ctk.CTkLabel(
            body,
            text="",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["amarillo_aviso"],
        )
        self.f_buscador = ctk.CTkFrame(body, fg_color="transparent")
        self.frame_campos = ctk.CTkFrame(body, fg_color="transparent")
        self.frame_campos.pack(fill="x")

        ctk.CTkLabel(
            self.frame_campos,
            text="Operadora Receptora:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.lista_opes = FinanzasService.listar_operadoras()
        self.combo_ope = ctk.CTkOptionMenu(
            self.frame_campos,
            height=36,
            values=self.lista_opes,
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.combo_ope.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Monto a Pagar ($):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_monto = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            validate="key",
            validatecommand=self.parent_view.v_decimal,
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=14),
        )
        self.ent_monto.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Forma de Pago:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.combo_forma = ctk.CTkOptionMenu(
            self.frame_campos,
            height=36,
            values=["Transferencia", "Depósito", "Efectivo", "Tarjeta Empresarial"],
            fg_color=TEMA_ERP["input_bg"],
            button_color=TEMA_ERP["btn_sec_bg"],
            button_hover_color=TEMA_ERP["btn_sec_hover"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.combo_forma.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Fecha de Pago (DD/MM/YYYY):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_fecha = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_fecha.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.ent_fecha.pack(fill="x", padx=24, pady=(2, 10))

        ctk.CTkLabel(
            self.frame_campos,
            text="Concepto:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=TEMA_ERP["texto_blanco"],
        ).pack(fill="x", padx=24)
        self.ent_concepto = ctk.CTkEntry(
            self.frame_campos,
            height=36,
            placeholder_text="Ej. Pago Tarifa Neta o Gasto Operativo",
            fg_color=TEMA_ERP["input_bg"],
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_concepto.pack(fill="x", padx=24, pady=(2, 14))

        self.lbl_error = ctk.CTkLabel(
            body,
            text="",
            text_color=TEMA_ERP["rojo_alerta"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
        )
        self.lbl_error.pack(padx=24, pady=(0, 4))

        if id_hab_predefinida or id_grupo_predefinido:
            self.lbl_resumen.pack(pady=4, padx=24, before=self.frame_campos)
            self._refrescar_info_ope(id_hab_predefinida, id_grupo_predefinido)
        else:
            self.f_buscador.pack(fill="x", padx=24, before=self.frame_campos)
            self.lbl_resumen.pack(pady=4, padx=24, before=self.frame_campos)
            ctk.CTkLabel(
                self.f_buscador,
                text="Ligar a Reserva (Opcional):",
                anchor="w",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                text_color=TEMA_ERP["texto_blanco"],
            ).pack(fill="x")
            self.ent_buscador = ReservaAutocompleteEntry(
                self.f_buscador, on_select_callback=self._al_seleccionar_res_egreso, tipo_busqueda="Egreso"
            )
            self.ent_buscador.pack(fill="x", pady=(2, 6))

        self.btn_guardar = ctk.CTkButton(
            body,
            text="Registrar Egreso Seguro ✓",
            fg_color=TEMA_ERP["btn_rojo_bg"],
            hover_color=TEMA_ERP["btn_rojo_hover"],
            text_color="#FEE2E2",
            font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            height=42,
            corner_radius=6,
            command=self._guardar_egreso,
        )
        self.btn_guardar.pack(fill="x", padx=24, pady=(6, 16))

    def _toggle_extraordinario(self):
        if self.switch_var.get() == 1:
            self.f_buscador.pack_forget()
            self.lbl_resumen.pack_forget()
            self.id_hab_egreso = None
            self.id_grupo_egreso = None
        else:
            if hasattr(self, "ent_buscador"):
                self.f_buscador.pack(fill="x", padx=24, before=self.frame_campos)
            self.lbl_resumen.pack(pady=4, padx=24, before=self.frame_campos)

    def _al_seleccionar_res_egreso(self, item):
        self.id_hab_egreso = item[0]
        self.id_grupo_egreso = None
        self._refrescar_info_ope(self.id_hab_egreso, None)

    def _refrescar_info_ope(self, id_h, id_g):
        try:
            info = FinanzasService.obtener_info_operadora_reserva(id_hab=id_h, id_grupo=id_g)
            self.lbl_resumen.configure(text=info["etiqueta"])
            if info.get("operadora") and info["operadora"] in self.lista_opes:
                self.combo_ope.set(info["operadora"])
        except Exception as e:
            self.lbl_error.configure(text=f"Error consultando operadora: {e}")

    def _guardar_egreso(self):
        es_extraordinario = self.switch_var.get() == 1
        if not Utilidades.validar_campos_llenos([self.ent_monto, self.ent_fecha, self.ent_concepto]):
            self.lbl_error.configure(text="Error: Llena todos los campos obligatorios.")
            return

        try:
            monto = Moneda.a_decimal(self.ent_monto.get())
        except ReglaNegocioFinanzasError:
            self.lbl_error.configure(text="Error: Formato de monto inválido.")
            return

        if monto <= Decimal("0.00"):
            self.lbl_error.configure(text="Error: El monto debe ser mayor a $0.00.")
            return

        try:
            self.btn_guardar.configure(state="disabled", text="Registrando egreso...")
            FinanzasService.registrar_egreso(
                monto=monto,
                forma_pago=self.combo_forma.get(),
                fecha_db=Utilidades.str_to_db_date(self.ent_fecha.get()),
                concepto=self.ent_concepto.get().strip(),
                operadora_nombre=self.combo_ope.get(),
                es_extraordinario=es_extraordinario,
                id_hab=self.id_hab_egreso,
                id_grupo=self.id_grupo_egreso,
            )
            self.destroy()
            if self.on_success_callback:
                self.on_success_callback()
        except PermisoDenegadoError as e:
            self.btn_guardar.configure(state="normal", text="Registrar Egreso Seguro ✓")
            mb.showerror("Acceso Denegado (Zero Trust)", str(e), parent=self)
        except Exception as e:
            self.btn_guardar.configure(state="normal", text="Registrar Egreso Seguro ✓")
            self.lbl_error.configure(text=f"Error registrando egreso: {e}")


# =============================================================================
# VISTA PRINCIPAL: FINANZAS (DECLARADA EXACTAMENTE COMO VistaFinanzas)
# =============================================================================
class VistaFinanzas(ctk.CTkFrame):
    PESOS_COL_GLOBAL = (2, 1, 2, 2, 1, 2, 2, 3)
    MIN_W_GLOBAL = (125, 90, 145, 145, 100, 145, 105, 195)

    PESOS_COL_HABS = (3, 3, 2, 2, 2, 2)
    MIN_W_HABS = (165, 165, 110, 110, 110, 120)

    PESOS_COL_EC = (2, 1, 1, 3, 2, 2, 2)
    MIN_W_EC = (125, 95, 85, 190, 115, 115, 170)

    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color=TEMA_ERP["main_bg"])
        self.master_app = master

        nombre_sesion = SessionManager.nombre_asesor if SessionManager.es_asesor() else "global"
        self.clave_cache = f"finanzas_cache_{nombre_sesion}"

        self.v_decimal = (self.register(Utilidades.validar_decimales), "%P")
        self.id_hab_estado_cuenta = None
        self.lista_procesada_finanzas = []
        self.pagina_actual_finanzas = 1
        self.items_por_pagina = 11
        self.filtro_tipo_actual = "Todos"

        # Estado de panel detalle y guardias de idempotencia
        self._en_panel_detalle = False
        self._cargando = False
        self._ultima_carga_ts = 0.0
        self._nav_seq_esperado = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.frame_global = ctk.CTkFrame(self, fg_color=TEMA_ERP["main_bg"], corner_radius=0)
        self.frame_estado_cuenta = ctk.CTkFrame(self, fg_color=TEMA_ERP["main_bg"], corner_radius=0)

        self.construir_vista_global()
        self.construir_vista_estado_cuenta()
        self.abrir_vista_global()

    def tiene_panel_abierto(self) -> bool:
        return bool(self._en_panel_detalle)

    def _notificar_modo_detalle(self, en_detalle: bool):
        """Oculta o muestra el botón MENÚ al entrar o salir del panel de cuenta del cliente."""
        self._en_panel_detalle = bool(en_detalle)
        raiz = self.winfo_toplevel()
        if hasattr(raiz, "alternar_modo_detalle"):
            raiz.alternar_modo_detalle(self._en_panel_detalle)
        elif hasattr(self.master_app, "alternar_modo_detalle"):
            self.master_app.alternar_modo_detalle(self._en_panel_detalle)

    def _invalidar_caches_relacionados(self):
        CacheManager.invalidar_todo_operativo()

    def cargar_datos_inteligente(self, forzar: bool = False, nav_seq: int = None):
        ahora = time.monotonic()
        if not forzar:
            if self._cargando or (ahora - self._ultima_carga_ts) < 0.5:
                return

        self._cargando = True
        self._ultima_carga_ts = ahora
        seq_local = nav_seq if nav_seq is not None else self._nav_seq_esperado

        self.mostrar_indicador_carga(True)
        threading.Thread(
            target=self._consultar_movimientos_async,
            args=(seq_local,),
            daemon=True,
        ).start()

    def _consultar_movimientos_async(self, seq_local=None):
        try:
            f_desde = Utilidades.str_to_db_date(self.ent_fecha_desde.get().strip())
            f_hasta = Utilidades.str_to_db_date(self.ent_fecha_hasta.get().strip())
            busqueda = self.ent_buscar.get().strip()

            resultado = FinanzasService.listar_movimientos(
                filtro_tipo=self.filtro_tipo_actual,
                fecha_desde=f_desde,
                fecha_hasta=f_hasta,
                busqueda=busqueda,
            )

            def _post_ok():
                self._cargando = False
                if not self.winfo_exists():
                    return
                if seq_local is not None and self._nav_seq_esperado is not None and seq_local != self._nav_seq_esperado:
                    return
                self._aplicar_datos_en_ui(resultado)

            if self.winfo_exists():
                self.after(0, _post_ok)
            else:
                self._cargando = False
        except PermisoDenegadoError as e:
            err_msg = str(e)

            def _post_perm():
                self._cargando = False
                if self.winfo_exists():
                    self._manejar_error_ui("Acceso Denegado", err_msg)

            if self.winfo_exists():
                self.after(0, _post_perm)
            else:
                self._cargando = False
        except Exception as e:
            err_msg = str(e)

            def _post_err():
                self._cargando = False
                if self.winfo_exists():
                    self._manejar_error_ui("Error de Sincronización", err_msg)

            if self.winfo_exists():
                self.after(0, _post_err)
            else:
                self._cargando = False

    def _aplicar_datos_en_ui(self, resultado: dict):
        if not self.winfo_exists():
            return
        self.mostrar_indicador_carga(False)
        self.lista_procesada_finanzas = resultado["movimientos"]
        sum_ing = resultado["total_ingresos"]
        sum_egr = resultado["total_egresos"]
        balance = sum_ing - sum_egr

        self.lbl_val_ingresos.configure(text=Moneda.formatear(sum_ing))
        if SessionManager.es_admin() and hasattr(self, "lbl_val_egresos"):
            self.lbl_val_egresos.configure(text=Moneda.formatear(sum_egr))
            self.lbl_val_balance.configure(
                text=Moneda.formatear(balance),
                text_color=TEMA_ERP["azul_info"] if balance >= Decimal("0.00") else TEMA_ERP["rojo_alerta"],
            )

        self.pagina_actual_finanzas = 1
        self.renderizar_pagina_finanzas()

    def _manejar_error_ui(self, titulo: str, mensaje: str):
        if not self.winfo_exists():
            return
        self.mostrar_indicador_carga(False)
        mb.showerror(titulo, mensaje, parent=self.winfo_toplevel())

    def mostrar_indicador_carga(self, activo: bool):
        if hasattr(self, "badge_activa") and self.badge_activa and self.badge_activa.winfo_exists():
            if activo:
                self.badge_activa.configure(text="SINCRONIZANDO...", fg_color="#1E3A8A", text_color="#93C5FD")
            else:
                self.badge_activa.configure(
                    text="VISTA ACTIVA",
                    fg_color=TEMA_ERP["badge_verde_bg"],
                    text_color=TEMA_ERP["verde_exito"],
                )

    def construir_vista_global(self):
        self.frame_global.grid_rowconfigure(0, weight=0)
        self.frame_global.grid_rowconfigure(1, weight=0)
        self.frame_global.grid_rowconfigure(2, weight=1)
        self.frame_global.grid_columnconfigure(0, weight=1)

        self.sub_header = ctk.CTkFrame(
            self.frame_global,
            height=62,
            corner_radius=0,
            fg_color=TEMA_ERP["topbar_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.sub_header.grid(row=0, column=0, sticky="ew")
        self.sub_header.grid_propagate(False)

        self.left_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.left_sub.pack(side="left", padx=(148, 16), pady=10)

        self.lbl_titulo_fin = ctk.CTkLabel(
            self.left_sub,
            text="Finanzas",
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=22, weight="bold"),
        )
        self.lbl_titulo_fin.pack(side="left", padx=(0, 12))

        self.badge_activa = ctk.CTkLabel(
            self.left_sub,
            text="VISTA ACTIVA",
            fg_color=TEMA_ERP["badge_verde_bg"],
            text_color=TEMA_ERP["verde_exito"],
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=10,
            pady=3,
        )
        self.badge_activa.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            self.left_sub, text="|", text_color="#475569", font=GestorFuentes.fuente_texto(size=16)
        ).pack(side="left", padx=(0, 12))

        self.lbl_sub = ctk.CTkLabel(
            self.left_sub,
            text="Control de Ingresos, Egresos, Recibos y Estados de Cuenta",
            text_color=TEMA_ERP["texto_gris"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.lbl_sub.pack(side="left")

        self.right_sub = ctk.CTkFrame(self.sub_header, fg_color="transparent")
        self.right_sub.pack(side="right", padx=20, pady=10)

        self.icono_ref = IconosUI.refrescar(size=18, color=TEMA_ERP["texto_blanco"])
        self.btn_recargar = ctk.CTkButton(
            self.right_sub,
            text="",
            image=self.icono_ref,
            width=42,
            height=38,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            command=lambda: self._invalidar_caches_relacionados() or self.cargar_datos_inteligente(forzar=True),
        )
        self.btn_recargar.pack(side="left", padx=(0, 8))

        self.icono_embudo = IconosUI.filtro(size=18, color=TEMA_ERP["texto_blanco"])
        self.btn_filtro = ctk.CTkButton(
            self.right_sub,
            text="Tipo: Todos",
            image=self.icono_embudo,
            compound="left",
            width=120,
            height=38,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self._mostrar_menu_filtro_tipo,
        )
        if SessionManager.es_admin():
            self.btn_filtro.pack(side="left", padx=(0, 8))

        self.btn_ingreso = ctk.CTkButton(
            self.right_sub,
            text="+ Nuevo Ingreso",
            width=145,
            height=38,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_verde_bg"],
            hover_color=TEMA_ERP["btn_verde_hover"],
            text_color="#D1FAE5",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self.modal_registrar_ingreso,
        )
        self.btn_ingreso.pack(side="left", padx=(0, 8))

        if SessionManager.es_admin():
            self.btn_egreso = ctk.CTkButton(
                self.right_sub,
                text="- Nuevo Egreso",
                width=145,
                height=38,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_rojo_bg"],
                hover_color=TEMA_ERP["btn_rojo_hover"],
                text_color="#FEE2E2",
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                command=self.modal_registrar_egreso,
            )
            self.btn_egreso.pack(side="left")

        # Telemetría y filtros rápidos
        self.telemetria_bar = ctk.CTkFrame(
            self.frame_global,
            height=50,
            corner_radius=0,
            fg_color=TEMA_ERP["telemetria_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.telemetria_bar.grid(row=1, column=0, sticky="ew")
        self.telemetria_bar.grid_propagate(False)

        self.search_unit = ctk.CTkFrame(self.telemetria_bar, fg_color="transparent")
        self.search_unit.pack(side="left", padx=20, pady=7)

        self.search_box = ctk.CTkFrame(
            self.search_unit,
            width=260,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["input_bg"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
        )
        self.search_box.pack(side="left", padx=(0, 6))
        self.search_box.pack_propagate(False)

        self.icono_lupa_in = IconosUI.lupa(size=16, color=TEMA_ERP["texto_muted"])
        ctk.CTkLabel(self.search_box, text="", image=self.icono_lupa_in, width=24).pack(side="left", padx=(8, 2))

        self.ent_buscar = ctk.CTkEntry(
            self.search_box,
            placeholder_text="Pagador, titular, hotel o folio...",
            placeholder_text_color=TEMA_ERP["texto_muted"],
            height=32,
            corner_radius=0,
            fg_color="transparent",
            border_width=0,
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_buscar.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.ent_buscar.bind("<Return>", lambda event: self.cargar_datos_inteligente(forzar=True))

        self.ent_fecha_desde = ctk.CTkEntry(
            self.search_unit,
            placeholder_text="Desde (DD/MM/YYYY)",
            width=140,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["input_bg"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            placeholder_text_color=TEMA_ERP["texto_muted"],
            justify="center",
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_fecha_desde.pack(side="left", padx=(0, 6))
        self.ent_fecha_desde.bind("<Return>", lambda event: self.cargar_datos_inteligente(forzar=True))

        self.ent_fecha_hasta = ctk.CTkEntry(
            self.search_unit,
            placeholder_text="Hasta (DD/MM/YYYY)",
            width=140,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["input_bg"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            placeholder_text_color=TEMA_ERP["texto_muted"],
            justify="center",
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_fecha_hasta.pack(side="left", padx=(0, 6))
        self.ent_fecha_hasta.bind("<Return>", lambda event: self.cargar_datos_inteligente(forzar=True))

        self.btn_buscar = ctk.CTkButton(
            self.search_unit,
            text="Buscar",
            width=76,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_hover"],
            hover_color=TEMA_ERP["btn_sec_bg"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self.cargar_datos_inteligente(forzar=True),
        )
        self.btn_buscar.pack(side="left")

        self.telemetria_pills = ctk.CTkFrame(self.telemetria_bar, fg_color="transparent")
        self.telemetria_pills.pack(side="right", padx=20, pady=7)

        etiqueta_ing = "Ingresos:" if SessionManager.es_admin() else "Mis Cobros:"
        ctk.CTkLabel(
            self.telemetria_pills, text="●", text_color=TEMA_ERP["verde_exito"], font=GestorFuentes.fuente_texto(size=14)
        ).pack(side="left", padx=(0, 4))
        ctk.CTkLabel(
            self.telemetria_pills, text=etiqueta_ing, text_color=TEMA_ERP["texto_gris"], font=GestorFuentes.fuente_texto(size=13)
        ).pack(side="left", padx=(0, 5))
        self.lbl_val_ingresos = ctk.CTkLabel(
            self.telemetria_pills,
            text="$0.00",
            text_color=TEMA_ERP["verde_exito"],
            font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
        )
        self.lbl_val_ingresos.pack(side="left", padx=(0, 16))

        if SessionManager.es_admin():
            ctk.CTkLabel(
                self.telemetria_pills, text="●", text_color=TEMA_ERP["rojo_alerta"], font=GestorFuentes.fuente_texto(size=14)
            ).pack(side="left", padx=(0, 4))
            ctk.CTkLabel(
                self.telemetria_pills, text="Egresos:", text_color=TEMA_ERP["texto_gris"], font=GestorFuentes.fuente_texto(size=13)
            ).pack(side="left", padx=(0, 5))
            self.lbl_val_egresos = ctk.CTkLabel(
                self.telemetria_pills,
                text="$0.00",
                text_color=TEMA_ERP["rojo_alerta"],
                font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            )
            self.lbl_val_egresos.pack(side="left", padx=(0, 16))

            ctk.CTkLabel(
                self.telemetria_pills, text="●", text_color=TEMA_ERP["azul_info"], font=GestorFuentes.fuente_texto(size=14)
            ).pack(side="left", padx=(0, 4))
            ctk.CTkLabel(
                self.telemetria_pills, text="Balance:", text_color=TEMA_ERP["texto_gris"], font=GestorFuentes.fuente_texto(size=13)
            ).pack(side="left", padx=(0, 5))
            self.lbl_val_balance = ctk.CTkLabel(
                self.telemetria_pills,
                text="$0.00",
                text_color=TEMA_ERP["azul_info"],
                font=GestorFuentes.fuente_titulo(size=14, weight="bold"),
            )
            self.lbl_val_balance.pack(side="left")

        # Tabla de datos
        self.table_wrapper = ctk.CTkFrame(
            self.frame_global,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=8,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.table_wrapper.grid(row=2, column=0, sticky="nsew", padx=20, pady=12)
        self.table_wrapper.grid_rowconfigure(0, weight=0)
        self.table_wrapper.grid_rowconfigure(1, weight=1)
        self.table_wrapper.grid_rowconfigure(2, weight=0)
        self.table_wrapper.grid_columnconfigure(0, weight=1)

        self.header_row = ctk.CTkFrame(
            self.table_wrapper,
            height=42,
            corner_radius=0,
            fg_color=TEMA_ERP["header_tabla_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.header_row.grid(row=0, column=0, sticky="ew")
        self.header_row.grid_propagate(False)

        self.header_grid = ctk.CTkFrame(self.header_row, fg_color="transparent")
        self.header_grid.pack(fill="both", expand=True, padx=14)
        self._configurar_columnas_tabla_global(self.header_grid)

        columnas_global = [
            ("FOLIO", "w", (8, 0)),
            ("FECHA", "center", (0, 0)),
            ("PAGADOR / PROVEEDOR", "w", (4, 0)),
            ("HOTEL / DESTINO", "w", (4, 0)),
            ("MÉTODO", "center", (0, 0)),
            ("CONCEPTO", "w", (4, 0)),
            ("MONTO", "center", (0, 0)),
            ("ACCIONES", "center", (0, 0)),
        ]
        for idx, (texto_col, ancla, pad_x) in enumerate(columnas_global):
            ctk.CTkLabel(
                self.header_grid,
                text=texto_col,
                anchor=ancla,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=idx, sticky="ew", padx=pad_x)

        self.scroll_pagos = ctk.CTkScrollableFrame(
            self.table_wrapper,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=0,
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color="#475569",
        )
        self.scroll_pagos.grid(row=1, column=0, sticky="nsew")
        self.scroll_pagos.grid_columnconfigure(0, weight=1)

        self.pagination_footer = ctk.CTkFrame(
            self.table_wrapper,
            height=44,
            corner_radius=0,
            fg_color=TEMA_ERP["header_tabla_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.pagination_footer.grid(row=2, column=0, sticky="ew")
        self.pagination_footer.grid_propagate(False)

        self.btn_pag_ant = ctk.CTkButton(
            self.pagination_footer,
            text="« Anterior",
            width=95,
            height=30,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12),
            command=self.pagina_anterior_fin,
        )
        self.btn_pag_ant.pack(side="left", padx=14, pady=6)

        self.lbl_info_pagina = ctk.CTkLabel(
            self.pagination_footer,
            text="Página 1 de 1 • (0 movimientos)",
            text_color=TEMA_ERP["texto_gris"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.lbl_info_pagina.pack(side="left", expand=True)

        self.btn_pag_sig = ctk.CTkButton(
            self.pagination_footer,
            text="Siguiente »",
            width=95,
            height=30,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=12),
            command=self.pagina_siguiente_fin,
        )
        self.btn_pag_sig.pack(side="right", padx=14, pady=6)

    def _configurar_columnas_tabla_global(self, contenedor):
        contenedor.grid_rowconfigure(0, weight=1)
        for idx, (peso, min_w) in enumerate(zip(self.PESOS_COL_GLOBAL, self.MIN_W_GLOBAL)):
            contenedor.grid_columnconfigure(idx, weight=peso, uniform="col_fin_main", minsize=min_w)

    def _mostrar_menu_filtro_tipo(self):
        if not SessionManager.es_admin():
            return
        menu = tk.Menu(
            self,
            tearoff=0,
            bg="#0F172A",
            fg="#F8FAFC",
            activebackground="#2563EB",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 11),
        )
        for opcion in ["Todos", "Ingresos", "Egresos"]:
            prefijo = "✓ " if self.filtro_tipo_actual == opcion else "   "
            menu.add_command(
                label=f"{prefijo}{opcion}",
                command=lambda op=opcion: self._seleccionar_filtro_tipo(op),
            )
        x = self.btn_filtro.winfo_rootx()
        y = self.btn_filtro.winfo_rooty() + self.btn_filtro.winfo_height() + 2
        menu.tk_popup(x, y)

    def _seleccionar_filtro_tipo(self, opcion):
        self.filtro_tipo_actual = opcion
        self.btn_filtro.configure(text=f"Tipo: {opcion}")
        self.cargar_datos_inteligente(forzar=True)

    def abrir_vista_global(self, disparar_carga: bool = True, nav_seq: int = None):
        self._notificar_modo_detalle(False)
        self.id_hab_estado_cuenta = None
        self.frame_estado_cuenta.grid_forget()
        self.frame_global.grid(row=0, column=0, sticky="nsew")
        if disparar_carga:
            self.cargar_datos_inteligente(nav_seq=nav_seq)

    def _volver_desde_detalle_ec(self):
        raiz = self.winfo_toplevel()
        if hasattr(raiz, "volver_desde_estado_cuenta"):
            raiz.volver_desde_estado_cuenta()
        else:
            self.abrir_vista_global()

    def renderizar_pagina_finanzas(self):
        for widget in self.scroll_pagos.winfo_children():
            widget.destroy()

        total_movs = len(self.lista_procesada_finanzas)
        total_paginas = max(1, (total_movs + self.items_por_pagina - 1) // self.items_por_pagina)
        self.pagina_actual_finanzas = max(1, min(self.pagina_actual_finanzas, total_paginas))

        self.lbl_info_pagina.configure(
            text=f"Página {self.pagina_actual_finanzas} de {total_paginas} • ({total_movs} movimientos en consulta)"
        )
        self.btn_pag_ant.configure(state="normal" if self.pagina_actual_finanzas > 1 else "disabled")
        self.btn_pag_sig.configure(state="normal" if self.pagina_actual_finanzas < total_paginas else "disabled")

        if not self.lista_procesada_finanzas:
            ctk.CTkLabel(
                self.scroll_pagos,
                text="No se encontraron movimientos financieros con los criterios actuales.",
                font=GestorFuentes.fuente_texto(size=14),
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=0, pady=45)
            return

        inicio = (self.pagina_actual_finanzas - 1) * self.items_por_pagina
        fin = inicio + self.items_por_pagina
        lote_actual = self.lista_procesada_finanzas[inicio:fin]

        fuente_celda = GestorFuentes.fuente_texto(size=13, weight="normal")
        fuente_bold = GestorFuentes.fuente_texto(size=13, weight="bold")

        for r_idx, reg in enumerate(lote_actual):
            id_p = reg["id"]
            fol = reg.get("folio") or "S/F"
            fec = reg.get("fecha") or ""
            tip = reg.get("tipo") or ""
            con = reg.get("concepto") or ""
            cant = reg.get("cantidad_decimal", Moneda.a_decimal(reg.get("cantidad")))
            fpago = reg.get("forma_pago") or ""
            id_hab = reg.get("id_habitacion")
            modalidad = reg.get("modalidad") or ""

            h = reg.get("habitaciones") or {}
            g = h.get("grupos") or {}
            o = reg.get("operadoras") or {}
            tit = reg.get("pagador_real") or h.get("titular") or ""
            nom_grupo = g.get("nombre_grupo") or ""
            hotel_str = h.get("hotel") or g.get("hotel") or nom_grupo or h.get("destino") or ""
            ope = o.get("nombre") or ""

            fecha_formato = Utilidades.db_to_str_date(fec) if "-" in fec else fec

            if modalidad == "Extraordinario":
                titular_col = "⚡ Extraordinario"
                hotel_col = ope if (tip == "Egreso" and ope) else "General"
            elif tip == "Ingreso":
                titular_col = tit or "Sin Titular"
                hotel_col = hotel_str or "Individual"
            else:
                titular_col = ope or tit or "Operadora"
                hotel_col = hotel_str or tit or "—"

            fila = ctk.CTkFrame(
                self.scroll_pagos, fg_color="transparent", corner_radius=6, height=48
            )
            fila.grid(row=r_idx, column=0, sticky="ew", padx=8, pady=2)
            fila.grid_propagate(False)
            self._configurar_columnas_tabla_global(fila)

            fila.bind("<Enter>", lambda e, f=fila: f.configure(fg_color=TEMA_ERP["fila_hover"]))
            fila.bind("<Leave>", lambda e, f=fila: f.configure(fg_color="transparent"))

            es_ingreso = tip == "Ingreso"
            color_monto = TEMA_ERP["verde_exito"] if es_ingreso else TEMA_ERP["rojo_alerta"]
            pref_monto = "+" if es_ingreso else "-"

            celdas = [
                (_truncar_texto(fol, 18), "w", fuente_bold, TEMA_ERP["texto_blanco"], (10, 2)),
                (fecha_formato, "center", fuente_celda, TEMA_ERP["texto_gris"], (2, 2)),
                (_truncar_texto(titular_col, 24), "w", fuente_bold, TEMA_ERP["texto_blanco"], (4, 2)),
                (_truncar_texto(hotel_col, 24), "w", fuente_celda, TEMA_ERP["texto_gris"], (4, 2)),
                (_truncar_texto(fpago, 15), "center", fuente_celda, TEMA_ERP["texto_gris"], (2, 2)),
                (_truncar_texto(con, 26), "w", fuente_celda, TEMA_ERP["texto_blanco"], (4, 2)),
                (f"{pref_monto}{Moneda.formatear(cant)}", "center", fuente_bold, color_monto, (2, 2)),
            ]

            for idx_c, (txt, ancla, fnt, col_t, pad_x) in enumerate(celdas):
                ctk.CTkLabel(fila, text=txt, anchor=ancla, font=fnt, text_color=col_t).grid(
                    row=0, column=idx_c, sticky="ew", padx=pad_x
                )

            f_acc = ctk.CTkFrame(fila, fg_color="transparent")
            f_acc.grid(row=0, column=7, sticky="nsew", padx=4, pady=8)
            f_acc.grid_rowconfigure(0, weight=1)
            f_acc.grid_columnconfigure(0, weight=1, minsize=68)
            f_acc.grid_columnconfigure(1, weight=1, minsize=68)
            f_acc.grid_columnconfigure(2, weight=0, minsize=36)

            puede_recibo = es_ingreso and modalidad != "Extraordinario"
            btn_rec = ctk.CTkButton(
                f_acc,
                text="Recibo",
                width=64,
                height=28,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_azul_bg"] if puede_recibo else TEMA_ERP["btn_sec_bg"],
                hover_color=TEMA_ERP["btn_azul_hover"] if puede_recibo else TEMA_ERP["btn_sec_bg"],
                text_color=TEMA_ERP["texto_blanco"] if puede_recibo else TEMA_ERP["texto_muted"],
                state="normal" if puede_recibo else "disabled",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda p=id_p: self.procesar_recibo_pdf(p),
            )
            btn_rec.grid(row=0, column=0, padx=2)

            tiene_cuenta = bool(id_hab)
            btn_cta = ctk.CTkButton(
                f_acc,
                text="Cuenta",
                width=64,
                height=28,
                corner_radius=6,
                fg_color=TEMA_ERP["morado_cuenta"] if tiene_cuenta else TEMA_ERP["btn_sec_bg"],
                hover_color=TEMA_ERP["morado_hover"] if tiene_cuenta else TEMA_ERP["btn_sec_bg"],
                text_color=TEMA_ERP["texto_blanco"] if tiene_cuenta else TEMA_ERP["texto_muted"],
                state="normal" if tiene_cuenta else "disabled",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda hb=id_hab: self.abrir_estado_cuenta(hb),
            )
            btn_cta.grid(row=0, column=1, padx=2)

            btn_del = ctk.CTkButton(
                f_acc,
                text="✕",
                width=30,
                height=28,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_rojo_bg"],
                hover_color=TEMA_ERP["btn_rojo_hover"],
                text_color="#FEE2E2",
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                command=lambda f_del=fol, t=tip, c=cant, h_as=(h.get("asesor") or ""): self.eliminar_pago(
                    f_del, t, c, h_as
                ),
            )
            btn_del.grid(row=0, column=2, padx=2)

    def pagina_anterior_fin(self):
        if self.pagina_actual_finanzas > 1:
            self.pagina_actual_finanzas -= 1
            self.renderizar_pagina_finanzas()

    def pagina_siguiente_fin(self):
        total_paginas = max(1, (len(self.lista_procesada_finanzas) + self.items_por_pagina - 1) // self.items_por_pagina)
        if self.pagina_actual_finanzas < total_paginas:
            self.pagina_actual_finanzas += 1
            self.renderizar_pagina_finanzas()

    def construir_vista_estado_cuenta(self):
        self.frame_estado_cuenta.grid_rowconfigure(0, weight=0)
        self.frame_estado_cuenta.grid_rowconfigure(1, weight=0)
        self.frame_estado_cuenta.grid_rowconfigure(2, weight=0)
        self.frame_estado_cuenta.grid_rowconfigure(3, weight=1)
        self.frame_estado_cuenta.grid_columnconfigure(0, weight=1)

        self.topbar_ec = ctk.CTkFrame(
            self.frame_estado_cuenta,
            height=62,
            corner_radius=0,
            fg_color=TEMA_ERP["topbar_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.topbar_ec.grid(row=0, column=0, sticky="ew")
        self.topbar_ec.grid_propagate(False)
        self.topbar_ec.grid_columnconfigure(0, weight=0, minsize=115)
        self.topbar_ec.grid_columnconfigure(1, weight=1)
        self.topbar_ec.grid_columnconfigure(2, weight=0)
        self.topbar_ec.grid_rowconfigure(0, weight=1)

        self.btn_volver = ctk.CTkButton(
            self.topbar_ec,
            text="← Volver",
            width=105,
            height=38,
            corner_radius=6,
            fg_color=TEMA_ERP["btn_sec_bg"],
            hover_color=TEMA_ERP["btn_sec_hover"],
            border_width=1,
            border_color=TEMA_ERP["input_border"],
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._volver_desde_detalle_ec,
        )
        self.btn_volver.grid(row=0, column=0, padx=(20, 12), pady=12, sticky="w")

        self.info_ec_frame = ctk.CTkFrame(self.topbar_ec, fg_color="transparent")
        self.info_ec_frame.grid(row=0, column=1, padx=4, pady=8, sticky="w")

        self.lbl_titulo_ec = ctk.CTkLabel(
            self.info_ec_frame,
            text="Estado de Cuenta",
            anchor="w",
            text_color=TEMA_ERP["texto_blanco"],
            font=GestorFuentes.fuente_titulo(size=18, weight="bold"),
        )
        self.lbl_titulo_ec.pack(side="left", padx=(0, 10))

        self.badge_modalidad_ec = ctk.CTkLabel(
            self.info_ec_frame,
            text="EXPEDIENTE FINANCIERO",
            fg_color=TEMA_ERP["header_tabla_bg"],
            text_color=TEMA_ERP["amarillo_aviso"],
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=10,
            pady=3,
        )
        self.badge_modalidad_ec.pack(side="left")

        self.barra_acciones_ec = ctk.CTkFrame(self.topbar_ec, fg_color="transparent")
        self.barra_acciones_ec.grid(row=0, column=2, padx=(6, 20), pady=12, sticky="e")

        self.btn_abonar_ec = ctk.CTkButton(
            self.barra_acciones_ec,
            text="+ Abonar Ingreso",
            width=155,
            height=38,
            corner_radius=6,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            fg_color=TEMA_ERP["btn_verde_bg"],
            hover_color=TEMA_ERP["btn_verde_hover"],
            text_color="#D1FAE5",
            command=lambda: self.modal_registrar_ingreso(self.id_hab_estado_cuenta),
        )
        self.btn_abonar_ec.pack(side="left", padx=4)

        if SessionManager.es_admin():
            self.btn_pagar_op_ec = ctk.CTkButton(
                self.barra_acciones_ec,
                text="- Pagar Operadora",
                width=155,
                height=38,
                corner_radius=6,
                font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                fg_color=TEMA_ERP["btn_rojo_bg"],
                hover_color=TEMA_ERP["btn_rojo_hover"],
                text_color="#FEE2E2",
                command=lambda: self.modal_registrar_egreso(self.id_hab_estado_cuenta),
            )
            self.btn_pagar_op_ec.pack(side="left", padx=4)

        # Tarjetas de resumen del viaje
        self.frame_kpis = ctk.CTkFrame(self.frame_estado_cuenta, fg_color="transparent", height=86)
        self.frame_kpis.grid(row=1, column=0, sticky="ew", padx=20, pady=(10, 8))
        self.frame_kpis.grid_propagate(False)
        self.frame_kpis.grid_columnconfigure((0, 1, 2, 3, 4), weight=1, uniform="kpi_ec")
        self.frame_kpis.grid_rowconfigure(0, weight=1)

        def crear_tarjeta_kpi(parent, titulo, subtitulo, col, color_valor):
            pad_x = (0, 4) if col == 0 else ((4, 0) if col == 4 else 4)
            card = ctk.CTkFrame(
                parent,
                fg_color=TEMA_ERP["card_bg"],
                corner_radius=8,
                border_width=1,
                border_color=TEMA_ERP["card_border"],
            )
            card.grid(row=0, column=col, padx=pad_x, sticky="nsew")
            card.grid_propagate(False)

            ctk.CTkLabel(
                card,
                text=titulo,
                font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
                text_color=TEMA_ERP["texto_muted"],
            ).pack(anchor="w", padx=12, pady=(8, 0))

            lbl_val = ctk.CTkLabel(
                card,
                text="$0.00",
                font=GestorFuentes.fuente_texto(size=17, weight="bold"),
                text_color=color_valor,
            )
            lbl_val.pack(anchor="w", padx=12)

            lbl_sub = ctk.CTkLabel(
                card,
                text=subtitulo,
                font=GestorFuentes.fuente_texto(size=11),
                text_color=TEMA_ERP["texto_gris"],
            )
            lbl_sub.pack(anchor="w", padx=12, pady=(0, 6))
            return lbl_val, lbl_sub

        self.val_costo, self.sub_costo = crear_tarjeta_kpi(
            self.frame_kpis, "COSTO TOTAL VIAJE", "Tarifa neta cliente", 0, TEMA_ERP["texto_blanco"]
        )
        self.val_abonado, self.sub_abonado = crear_tarjeta_kpi(
            self.frame_kpis, "TOTAL ABONADO", "Ingresos aplicados", 1, TEMA_ERP["verde_exito"]
        )
        self.val_saldo, self.sub_saldo = crear_tarjeta_kpi(
            self.frame_kpis, "SALDO PENDIENTE", "Por liquidar", 2, TEMA_ERP["rojo_alerta"]
        )
        self.val_limite, self.sub_limite = crear_tarjeta_kpi(
            self.frame_kpis, "FECHA LÍMITE PAGO", "Compromiso liquidación", 3, TEMA_ERP["amarillo_aviso"]
        )
        self.val_monedero_ec, self.sub_monedero = crear_tarjeta_kpi(
            self.frame_kpis, "MONEDERO DISPONIBLE", "Saldo a favor cliente", 4, TEMA_ERP["azul_info"]
        )

        # Desglose de habitaciones
        self.wrapper_habs = ctk.CTkFrame(
            self.frame_estado_cuenta,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=8,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.wrapper_habs.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.wrapper_habs.grid_columnconfigure(0, weight=1)

        self.header_habs_bar = ctk.CTkFrame(
            self.wrapper_habs,
            height=36,
            corner_radius=0,
            fg_color=TEMA_ERP["header_tabla_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.header_habs_bar.grid(row=0, column=0, sticky="ew")
        self.header_habs_bar.grid_propagate(False)

        self.header_habs_grid = ctk.CTkFrame(self.header_habs_bar, fg_color="transparent")
        self.header_habs_grid.pack(fill="both", expand=True, padx=14)
        self._configurar_columnas_habs(self.header_habs_grid)

        cols_hab = [
            ("TITULAR HABITACIÓN", "w", (8, 0)),
            ("HOTEL / GRUPO", "w", (4, 0)),
            ("COSTO TOTAL", "center", (0, 0)),
            ("MONTO ABONADO", "center", (0, 0)),
            ("SALDO PENDIENTE", "center", (0, 0)),
            ("ESTADO CUENTA", "center", (0, 0)),
        ]
        for idx, (texto_h, ancla, pad_x) in enumerate(cols_hab):
            ctk.CTkLabel(
                self.header_habs_grid,
                text=texto_h,
                anchor=ancla,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=idx, sticky="ew", padx=pad_x)

        self.scroll_habs = ctk.CTkScrollableFrame(
            self.wrapper_habs,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=0,
            height=96,
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color="#475569",
        )
        self.scroll_habs.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self.scroll_habs.grid_columnconfigure(0, weight=1)

        # Historial de pagos
        self.wrapper_ec = ctk.CTkFrame(
            self.frame_estado_cuenta,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=8,
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.wrapper_ec.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 12))
        self.wrapper_ec.grid_rowconfigure(0, weight=0)
        self.wrapper_ec.grid_rowconfigure(1, weight=1)
        self.wrapper_ec.grid_columnconfigure(0, weight=1)

        self.header_ec_bar = ctk.CTkFrame(
            self.wrapper_ec,
            height=40,
            corner_radius=0,
            fg_color=TEMA_ERP["header_tabla_bg"],
            border_width=1,
            border_color=TEMA_ERP["card_border"],
        )
        self.header_ec_bar.grid(row=0, column=0, sticky="ew")
        self.header_ec_bar.grid_propagate(False)

        self.header_ec_grid = ctk.CTkFrame(self.header_ec_bar, fg_color="transparent")
        self.header_ec_grid.pack(fill="both", expand=True, padx=14)
        self._configurar_columnas_ec(self.header_ec_grid)

        cols_ec = [
            ("FOLIO", "w", (8, 0)),
            ("FECHA", "center", (0, 0)),
            ("TIPO MOV.", "center", (0, 0)),
            ("CONCEPTO / PAGADOR", "w", (4, 0)),
            ("FORMA DE PAGO", "center", (0, 0)),
            ("MONTO", "center", (0, 0)),
            ("ACCIONES", "center", (0, 0)),
        ]
        for idx, (texto_ec, ancla, pad_x) in enumerate(cols_ec):
            ctk.CTkLabel(
                self.header_ec_grid,
                text=texto_ec,
                anchor=ancla,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=idx, sticky="ew", padx=pad_x)

        self.scroll_ec = ctk.CTkScrollableFrame(
            self.wrapper_ec,
            fg_color=TEMA_ERP["card_bg"],
            corner_radius=0,
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color="#475569",
        )
        self.scroll_ec.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
        self.scroll_ec.grid_columnconfigure(0, weight=1)

    def _configurar_columnas_habs(self, contenedor):
        contenedor.grid_rowconfigure(0, weight=1)
        for idx, (peso, min_w) in enumerate(zip(self.PESOS_COL_HABS, self.MIN_W_HABS)):
            contenedor.grid_columnconfigure(idx, weight=peso, uniform="col_hab_ec", minsize=min_w)

    def _configurar_columnas_ec(self, contenedor):
        contenedor.grid_rowconfigure(0, weight=1)
        for idx, (peso, min_w) in enumerate(zip(self.PESOS_COL_EC, self.MIN_W_EC)):
            contenedor.grid_columnconfigure(idx, weight=peso, uniform="col_mov_ec", minsize=min_w)

    def abrir_estado_cuenta(self, id_habitacion):
        self.id_hab_estado_cuenta = id_habitacion
        self.cargar_datos_estado_cuenta()

    def cargar_datos_estado_cuenta(self):
        if not self.id_hab_estado_cuenta:
            self._notificar_modo_detalle(False)
            return
        try:
            ec = FinanzasService.obtener_estado_cuenta(self.id_hab_estado_cuenta)
        except PermisoDenegadoError as e:
            self._notificar_modo_detalle(False)
            mb.showerror("Acceso Denegado", str(e), parent=self.winfo_toplevel())
            return
        except Exception as e:
            self._notificar_modo_detalle(False)
            mb.showerror("Error", f"No se pudo cargar el estado de cuenta: {e}", parent=self.winfo_toplevel())
            return

        # Notificar modo detalle únicamente cuando la carga del estado de cuenta fue exitosa
        self.frame_global.grid_forget()
        self.frame_estado_cuenta.grid(row=0, column=0, sticky="nsew")
        self._notificar_modo_detalle(True)

        num_habs = len(ec["habitaciones"])
        self.lbl_titulo_ec.configure(text=_truncar_texto(ec["titulo"], 48))
        self.badge_modalidad_ec.configure(
            text=f"CUENTA AGRUPADA ({num_habs} HABS.)" if num_habs > 1 else "CUENTA INDIVIDUAL (1 HAB.)",
            fg_color="#064E3B" if ec["saldo_total"] <= Decimal("0.01") else TEMA_ERP["header_tabla_bg"],
            text_color=TEMA_ERP["verde_exito"] if ec["saldo_total"] <= Decimal("0.01") else TEMA_ERP["amarillo_aviso"],
        )

        self.val_costo.configure(text=Moneda.formatear(ec["costo_total"]))
        self.sub_costo.configure(text=f"{num_habs} habitación(es) en viaje")

        self.val_abonado.configure(text=Moneda.formatear(ec["abonado_total"]))
        self.sub_abonado.configure(text="Pagos verificados")

        es_liquidado_global = ec["saldo_total"] <= Decimal("0.01")
        self.val_saldo.configure(
            text="Liquidado" if es_liquidado_global else Moneda.formatear(ec["saldo_total"]),
            text_color=TEMA_ERP["verde_exito"] if es_liquidado_global else TEMA_ERP["rojo_alerta"],
        )
        self.sub_saldo.configure(text="Cuenta al corriente" if es_liquidado_global else "Saldo pendiente")

        self.val_limite.configure(text=str(ec["fecha_liquidacion"]))
        self.val_monedero_ec.configure(text=Moneda.formatear(ec["saldo_favor"]))

        for widget in self.scroll_habs.winfo_children():
            widget.destroy()

        fuente_fila = GestorFuentes.fuente_texto(size=13, weight="normal")
        fuente_bold = GestorFuentes.fuente_texto(size=13, weight="bold")

        for idx_h, h_item in enumerate(ec["habitaciones"]):
            f_row = ctk.CTkFrame(self.scroll_habs, fg_color="transparent", corner_radius=6, height=40)
            f_row.grid(row=idx_h, column=0, sticky="ew", padx=6, pady=2)
            f_row.grid_propagate(False)
            self._configurar_columnas_habs(f_row)

            f_row.bind("<Enter>", lambda e, f=f_row: f.configure(fg_color=TEMA_ERP["fila_hover"]))
            f_row.bind("<Leave>", lambda e, f=f_row: f.configure(fg_color="transparent"))

            h_saldo = h_item["saldo"]
            liq_hab = h_saldo <= Decimal("0.01")
            color_s = TEMA_ERP["verde_exito"] if liq_hab else TEMA_ERP["amarillo_aviso"]
            estado_txt = "✓ Liquidado" if liq_hab else f"{Moneda.formatear(h_saldo)} Pdt."

            celdas_h = [
                (_truncar_texto(h_item["titular"], 26), "w", fuente_bold, TEMA_ERP["texto_blanco"], (10, 4)),
                (_truncar_texto(h_item["hotel"], 28), "w", fuente_fila, TEMA_ERP["texto_gris"], (4, 4)),
                (Moneda.formatear(h_item["costo_total"]), "center", fuente_fila, TEMA_ERP["texto_blanco"], (2, 2)),
                (Moneda.formatear(h_item["abonado"]), "center", fuente_bold, TEMA_ERP["verde_exito"], (2, 2)),
                (Moneda.formatear(h_saldo), "center", fuente_bold, color_s, (2, 2)),
                (estado_txt, "center", fuente_bold, color_s, (2, 8)),
            ]
            for idx_c, (txt, ancla, fnt, col_txt, pad_x) in enumerate(celdas_h):
                ctk.CTkLabel(f_row, text=txt, anchor=ancla, font=fnt, text_color=col_txt).grid(
                    row=0, column=idx_c, sticky="ew", padx=pad_x
                )

        for widget in self.scroll_ec.winfo_children():
            widget.destroy()

        if not ec["pagos"]:
            ctk.CTkLabel(
                self.scroll_ec,
                text="No hay pagos ni transacciones registradas en esta cuenta.",
                font=fuente_fila,
                text_color=TEMA_ERP["texto_muted"],
            ).grid(row=0, column=0, pady=30)
            return

        for idx_p, p in enumerate(ec["pagos"]):
            id_p = p["id"]
            fol = p.get("folio") or "S/F"
            fec = p.get("fecha") or ""
            tip = p.get("tipo") or "Ingreso"
            con = p.get("concepto") or ""
            pag_real = p.get("pagador_real") or ""
            con_mostrar = f"{con} ({pag_real})" if pag_real and tip == "Ingreso" else con
            cant = p.get("cantidad_decimal", Moneda.a_decimal(p.get("cantidad")))
            fpago = p.get("forma_pago") or ""

            es_ing = tip == "Ingreso"
            fecha_formato = Utilidades.db_to_str_date(fec) if "-" in fec else fec
            color_monto = TEMA_ERP["verde_exito"] if es_ing else TEMA_ERP["rojo_alerta"]
            color_row = TEMA_ERP["fila_ingreso_bg"] if es_ing else TEMA_ERP["fila_egreso_bg"]
            pref_m = "+" if es_ing else "-"

            fila = ctk.CTkFrame(self.scroll_ec, fg_color=color_row, corner_radius=6, height=46)
            fila.grid(row=idx_p, column=0, sticky="ew", padx=6, pady=2)
            fila.grid_propagate(False)
            self._configurar_columnas_ec(fila)

            celdas_p = [
                (_truncar_texto(fol, 18), "w", fuente_bold, TEMA_ERP["texto_blanco"], (10, 4)),
                (fecha_formato, "center", fuente_fila, TEMA_ERP["texto_gris"], (2, 2)),
                (tip, "center", fuente_bold, color_monto, (2, 2)),
                (_truncar_texto(con_mostrar, 38), "w", fuente_fila, TEMA_ERP["texto_blanco"], (4, 4)),
                (_truncar_texto(fpago, 18), "center", fuente_fila, TEMA_ERP["texto_gris"], (2, 2)),
                (f"{pref_m}{Moneda.formatear(cant)}", "center", fuente_bold, color_monto, (2, 2)),
            ]
            for idx_c, (txt, ancla, fnt, col_txt, pad_x) in enumerate(celdas_p):
                ctk.CTkLabel(fila, text=txt, anchor=ancla, font=fnt, text_color=col_txt).grid(
                    row=0, column=idx_c, sticky="ew", padx=pad_x
                )

            f_acc = ctk.CTkFrame(fila, fg_color="transparent")
            f_acc.grid(row=0, column=6, sticky="nsew", padx=6, pady=8)
            f_acc.grid_rowconfigure(0, weight=1)
            f_acc.grid_columnconfigure((0, 1), weight=1, uniform="btn_ec_row", minsize=76)

            btn_rec_ec = ctk.CTkButton(
                f_acc,
                text="Recibo",
                width=72,
                height=30,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_azul_bg"] if es_ing else TEMA_ERP["btn_sec_bg"],
                hover_color=TEMA_ERP["btn_azul_hover"] if es_ing else TEMA_ERP["btn_sec_bg"],
                text_color=TEMA_ERP["texto_blanco"] if es_ing else TEMA_ERP["texto_muted"],
                state="normal" if es_ing else "disabled",
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                command=lambda p_id=id_p: self.procesar_recibo_pdf(p_id),
            )
            btn_rec_ec.grid(row=0, column=0, padx=2)

            btn_del_ec = ctk.CTkButton(
                f_acc,
                text="Borrar",
                width=72,
                height=30,
                corner_radius=6,
                fg_color=TEMA_ERP["btn_rojo_bg"],
                hover_color=TEMA_ERP["btn_rojo_hover"],
                text_color="#FEE2E2",
                font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
                command=lambda f_del=fol, t=tip, c=cant, as_prop=ec["asesor_propietario"]: self.eliminar_pago(
                    f_del, t, c, as_prop
                ),
            )
            btn_del_ec.grid(row=0, column=1, padx=2)

    def modal_registrar_ingreso(self, id_hab_predefinida=None):
        def _on_ingreso_exitoso(folio, es_extraordinario):
            self._invalidar_caches_relacionados()
            self.cargar_datos_inteligente(forzar=True)
            if self.id_hab_estado_cuenta:
                self.cargar_datos_estado_cuenta()
            if not es_extraordinario:
                AlertasUX.confirmar_accion_critica(
                    self,
                    "Recibo Creado",
                    f"Abono registrado con folio {folio}.\n¿Deseas imprimir el recibo ahora?",
                    lambda: self.procesar_recibo_pdf_por_folio(folio),
                )

        ModalRegistroIngreso(self, id_hab_predefinida=id_hab_predefinida, on_success_callback=_on_ingreso_exitoso)

    def modal_registrar_egreso(self, id_hab_predefinida=None, id_grupo_predefinido=None):
        if not SessionManager.es_admin():
            mb.showerror(
                "Acceso Denegado",
                "Solo el Administrador tiene autorización para registrar egresos de agencia.",
                parent=self.winfo_toplevel(),
            )
            return

        def _on_egreso_exitoso():
            self._invalidar_caches_relacionados()
            self.cargar_datos_inteligente(forzar=True)
            if self.id_hab_estado_cuenta:
                self.cargar_datos_estado_cuenta()

            def _refrescar_alertas_suave():
                if not self.winfo_exists():
                    return
                top = self.winfo_toplevel()
                if hasattr(top, "vista_alertas") and top.vista_alertas and hasattr(top.vista_alertas, "cargar_datos_inteligente"):
                    top.vista_alertas.cargar_datos_inteligente(forzar=True)
                if hasattr(top, "actualizar_badge_alertas"):
                    top.actualizar_badge_alertas()

            self.after(1000, _refrescar_alertas_suave)

        ModalRegistroEgreso(
            self,
            id_hab_predefinida=id_hab_predefinida,
            id_grupo_predefinido=id_grupo_predefinido,
            on_success_callback=_on_egreso_exitoso,
        )

    def procesar_recibo_pdf_por_folio(self, folio: str):
        try:
            id_pago = FinanzasService.obtener_datos_recibo_por_folio(folio)
            if id_pago:
                self.procesar_recibo_pdf(id_pago)
        except Exception as e:
            mb.showerror("Error Recibo", f"No se pudo localizar el recibo del folio {folio}: {e}", parent=self)

    def procesar_recibo_pdf(self, id_pago: int):
        try:
            ruta_pdf = FinanzasService.construir_recibo_pdf(id_pago)
            if ruta_pdf and os.path.exists(ruta_pdf):
                if sys.platform == "win32":
                    os.startfile(ruta_pdf)
                elif sys.platform == "darwin":
                    subprocess.call(["open", ruta_pdf])
                else:
                    subprocess.call(["xdg-open", ruta_pdf])
        except PermisoDenegadoError as e:
            mb.showerror("Acceso Denegado", str(e), parent=self)
        except Exception as e:
            mb.showerror("Error PDF", f"Error al generar el recibo PDF: {e}", parent=self)

    def eliminar_pago(self, folio_del: str, tipo: str, monto, asesor_propietario: str = ""):
        def procesar_borrado():
            try:
                FinanzasService.eliminar_movimiento_transaccional(folio_del, asesor_propietario)
                self._invalidar_caches_relacionados()
                self.cargar_datos_inteligente(forzar=True)
                if self.id_hab_estado_cuenta:
                    self.cargar_datos_estado_cuenta()
            except PermisoDenegadoError as e:
                mb.showerror("Acceso Denegado (Zero Trust)", str(e), parent=self.winfo_toplevel())
            except Exception as e:
                mb.showerror(
                    "Error Transaccional", f"No se pudo revertir el movimiento: {e}", parent=self.winfo_toplevel()
                )

        AlertasUX.confirmar_accion_critica(
            self,
            "Eliminar Movimiento",
            f"¿Eliminar el movimiento {folio_del} ({tipo}) por {Moneda.formatear(monto)} y sincronizar los saldos de todas las habitaciones vinculadas?",
            procesar_borrado,
            es_peligroso=True,
        )


# =============================================================================
# ALIAS DE COMPATIBILIDAD
# =============================================================================
vista_finanzas = VistaFinanzas


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaFinanzas OpenTrip")
    root.geometry("1366x768")
    vista = VistaFinanzas(root)
    vista.pack(fill="both", expand=True)
    root.mainloop()