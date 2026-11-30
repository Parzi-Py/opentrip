# vistas/vista_alertas.py
import customtkinter as ctk
import threading
import os
import re
import time
import json
import webbrowser
import urllib.parse
import tkinter.messagebox as mb
from datetime import datetime, timedelta

from cache_manager import CacheManager
from utilidades import Utilidades
from base_datos import supabase
from auth_manager import SessionManager

# =============================================================================
# PALETA CROMÁTICA ERP EJECUTIVA (OpenTrip Dark UI - Verde & Amarillo)
# =============================================================================
TEMA_ERP = {
    "background": "#080E0B",
    "surface": "#080E0B",
    "surface_container_lowest": "#060B08",
    "surface_container_low": "#0D1712",
    "surface_container": "#101C16",
    "surface_container_high": "#15251D",
    "surface_container_highest": "#1E3529",
    "surface_bright": "#234232",
    "outline": "#6B8E7B",
    "outline_variant": "#1E3529",
    "primary": "#FACC15",
    "primary_container": "#16A34A",
    "on_primary": "#060B08",
    "on_primary_container": "#F0FDF4",
    "secondary": "#22C55E",
    "secondary_container": "#059669",
    "tertiary": "#EAB308",
    "tertiary_container": "#CA8A04",
    "error": "#F87171",
    "error_container": "#991B1B",
    "on_surface": "#F0FDF4",
    "on_surface_variant": "#A7C4B5",
    "card_vencido_stripe": "#F87171",
    "card_urgente_stripe": "#FACC15",
    "card_proximo_stripe": "#22C55E",
    "card_futuro_stripe": "#284737",
}

try:
    from estilos import COLORES, GestorFuentes, IconosUI
except ImportError:
    class GestorFuentes:
        @classmethod
        def fuente_titulo(cls, size=14, weight="bold"):
            return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if weight == "bold" else "normal")

        @classmethod
        def fuente_texto(cls, size=14, weight="normal"):
            return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)

    class IconosUI:
        @staticmethod
        def lupa(size=18, color="#FFFFFF"):
            return None


# =============================================================================
# MODAL: CREACIÓN / EDICIÓN RÁPIDA DE ALARMA PERSONALIZADA (< 15 SEGUNDOS)
# =============================================================================
class ModalNuevaAlarma(ctk.CTkToplevel):
    OPCIONES_ANTICIPACION = {
        "El mismo día (0 días)": 0,
        "1 día antes": 1,
        "3 días antes": 3,
        "7 días antes": 7,
        "Siempre visible hasta completar": -1,
    }
    INV_ANTICIPACION = {v: k for k, v in OPCIONES_ANTICIPACION.items()}

    OPCIONES_TURNO = [
        "Todo el día",
        "Mañana (AM)",
        "Tarde (PM)",
        "Corte 2:00 PM",
        "Corte 5:00 PM",
    ]

    def __init__(self, parent_view, lista_asesores=None, alarma_editar=None, on_success_callback=None):
        super().__init__(parent_view)
        self.parent_view = parent_view
        self.alarma_editar = alarma_editar
        self.on_success_callback = on_success_callback
        self.es_edicion = alarma_editar is not None

        self.title("Editar Alarma Personalizada" if self.es_edicion else "Nueva Alarma Personalizada")
        self.geometry("580x730")
        self.configure(fg_color=TEMA_ERP["surface_container_lowest"])
        self.attributes("-topmost", True)
        self.grab_set()

        x = parent_view.winfo_rootx() + (parent_view.winfo_width() // 2) - 290
        y = parent_view.winfo_rooty() + (parent_view.winfo_height() // 2) - 365
        self.geometry(f"580x730+{max(0, x)}+{max(0, y)}")

        # Validación local de decimales (sin depender de atributos externos)
        self._v_decimal = (self.register(Utilidades.validar_decimales), "%P")

        # Catálogo en memoria para autocompletado inline sin Toplevel anidado
        self._catalogo_clientes = []
        self._popup_clientes = None

        # Preparar asesores disponibles
        asesores_base = [a for a in (lista_asesores or []) if a and a != "Todos los Asesores"]
        if not asesores_base:
            asesores_base = ["Asesor 1", "Asesor 2"]
        self.asesores_disponibles = asesores_base

        self._construir_ui()
        self.bind("<Escape>", lambda e: self._cerrar_popup_clientes(), add="+")
        self.bind("<Destroy>", lambda e: self._cerrar_popup_clientes(), add="+")

        threading.Thread(target=self._cargar_catalogo_clientes_bg, daemon=True).start()

    def _alerta_segura(self, tipo: str, titulo: str, mensaje: str):
        """Evita que messagebox quede oculto detrás de un Toplevel con -topmost."""
        self.attributes("-topmost", False)
        try:
            if tipo == "error":
                mb.showerror(titulo, mensaje, parent=self)
            else:
                mb.showwarning(titulo, mensaje, parent=self)
        finally:
            if self.winfo_exists():
                self.attributes("-topmost", True)
                self.lift()
                self.focus_force()

    def _construir_ui(self):
        # Header ejecutivo
        header = ctk.CTkFrame(
            self,
            height=58,
            corner_radius=0,
            fg_color=TEMA_ERP["surface_container_low"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        titulo_modal = "✎ Editar Alarma Personalizada" if self.es_edicion else "🔔 Nueva Alarma Personalizada"
        ctk.CTkLabel(
            header,
            text=titulo_modal,
            font=GestorFuentes.fuente_titulo(size=17, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
        ).pack(side="left", padx=22)

        ctk.CTkLabel(
            header,
            text="* Campos obligatorios",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["tertiary"],
        ).pack(side="right", padx=22)

        # Cuerpo desplazable
        self.body = ctk.CTkScrollableFrame(
            self,
            corner_radius=0,
            fg_color=TEMA_ERP["background"],
            scrollbar_button_color=TEMA_ERP["surface_container_high"],
        )
        self.body.pack(fill="both", expand=True)

        pad_x = 24
        raw = self.alarma_editar or {}

        # 1. TIPO DE ALARMA (CTkSegmentedButton)
        ctk.CTkLabel(
            self.body,
            text="Tipo de Alarma:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", padx=pad_x, pady=(14, 4))

        self.seg_tipo = ctk.CTkSegmentedButton(
            self.body,
            values=["Pago", "Salida", "Cobro", "Recordatorio"],
            height=34,
            selected_color=TEMA_ERP["primary_container"],
            selected_hover_color=TEMA_ERP["primary"],
            unselected_color=TEMA_ERP["surface_container"],
            unselected_hover_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self._on_cambiar_tipo,
        )
        self.seg_tipo.pack(fill="x", padx=pad_x, pady=(0, 10))
        tipo_ini = raw.get("tipo") if raw.get("tipo") in ("Pago", "Salida", "Cobro", "Recordatorio") else "Pago"
        self.seg_tipo.set(tipo_ini)

        # 2. TÍTULO (OBLIGATORIO)
        ctk.CTkLabel(
            self.body,
            text="Título de la Alarma *:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
        ).pack(fill="x", padx=pad_x, pady=(2, 2))

        self.ent_titulo = ctk.CTkEntry(
            self.body,
            height=36,
            placeholder_text="Ej. Liquidar bloqueo Mazatlán / Cobrar segundo abono",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_titulo.pack(fill="x", padx=pad_x, pady=(0, 10))
        if raw.get("titulo"):
            self.ent_titulo.insert(0, str(raw["titulo"]))

        # 3. FECHA OBJETIVO (OBLIGATORIA) + BOTONES RÁPIDOS + HORARIO/TURNO
        row_fecha_turno = ctk.CTkFrame(self.body, fg_color="transparent")
        row_fecha_turno.pack(fill="x", padx=pad_x, pady=(0, 10))
        row_fecha_turno.grid_columnconfigure(0, weight=3)
        row_fecha_turno.grid_columnconfigure(1, weight=2)

        col_fecha = ctk.CTkFrame(row_fecha_turno, fg_color="transparent")
        col_fecha.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        ctk.CTkLabel(
            col_fecha,
            text="Fecha Objetivo (DD/MM/YYYY) *:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
        ).pack(fill="x", pady=(0, 2))

        self.ent_fecha = ctk.CTkEntry(
            col_fecha,
            height=36,
            placeholder_text="DD/MM/YYYY",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_fecha.pack(fill="x")

        if raw.get("fecha_objetivo"):
            self.ent_fecha.insert(0, Utilidades.db_to_str_date(str(raw["fecha_objetivo"])))
        else:
            self.ent_fecha.insert(0, (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y"))

        # Botones rápidos de fecha (1 clic)
        box_quick_dates = ctk.CTkFrame(col_fecha, fg_color="transparent")
        box_quick_dates.pack(fill="x", pady=(5, 0))

        for lbl_qd, dias_sum in [("Mañana", 1), ("+3 Días", 3), ("+1 Semana", 7)]:
            ctk.CTkButton(
                box_quick_dates,
                text=lbl_qd,
                height=24,
                width=74,
                corner_radius=4,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["primary_container"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["primary"],
                font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
                command=lambda d=dias_sum: self._set_fecha_rapida(d),
            ).pack(side="left", padx=(0, 4))

        col_turno = ctk.CTkFrame(row_fecha_turno, fg_color="transparent")
        col_turno.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        ctk.CTkLabel(
            col_turno,
            text="Horario / Corte:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", pady=(0, 2))

        turno_ini = str(raw.get("hora_turno") or "Todo el día").strip()
        valores_turno = list(self.OPCIONES_TURNO)
        if turno_ini and turno_ini not in valores_turno:
            valores_turno.insert(0, turno_ini)

        self.combo_turno = ctk.CTkComboBox(
            col_turno,
            values=valores_turno,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            button_color=TEMA_ERP["surface_container"],
            button_hover_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.combo_turno.set(turno_ini)
        self.combo_turno.pack(fill="x")

        # 4. MONTO DINÁMICO (SOLO VISIBLE EN 'Pago' O 'Cobro')
        self.frame_monto = ctk.CTkFrame(self.body, fg_color="transparent")
        ctk.CTkLabel(
            self.frame_monto,
            text="Monto ($ MXN) [Opcional]:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["secondary"],
        ).pack(fill="x", pady=(0, 2))

        self.ent_monto = ctk.CTkEntry(
            self.frame_monto,
            height=36,
            placeholder_text="0.00",
            validate="key",
            validatecommand=self._v_decimal,
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=13),
        )
        self.ent_monto.pack(fill="x")
        monto_ini = float(raw.get("monto") or 0.0)
        if monto_ini > 0:
            self.ent_monto.insert(0, f"{monto_ini:.2f}")

        # 5. ANTICIPACIÓN DEL AVISO Y ASESOR
        self.frame_ant_asesor = ctk.CTkFrame(self.body, fg_color="transparent")
        self.frame_ant_asesor.pack(fill="x", padx=pad_x, pady=(0, 10))
        self.frame_ant_asesor.grid_columnconfigure(0, weight=1)
        self.frame_ant_asesor.grid_columnconfigure(1, weight=1)

        col_ant = ctk.CTkFrame(self.frame_ant_asesor, fg_color="transparent")
        col_ant.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkLabel(
            col_ant,
            text="Anticipación del Aviso:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", pady=(0, 2))

        self.combo_anticipacion = ctk.CTkOptionMenu(
            col_ant,
            values=list(self.OPCIONES_ANTICIPACION.keys()),
            height=36,
            fg_color=TEMA_ERP["surface_container_lowest"],
            button_color=TEMA_ERP["surface_container"],
            button_hover_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.combo_anticipacion.pack(fill="x")
        dias_ant_ini = int(raw.get("dias_anticipacion")) if raw.get("dias_anticipacion") is not None else 1
        self.combo_anticipacion.set(self.INV_ANTICIPACION.get(dias_ant_ini, "1 día antes"))

        col_ase = ctk.CTkFrame(self.frame_ant_asesor, fg_color="transparent")
        col_ase.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        ctk.CTkLabel(
            col_ase,
            text="Asesor Asignado:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", pady=(0, 2))

        asesor_ini = raw.get("asesor")
        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            asesor_ini = SessionManager.nombre_asesor
            valores_asesor = [asesor_ini]
        else:
            valores_asesor = list(self.asesores_disponibles)
            if asesor_ini and asesor_ini not in valores_asesor:
                valores_asesor.insert(0, asesor_ini)
            elif not asesor_ini:
                asesor_ini = SessionManager.nombre_asesor if (SessionManager.nombre_asesor in valores_asesor) else valores_asesor[0]

        self.combo_asesor = ctk.CTkOptionMenu(
            col_ase,
            values=valores_asesor,
            height=36,
            state="disabled" if SessionManager.es_asesor() else "normal",
            fg_color=TEMA_ERP["surface_container_lowest"],
            button_color=TEMA_ERP["surface_container"],
            button_hover_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.combo_asesor.set(asesor_ini)
        self.combo_asesor.pack(fill="x")

        # 6. BÚSQUEDA RÁPIDA DE CLIENTE (AUTOCOMPLETADO INLINE SIN TOPLEVEL)
        ctk.CTkLabel(
            self.body,
            text="Buscar Cliente para Auto-rellenar (Opcional):",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["primary"],
        ).pack(fill="x", padx=pad_x, pady=(2, 2))

        self.ent_buscar_cliente = ctk.CTkEntry(
            self.body,
            height=34,
            placeholder_text="Escribe nombre del cliente para llenar referencia y WhatsApp...",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_buscar_cliente.pack(fill="x", padx=pad_x, pady=(0, 8))
        self.ent_buscar_cliente.bind("<KeyRelease>", self._on_buscar_cliente_inline, add="+")
        self.ent_buscar_cliente.bind("<FocusOut>", lambda e: self.after(180, self._cerrar_popup_clientes), add="+")

        # 7. REFERENCIA Y TELÉFONO
        row_ref_tel = ctk.CTkFrame(self.body, fg_color="transparent")
        row_ref_tel.pack(fill="x", padx=pad_x, pady=(0, 10))
        row_ref_tel.grid_columnconfigure(0, weight=3)
        row_ref_tel.grid_columnconfigure(1, weight=2)

        col_ref = ctk.CTkFrame(row_ref_tel, fg_color="transparent")
        col_ref.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkLabel(
            col_ref,
            text="Referencia (Cliente / Hotel / Folio) [Opcional]:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", pady=(0, 2))

        self.ent_referencia = ctk.CTkEntry(
            col_ref,
            height=36,
            placeholder_text="Ej. Familia Pérez - Riu Emerald Bay",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_referencia.pack(fill="x")
        if raw.get("referencia"):
            self.ent_referencia.insert(0, str(raw["referencia"]))

        col_tel = ctk.CTkFrame(row_ref_tel, fg_color="transparent")
        col_tel.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        ctk.CTkLabel(
            col_tel,
            text="Teléfono WhatsApp [Opcional]:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", pady=(0, 2))

        self.ent_telefono = ctk.CTkEntry(
            col_tel,
            height=36,
            placeholder_text="Ej. 3312345678",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_telefono.pack(fill="x")
        if raw.get("telefono"):
            self.ent_telefono.insert(0, str(raw["telefono"]))

        # 8. NOTAS ADICIONALES (OPCIONAL)
        ctk.CTkLabel(
            self.body,
            text="Notas Adicionales [Opcional]:",
            anchor="w",
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(fill="x", padx=pad_x, pady=(0, 2))

        self.ent_notas = ctk.CTkEntry(
            self.body,
            height=36,
            placeholder_text="Instrucciones, clave de confirmación o detalle rápido...",
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=12),
        )
        self.ent_notas.pack(fill="x", padx=pad_x, pady=(0, 14))
        if raw.get("notas"):
            self.ent_notas.insert(0, str(raw["notas"]))

        # Aplicar visibilidad dinámica de monto según el tipo inicial
        self._on_cambiar_tipo(tipo_ini)

        # Footer fijo con botones
        footer = ctk.CTkFrame(
            self,
            height=58,
            corner_radius=0,
            fg_color=TEMA_ERP["surface_container_low"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        ctk.CTkButton(
            footer,
            text="Cancelar",
            width=110,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["surface_container"],
            hover_color=TEMA_ERP["surface_container_high"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self.destroy,
        ).pack(side="left", padx=22, pady=10)

        self.btn_guardar = ctk.CTkButton(
            footer,
            text="Guardar Cambios ✓" if self.es_edicion else "Crear Alarma ✓",
            width=165,
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["secondary_container"],
            hover_color="#008055",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            command=self._guardar_alarma,
        )
        self.btn_guardar.pack(side="right", padx=22, pady=10)

    def _set_fecha_rapida(self, dias_sumar: int):
        f_nueva = (datetime.now() + timedelta(days=dias_sumar)).strftime("%d/%m/%Y")
        self.ent_fecha.delete(0, "end")
        self.ent_fecha.insert(0, f_nueva)

    def _on_cambiar_tipo(self, tipo_val: str):
        if tipo_val in ("Pago", "Cobro"):
            self.frame_monto.pack(fill="x", padx=24, pady=(0, 10), before=self.frame_ant_asesor)
        else:
            self.frame_monto.pack_forget()

    def _cargar_catalogo_clientes_bg(self):
        try:
            res_c = (
                supabase.table("clientes")
                .select("id, nombre, telefono")
                .order("id", desc=True)
                .limit(400)
                .execute()
            )
            clientes = res_c.data or []
            if not clientes:
                return

            q_h = supabase.table("habitaciones").select("id_cliente, hotel, destino, folio, fecha_entrada, saldo_pendiente")
            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                q_h = q_h.eq("asesor", SessionManager.nombre_asesor)
            res_h = q_h.order("id", desc=True).limit(500).execute()

            viaje_por_cliente = {}
            for h in (res_h.data or []):
                cid = h.get("id_cliente")
                if cid and cid not in viaje_por_cliente:
                    dest = (h.get("hotel") or h.get("destino") or "").strip()
                    fol = (h.get("folio") or "").strip()
                    etiqueta_v = dest
                    if fol and fol.lower() != "pendiente":
                        etiqueta_v = f"{dest} (Folio {fol})" if dest else f"Folio {fol}"
                    viaje_por_cliente[cid] = etiqueta_v

            catalogo = []
            for c in clientes:
                cid = c.get("id")
                nom = (c.get("nombre") or "").strip()
                if not nom:
                    continue
                tel = (c.get("telefono") or "").strip()
                viaje = viaje_por_cliente.get(cid, "")
                catalogo.append({
                    "id": cid,
                    "nombre": nom,
                    "telefono": tel,
                    "viaje": viaje,
                })
            self._catalogo_clientes = catalogo
        except Exception as e:
            print(f"Aviso cargando catálogo rápido de clientes en alarma: {e}")

    def _on_buscar_cliente_inline(self, event=None):
        if event and event.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
            return
        q = self.ent_buscar_cliente.get().strip().lower()
        if len(q) < 2 or not self._catalogo_clientes:
            self._cerrar_popup_clientes()
            return

        coincidencias = [
            c for c in self._catalogo_clientes
            if q in c["nombre"].lower() or (c["telefono"] and q in c["telefono"])
        ][:5]

        if not coincidencias:
            self._cerrar_popup_clientes()
            return

        self._mostrar_popup_clientes(coincidencias)

    def _mostrar_popup_clientes(self, items):
        self._cerrar_popup_clientes()
        if not self.winfo_exists():
            return

        top = self.winfo_toplevel()
        self.ent_buscar_cliente.update_idletasks()
        x = self.ent_buscar_cliente.winfo_rootx() - top.winfo_rootx()
        y = (self.ent_buscar_cliente.winfo_rooty() - top.winfo_rooty()) + self.ent_buscar_cliente.winfo_height() + 2
        ancho = max(self.ent_buscar_cliente.winfo_width(), 320)

        self._popup_clientes = ctk.CTkFrame(
            top,
            width=ancho,
            fg_color=TEMA_ERP["surface_container_high"],
            corner_radius=6,
            border_width=1,
            border_color=TEMA_ERP["primary_container"],
        )

        for it in items:
            sub_viaje = f" • {it['viaje']}" if it["viaje"] else ""
            sub_tel = f" ({it['telefono']})" if it["telefono"] else ""
            lbl_btn = f"👤 {it['nombre']}{sub_tel}{sub_viaje}"
            ctk.CTkButton(
                self._popup_clientes,
                text=lbl_btn,
                anchor="w",
                height=30,
                corner_radius=4,
                fg_color="transparent",
                hover_color=TEMA_ERP["primary_container"],
                text_color=TEMA_ERP["on_surface"],
                font=GestorFuentes.fuente_texto(size=11),
                command=lambda dato=it: self._seleccionar_cliente_inline(dato),
            ).pack(fill="x", padx=4, pady=2)

        self._popup_clientes.place(x=x, y=y)
        self._popup_clientes.lift()

    def _seleccionar_cliente_inline(self, dato: dict):
        self._cerrar_popup_clientes()
        self.ent_buscar_cliente.delete(0, "end")
        self.ent_buscar_cliente.insert(0, dato["nombre"])

        ref_auto = f"{dato['nombre']} — {dato['viaje']}" if dato.get("viaje") else dato["nombre"]
        self.ent_referencia.delete(0, "end")
        self.ent_referencia.insert(0, ref_auto)

        if dato.get("telefono"):
            self.ent_telefono.delete(0, "end")
            self.ent_telefono.insert(0, dato["telefono"])

    def _cerrar_popup_clientes(self):
        if self._popup_clientes is not None:
            try:
                if self._popup_clientes.winfo_exists():
                    self._popup_clientes.destroy()
            except Exception:
                pass
            self._popup_clientes = None

    def _guardar_alarma(self):
        titulo = self.ent_titulo.get().strip()
        fecha_txt = self.ent_fecha.get().strip()

        if not titulo:
            self._alerta_segura("warning", "Campo Obligatorio", "Por favor ingresa el título de la alarma.")
            return

        dt_obj = Utilidades.str_to_date(fecha_txt)
        if not dt_obj:
            self._alerta_segura("warning", "Fecha Inválida", "Ingresa una fecha válida en formato DD/MM/YYYY.")
            return

        tipo_sel = self.seg_tipo.get()
        monto_val = 0.0
        if tipo_sel in ("Pago", "Cobro"):
            monto_str = self.ent_monto.get().strip()
            if monto_str:
                try:
                    monto_val = round(float(monto_str), 2)
                except ValueError:
                    self._alerta_segura("warning", "Monto Inválido", "Verifica que el monto tenga formato numérico válido.")
                    return

        dias_ant = self.OPCIONES_ANTICIPACION.get(self.combo_anticipacion.get(), 1)
        hora_turno = self.combo_turno.get().strip() or "Todo el día"

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            asesor_final = SessionManager.nombre_asesor
        else:
            asesor_final = self.combo_asesor.get().strip() or (SessionManager.nombre_asesor or "Asesor 1")

        creado_por = f"{SessionManager.nombre_asesor or 'Sistema'} ({SessionManager.username or 'n/a'})"

        payload = {
            "titulo": titulo,
            "tipo": tipo_sel,
            "fecha_objetivo": dt_obj.strftime("%Y-%m-%d"),
            "hora_turno": hora_turno,
            "dias_anticipacion": int(dias_ant),
            "monto": monto_val,
            "referencia": self.ent_referencia.get().strip() or None,
            "telefono": self.ent_telefono.get().strip() or None,
            "asesor": asesor_final,
            "notas": self.ent_notas.get().strip() or None,
            "completada": bool((self.alarma_editar or {}).get("completada", False)),
            "creado_por": creado_por,
        }

        self.btn_guardar.configure(state="disabled", text="Guardando...")

        def _persistir():
            try:
                if self.es_edicion and self.alarma_editar.get("id"):
                    supabase.table("alarmas_personalizadas").update(payload).eq("id", self.alarma_editar["id"]).execute()
                else:
                    supabase.table("alarmas_personalizadas").insert(payload).execute()

                CacheManager.invalidar_todo_operativo()

                def _post_ok():
                    if not self.winfo_exists():
                        return
                    self.destroy()
                    if callable(self.on_success_callback):
                        self.on_success_callback()

                if self.winfo_exists():
                    self.after(0, _post_ok)
            except Exception as ex:
                err_msg = str(ex)

                def _post_err():
                    if not self.winfo_exists():
                        return
                    self.btn_guardar.configure(
                        state="normal",
                        text="Guardar Cambios ✓" if self.es_edicion else "Crear Alarma ✓",
                    )
                    self._alerta_segura("error", "Error al Guardar Alarma", f"No se pudo guardar en la base de datos:\n{err_msg}")

                if self.winfo_exists():
                    self.after(0, _post_err)

        threading.Thread(target=_persistir, daemon=True).start()


# =============================================================================
# VISTA PRINCIPAL: ALERTAS Y COBRANZA
# =============================================================================
class VistaAlertas(ctk.CTkFrame):
    ARCHIVO_DESCARTES = "alertas_descartadas.json"

    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color=TEMA_ERP["background"])
        self.master_app = master

        # Aislamiento de caché por rol/usuario
        sufijo_sesion = SessionManager.nombre_asesor if SessionManager.es_asesor() else "global"
        self.clave_cache_pagos = f"alertas_pagos_cache_{sufijo_sesion}"
        self.clave_cache_cobros = f"alertas_cobros_cache_{sufijo_sesion}"
        self.clave_cache_seguimiento = f"alertas_seguimiento_cache_{sufijo_sesion}"
        self.clave_cache_personalizadas = f"alertas_pers_cache_{sufijo_sesion}"

        # Guardias de idempotencia y navegación
        self._cargando = False
        self._ultima_carga_ts = 0.0
        self._nav_seq_esperado = None

        # Paginación ERP limitada a 4 alertas por página
        self.items_por_pagina = 4
        self.pagina_actual = 1

        self.categoria_activa = "pagos" if SessionManager.es_admin() else "cobros"
        self.filtro_severidad = "Todos"

        # Listas de datos
        self.alertas_pagos_filtradas = []
        self.alertas_cobros_filtradas = []
        self.alertas_seguimiento_filtradas = []
        self.alertas_personalizadas_filtradas = []

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            self.filtro_asesor = SessionManager.nombre_asesor
        else:
            self.filtro_asesor = "Todos los Asesores"

        self.filtro_operadora = "Todas las Operadoras"
        self.filtro_periodo = "Cualquier Fecha"

        self.lista_asesores = ["Todos los Asesores"]
        self.lista_operadoras = ["Todas las Operadoras"]

        self._construir_ui()

        self.after(200, lambda: self.cargar_filtros_nube() if self.winfo_exists() else None)
        self.after(250, lambda: self.cargar_datos_inteligente() if self.winfo_exists() else None)

    # =========================================================================
    # CONSTRUCCIÓN DE LA INTERFAZ MODERNA
    # =========================================================================
    def _construir_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.scroll_principal = ctk.CTkScrollableFrame(
            self,
            corner_radius=0,
            fg_color=TEMA_ERP["background"],
            scrollbar_button_color=TEMA_ERP["surface_container_high"],
            scrollbar_button_hover_color=TEMA_ERP["surface_bright"],
        )
        self.scroll_principal.grid(row=0, column=0, sticky="nsew")
        self.scroll_principal.grid_columnconfigure(0, weight=1)

        # ---------------------------------------------------------------------
        # 1. SUB-HEADER SUPERIOR CON BREADCRUMBS Y METRIC CARDS
        # ---------------------------------------------------------------------
        self.header_frame = ctk.CTkFrame(
            self.scroll_principal,
            corner_radius=0,
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        self.header_frame.pack(fill="x", padx=0, pady=(0, 14))

        box_bread = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        box_bread.pack(fill="x", padx=(148, 20), pady=(12, 6))

        lbl_bc = ctk.CTkLabel(
            box_bread,
            text="OpenTrip ERP   /   Tesorería y Operaciones   /   Alertas y Cobranza",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            text_color=TEMA_ERP["primary"],
        )
        lbl_bc.pack(side="left")

        self.btn_recargar = ctk.CTkButton(
            box_bread,
            text="⟳ Recargar",
            height=26,
            width=85,
            corner_radius=4,
            fg_color=TEMA_ERP["surface_container"],
            hover_color=TEMA_ERP["surface_container_high"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            command=lambda: self.cargar_datos_inteligente(forzar=True),
        )
        self.btn_recargar.pack(side="right")

        # Botón + Nueva Alarma en box_bread (izquierda de btn_recargar) para no desbordar KPIs
        self.btn_nueva_alarma = ctk.CTkButton(
            box_bread,
            text="+ Nueva Alarma",
            height=26,
            width=118,
            corner_radius=4,
            fg_color=TEMA_ERP["secondary_container"],
            hover_color="#008055",
            text_color="#FFFFFF",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            command=self.abrir_modal_nueva_alarma,
        )
        self.btn_nueva_alarma.pack(side="right", padx=(0, 8))

        self.lbl_sync = ctk.CTkLabel(
            box_bread,
            text="🟢 Actualizado recién",
            font=GestorFuentes.fuente_texto(size=10),
            text_color=TEMA_ERP["outline"],
        )
        self.lbl_sync.pack(side="right", padx=(0, 12))

        box_title_row = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        box_title_row.pack(fill="x", padx=(148, 20), pady=(0, 14))

        left_titles = ctk.CTkFrame(box_title_row, fg_color="transparent")
        left_titles.pack(side="left", fill="y", anchor="w")

        f_tit_badge = ctk.CTkFrame(left_titles, fg_color="transparent")
        f_tit_badge.pack(anchor="w")

        self.lbl_titulo = ctk.CTkLabel(
            f_tit_badge,
            text="Alertas y Cobranza",
            font=GestorFuentes.fuente_titulo(size=22, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
        )
        self.lbl_titulo.pack(side="left", padx=(0, 10))

        self.badge_total_casos = ctk.CTkLabel(
            f_tit_badge,
            text="0 CASOS TOTALES",
            fg_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["primary"],
            corner_radius=4,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            padx=8,
            pady=2,
        )
        self.badge_total_casos.pack(side="left")

        ctk.CTkLabel(
            left_titles,
            text="Centro de control operativo de vencimientos de operadores, cobranza a clientes y tesorería en tiempo real.",
            font=GestorFuentes.fuente_texto(size=12),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(anchor="w", pady=(3, 0))

        right_metrics = ctk.CTkFrame(box_title_row, fg_color="transparent")
        right_metrics.pack(side="right", anchor="e")

        self.card_vencido = self._crear_kpi_chip(right_metrics, "TOTAL VENCIDO", "$0.00 MXN", "0 casos", "error")
        self.card_vencido.pack(side="left", padx=4)

        self.card_urgente = self._crear_kpi_chip(right_metrics, "< 7 DÍAS", "$0.00 MXN", "0 casos", "tertiary")
        self.card_urgente.pack(side="left", padx=4)

        self.card_futuro = self._crear_kpi_chip(right_metrics, "A FUTURO", "$0.00 MXN", "0 casos", "primary")
        self.card_futuro.pack(side="left", padx=4)

        self.btn_exportar_txt = ctk.CTkButton(
            right_metrics,
            text="⬇ Exportar TXT Asesores",
            height=36,
            corner_radius=6,
            fg_color=TEMA_ERP["surface_container_high"],
            hover_color=TEMA_ERP["surface_bright"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=self.exportar_alertas_txt,
        )
        self.btn_exportar_txt.pack(side="left", padx=(8, 0))

        # ---------------------------------------------------------------------
        # 2. SISTEMA DE FILTRADO EN 2 NIVELES
        # ---------------------------------------------------------------------
        self.contenedor_filtros = ctk.CTkFrame(
            self.scroll_principal,
            corner_radius=10,
            fg_color=TEMA_ERP["surface_container_low"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        self.contenedor_filtros.pack(fill="x", padx=20, pady=(0, 14))

        row_n1 = ctk.CTkFrame(self.contenedor_filtros, fg_color="transparent")
        row_n1.pack(fill="x", padx=14, pady=(12, 10))

        box_tabs = ctk.CTkFrame(
            row_n1,
            fg_color=TEMA_ERP["surface_container_lowest"],
            corner_radius=6,
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        box_tabs.pack(side="left")

        self.btn_tab_pagos = ctk.CTkButton(
            box_tabs,
            text="💳 Pagos a Operadoras (0)",
            height=32,
            corner_radius=5,
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self._cambiar_categoria("pagos"),
        )
        if SessionManager.es_admin():
            self.btn_tab_pagos.pack(side="left", padx=3, pady=3)

        self.btn_tab_cobros = ctk.CTkButton(
            box_tabs,
            text="👤 Cobros Clientes (0)",
            height=32,
            corner_radius=5,
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self._cambiar_categoria("cobros"),
        )
        self.btn_tab_cobros.pack(side="left", padx=3, pady=3)

        self.btn_tab_seguimiento = ctk.CTkButton(
            box_tabs,
            text="✈ Seguimiento (0)",
            height=32,
            corner_radius=5,
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self._cambiar_categoria("seguimiento"),
        )
        self.btn_tab_seguimiento.pack(side="left", padx=3, pady=3)

        self.btn_tab_personalizadas = ctk.CTkButton(
            box_tabs,
            text="🔔 Alarmas Personalizadas (0)",
            height=32,
            corner_radius=5,
            font=GestorFuentes.fuente_titulo(size=12, weight="bold"),
            command=lambda: self._cambiar_categoria("personalizadas"),
        )
        self.btn_tab_personalizadas.pack(side="left", padx=3, pady=3)

        self.lbl_modo_vista = ctk.CTkLabel(
            row_n1,
            text="⚡ Vista Operativa Sincronizada",
            font=GestorFuentes.fuente_titulo(size=11),
            text_color=TEMA_ERP["outline"],
        )
        self.lbl_modo_vista.pack(side="right")

        sep = ctk.CTkFrame(self.contenedor_filtros, height=1, fg_color=TEMA_ERP["outline_variant"])
        sep.pack(fill="x", padx=14, pady=0)

        row_n2 = ctk.CTkFrame(self.contenedor_filtros, fg_color="transparent")
        row_n2.pack(fill="x", padx=14, pady=(10, 12))

        box_chips = ctk.CTkFrame(row_n2, fg_color="transparent")
        box_chips.pack(side="left")

        self.chips_btns = {}
        chips_def = [
            ("Todos", "Todos"),
            ("Vencidos", "⛔ Vencidos"),
            ("Urgentes 1-3 días", "⚠️ Urgentes (1 a 3 días)"),
            ("Próximos 4-7 días", "📅 Próximos (4 a 7 días)"),
            ("A Futuro > 7 días", "⏳ A Futuro (> 7 días)"),
        ]
        for label_ui, val_clave in chips_def:
            b = ctk.CTkButton(
                box_chips,
                text=label_ui,
                height=28,
                corner_radius=5,
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda v=val_clave: self._seleccionar_severidad(v),
            )
            b.pack(side="left", padx=2)
            self.chips_btns[val_clave] = b

        box_inputs = ctk.CTkFrame(row_n2, fg_color="transparent")
        box_inputs.pack(side="right")

        self.ent_buscar = ctk.CTkEntry(
            box_inputs,
            placeholder_text="🔍 Filtrar cliente, hotel, folio...",
            width=210,
            height=28,
            corner_radius=4,
            fg_color=TEMA_ERP["surface_container"],
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["on_surface"],
            font=GestorFuentes.fuente_texto(size=11),
        )
        self.ent_buscar.pack(side="left", padx=3)
        self.ent_buscar.bind("<KeyRelease>", lambda e: self.aplicar_filtros_y_paginar())

        self.combo_asesor = ctk.CTkComboBox(
            box_inputs,
            values=self.lista_asesores,
            width=145,
            height=28,
            corner_radius=4,
            state="disabled" if SessionManager.es_asesor() else "readonly",
            font=GestorFuentes.fuente_texto(size=11),
            fg_color=TEMA_ERP["surface_container"],
            border_color=TEMA_ERP["outline_variant"],
            command=self._al_cambiar_filtro_asesor,
        )
        self.combo_asesor.set(self.filtro_asesor)
        self.combo_asesor.pack(side="left", padx=3)

        self.combo_operadora = ctk.CTkComboBox(
            box_inputs,
            values=self.lista_operadoras,
            width=150,
            height=28,
            corner_radius=4,
            state="readonly",
            font=GestorFuentes.fuente_texto(size=11),
            fg_color=TEMA_ERP["surface_container"],
            border_color=TEMA_ERP["outline_variant"],
            command=self._al_cambiar_filtro_operadora,
        )
        self.combo_operadora.set("Todas las Operadoras")
        self.combo_operadora.pack(side="left", padx=3)

        self.btn_reset = ctk.CTkButton(
            box_inputs,
            text="✕",
            width=28,
            height=28,
            corner_radius=4,
            fg_color=TEMA_ERP["surface_container"],
            hover_color=TEMA_ERP["surface_container_high"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            text_color=TEMA_ERP["outline"],
            command=self.restablecer_todos_los_filtros,
        )
        self.btn_reset.pack(side="left", padx=(3, 0))

        # ---------------------------------------------------------------------
        # 3. FEED DE TARJETAS DE ALERTAS
        # ---------------------------------------------------------------------
        self.feed_container = ctk.CTkFrame(self.scroll_principal, fg_color="transparent")
        self.feed_container.pack(fill="x", padx=20, pady=0)

        # ---------------------------------------------------------------------
        # 4. FOOTER CON CONTROLES DE PAGINACIÓN Y ESTADO DE TESORERÍA
        # ---------------------------------------------------------------------
        self.footer_paginacion = ctk.CTkFrame(
            self.scroll_principal,
            height=46,
            corner_radius=10,
            fg_color=TEMA_ERP["surface_container_low"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        self.footer_paginacion.pack(fill="x", padx=20, pady=(12, 20))

        self.lbl_conteo_mostrado = ctk.CTkLabel(
            self.footer_paginacion,
            text="Mostrando 0 de 0 alertas",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["outline"],
        )
        self.lbl_conteo_mostrado.pack(side="left", padx=16)

        self.box_pag_btn = ctk.CTkFrame(self.footer_paginacion, fg_color="transparent")
        self.box_pag_btn.pack(side="left", expand=True)

        self.btn_pag_ant = ctk.CTkButton(
            self.box_pag_btn,
            text="‹",
            width=30,
            height=28,
            corner_radius=4,
            fg_color=TEMA_ERP["surface_container"],
            hover_color=TEMA_ERP["surface_container_high"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            command=self._pagina_anterior,
        )
        self.btn_pag_ant.pack(side="left", padx=2)

        self.lbl_num_pag = ctk.CTkLabel(
            self.box_pag_btn,
            text="Pág. 1 / 1",
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
            padx=8,
        )
        self.lbl_num_pag.pack(side="left")

        self.btn_pag_sig = ctk.CTkButton(
            self.box_pag_btn,
            text="›",
            width=30,
            height=28,
            corner_radius=4,
            fg_color=TEMA_ERP["surface_container"],
            hover_color=TEMA_ERP["surface_container_high"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            command=self._pagina_siguiente,
        )
        self.btn_pag_sig.pack(side="left", padx=2)

        box_right_sync = ctk.CTkFrame(self.footer_paginacion, fg_color="transparent")
        box_right_sync.pack(side="right", padx=16)

        ctk.CTkLabel(
            box_right_sync,
            text="🟢 Sincronizado con tesorería en tiempo real",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["secondary"],
        ).pack(side="right")

        self._actualizar_estilo_tabs()
        self._actualizar_estilo_chips()

    # =========================================================================
    # MODAL DE ALTA / EDICIÓN DE ALARMA PERSONALIZADA
    # =========================================================================
    def abrir_modal_nueva_alarma(self, alarma_editar=None):
        def _on_saved():
            self.categoria_activa = "personalizadas"
            self._actualizar_estilo_tabs()
            self.cargar_datos_inteligente(forzar=True)

        ModalNuevaAlarma(
            self,
            lista_asesores=self.lista_asesores,
            alarma_editar=alarma_editar,
            on_success_callback=_on_saved,
        )

    # =========================================================================
    # HELPERS VISUALES (KPIS Y CHIPS)
    # =========================================================================
    def _crear_kpi_chip(self, parent, titulo, monto, badge_txt, tipo_color):
        color_map = {
            "error": (TEMA_ERP["error_container"], TEMA_ERP["error"], "#FFB4AB"),
            "tertiary": ("#422006", TEMA_ERP["tertiary"], "#FFDDB8"),
            "primary": (TEMA_ERP["surface_container"], TEMA_ERP["primary"], TEMA_ERP["on_surface_variant"]),
        }
        bg_col, fg_col, txt_sub = color_map.get(tipo_color, color_map["primary"])

        frame = ctk.CTkFrame(
            parent,
            corner_radius=6,
            fg_color=bg_col,
            border_width=1,
            border_color=fg_col if tipo_color != "primary" else TEMA_ERP["outline_variant"],
        )
        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(padx=10, pady=5)

        top_l = ctk.CTkFrame(inner, fg_color="transparent")
        top_l.pack(fill="x")

        lbl_t = ctk.CTkLabel(
            top_l,
            text=titulo,
            font=GestorFuentes.fuente_titulo(size=9, weight="bold"),
            text_color=txt_sub,
        )
        lbl_t.pack(side="left")

        lbl_badge = ctk.CTkLabel(
            top_l,
            text=badge_txt,
            font=GestorFuentes.fuente_titulo(size=9, weight="bold"),
            text_color=fg_col,
            fg_color=TEMA_ERP["surface_container_lowest"],
            corner_radius=4,
            padx=5,
            pady=1,
        )
        lbl_badge.pack(side="right", padx=(8, 0))

        lbl_m = ctk.CTkLabel(
            inner,
            text=monto,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=fg_col,
        )
        lbl_m.pack(anchor="w", pady=(2, 0))

        frame._lbl_monto = lbl_m
        frame._lbl_badge = lbl_badge
        return frame

    def _actualizar_estilo_tabs(self):
        tabs = [
            ("pagos", self.btn_tab_pagos),
            ("cobros", self.btn_tab_cobros),
            ("seguimiento", self.btn_tab_seguimiento),
            ("personalizadas", self.btn_tab_personalizadas),
        ]
        for key, btn in tabs:
            if key == self.categoria_activa:
                btn.configure(
                    fg_color=TEMA_ERP["primary_container"],
                    hover_color=TEMA_ERP["primary_container"],
                    text_color=TEMA_ERP["on_primary_container"],
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=TEMA_ERP["surface_container"],
                    text_color=TEMA_ERP["on_surface_variant"],
                )

    def _actualizar_estilo_chips(self):
        for val_clave, btn in self.chips_btns.items():
            if val_clave == self.filtro_severidad:
                btn.configure(
                    fg_color=TEMA_ERP["primary_container"],
                    text_color=TEMA_ERP["on_primary_container"],
                )
            else:
                btn.configure(
                    fg_color=TEMA_ERP["surface_container"],
                    text_color=TEMA_ERP["on_surface_variant"],
                )

    # =========================================================================
    # EVENTOS DE NAVEGACIÓN Y FILTROS
    # =========================================================================
    def _cambiar_categoria(self, nueva_cat):
        if nueva_cat == "pagos" and not SessionManager.es_admin():
            return
        self.categoria_activa = nueva_cat
        self.pagina_actual = 1
        self._actualizar_estilo_tabs()
        self._renderizar_feed_activo()

    def _seleccionar_severidad(self, sev):
        self.filtro_severidad = sev
        self.pagina_actual = 1
        self._actualizar_estilo_chips()
        self.aplicar_filtros_y_paginar()

    def _al_cambiar_filtro_asesor(self, val):
        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            self.filtro_asesor = SessionManager.nombre_asesor
            self.combo_asesor.set(SessionManager.nombre_asesor)
            return
        self.filtro_asesor = val
        self.pagina_actual = 1
        self.aplicar_filtros_y_paginar()

    def _al_cambiar_filtro_operadora(self, val):
        self.filtro_operadora = val
        self.pagina_actual = 1
        self.aplicar_filtros_y_paginar()

    def restablecer_todos_los_filtros(self):
        self.filtro_severidad = "Todos"
        self._actualizar_estilo_chips()
        self.ent_buscar.delete(0, "end")

        if SessionManager.es_asesor() and SessionManager.nombre_asesor:
            self.filtro_asesor = SessionManager.nombre_asesor
            self.combo_asesor.set(SessionManager.nombre_asesor)
        else:
            self.filtro_asesor = "Todos los Asesores"
            self.combo_asesor.set("Todos los Asesores")

        self.filtro_operadora = "Todas las Operadoras"
        self.combo_operadora.set("Todas las Operadoras")

        self.pagina_actual = 1
        self.aplicar_filtros_y_paginar()

    def _pagina_anterior(self):
        if self.pagina_actual > 1:
            self.pagina_actual -= 1
            self._renderizar_feed_activo()

    def _pagina_siguiente(self):
        max_p = self._calcular_max_paginas()
        if self.pagina_actual < max_p:
            self.pagina_actual += 1
            self._renderizar_feed_activo()

    def _calcular_max_paginas(self):
        lista = self._obtener_lista_activa()
        return max(1, (len(lista) + self.items_por_pagina - 1) // self.items_por_pagina)

    def _obtener_lista_activa(self):
        if self.categoria_activa == "pagos":
            return self.alertas_pagos_filtradas
        elif self.categoria_activa == "cobros":
            return self.alertas_cobros_filtradas
        elif self.categoria_activa == "seguimiento":
            return self.alertas_seguimiento_filtradas
        else:
            return self.alertas_personalizadas_filtradas

    # =========================================================================
    # MOTOR DE FILTRADO REACTIVO
    # =========================================================================
    def aplicar_filtros_y_paginar(self):
        if not self.winfo_exists():
            return

        pagos_raw = (CacheManager.obtener_datos(self.clave_cache_pagos) or []) if SessionManager.es_admin() else []
        cobros_raw = CacheManager.obtener_datos(self.clave_cache_cobros) or []
        seguimiento_raw = CacheManager.obtener_datos(self.clave_cache_seguimiento) or []
        pers_raw = CacheManager.obtener_datos(self.clave_cache_personalizadas) or []

        termino = self.ent_buscar.get().strip().lower()
        asesor_filtro_norm = (self.filtro_asesor or "").strip().lower()

        pagos_temp = []
        for p in pagos_raw:
            if termino:
                busc = f"{p['referencia']} {p['hotel']} {p['operadora']} {p.get('tipo_res', '')}".lower()
                if termino not in busc:
                    continue

            if self.filtro_asesor != "Todos los Asesores" and p.get('asesor') and p['asesor'].strip().lower() != asesor_filtro_norm:
                continue

            if self.filtro_operadora != "Todas las Operadoras" and (p.get('operadora') or '').strip().lower() != self.filtro_operadora.lower():
                continue

            d_left = p.get('days_left', 999)
            if self.filtro_severidad == "⛔ Vencidos" and d_left >= 0:
                continue
            elif self.filtro_severidad == "⚠️ Urgentes (1 a 3 días)" and not (0 <= d_left <= 3):
                continue
            elif self.filtro_severidad == "📅 Próximos (4 a 7 días)" and not (4 <= d_left <= 7):
                continue
            elif self.filtro_severidad == "⏳ A Futuro (> 7 días)" and d_left <= 7:
                continue

            pagos_temp.append(p)

        cobros_temp = []
        for c in cobros_raw:
            if termino:
                busc = f"{c['titular']} {c['hotel']} {c['grupo']}".lower()
                if termino not in busc:
                    continue

            if self.filtro_asesor != "Todos los Asesores" and (c.get('asesor') or '').strip().lower() != asesor_filtro_norm:
                continue

            d_diff = c.get('dias_cuota_diff', 999)
            if self.filtro_severidad == "⛔ Vencidos" and not c.get('es_vencido'):
                continue
            elif self.filtro_severidad == "⚠️ Urgentes (1 a 3 días)" and not (0 <= d_diff <= 3 and not c.get('es_vencido')):
                continue
            elif self.filtro_severidad == "📅 Próximos (4 a 7 días)" and not (4 <= d_diff <= 7):
                continue
            elif self.filtro_severidad == "⏳ A Futuro (> 7 días)" and (d_diff <= 7 or c.get('es_vencido')):
                continue

            cobros_temp.append(c)

        seg_temp = []
        for s in seguimiento_raw:
            if termino:
                busc = f"{s['titular']} {s.get('alojamiento_str', '')} {s.get('telefono', '')}".lower()
                if termino not in busc:
                    continue

            if self.filtro_asesor != "Todos los Asesores" and (s.get('asesor') or '').strip().lower() != asesor_filtro_norm:
                continue

            d_seg = s.get('dias_diff', 0)
            if self.filtro_severidad == "⛔ Vencidos" and d_seg >= 0:
                continue
            elif self.filtro_severidad == "⚠️ Urgentes (1 a 3 días)" and not (0 <= d_seg <= 3):
                continue
            elif self.filtro_severidad == "📅 Próximos (4 a 7 días)" and not (4 <= d_seg <= 7):
                continue
            elif self.filtro_severidad == "⏳ A Futuro (> 7 días)" and d_seg <= 7:
                continue

            seg_temp.append(s)

        pers_temp = []
        for ap in pers_raw:
            if termino:
                busc = f"{ap.get('titulo', '')} {ap.get('referencia') or ''} {ap.get('notas') or ''} {ap.get('tipo', '')} {ap.get('hora_turno', '')}".lower()
                if termino not in busc:
                    continue

            if self.filtro_asesor != "Todos los Asesores" and (ap.get('asesor') or '').strip().lower() != asesor_filtro_norm:
                continue

            d_pers = ap.get('dias_restantes', 999)
            if self.filtro_severidad == "⛔ Vencidos" and d_pers >= 0:
                continue
            elif self.filtro_severidad == "⚠️ Urgentes (1 a 3 días)" and not (0 <= d_pers <= 3):
                continue
            elif self.filtro_severidad == "📅 Próximos (4 a 7 días)" and not (4 <= d_pers <= 7):
                continue
            elif self.filtro_severidad == "⏳ A Futuro (> 7 días)" and d_pers <= 7:
                continue

            pers_temp.append(ap)

        self.alertas_pagos_filtradas = sorted(pagos_temp, key=lambda x: x['days_left'])
        self.alertas_cobros_filtradas = sorted(
            cobros_temp,
            key=lambda x: -x.get('dias_retraso', 0)
            if x.get('es_vencido')
            else (x.get('due_date') - datetime.now().date()).days
            if x.get('due_date')
            else 999,
        )
        self.alertas_seguimiento_filtradas = sorted(seg_temp, key=lambda x: x.get('prioridad', 0))
        self.alertas_personalizadas_filtradas = sorted(pers_temp, key=lambda x: x.get('dias_restantes', 999))

        self._actualizar_metricas_globales(pagos_raw, cobros_raw, seguimiento_raw, pers_raw)
        self._renderizar_feed_activo()

    def _actualizar_metricas_globales(self, pagos, cobros, seguimiento, personalizadas=None):
        personalizadas = personalizadas or []
        total_casos = len(pagos) + len(cobros) + len(seguimiento) + len(personalizadas)
        self.badge_total_casos.configure(text=f"{total_casos} CASOS TOTALES")

        self.btn_tab_pagos.configure(text=f"💳 Pagos a Operadoras ({len(self.alertas_pagos_filtradas)})")
        self.btn_tab_cobros.configure(text=f"👤 Cobros Clientes ({len(self.alertas_cobros_filtradas)})")
        self.btn_tab_seguimiento.configure(text=f"✈ Seguimiento ({len(self.alertas_seguimiento_filtradas)})")
        self.btn_tab_personalizadas.configure(text=f"🔔 Alarmas Personalizadas ({len(self.alertas_personalizadas_filtradas)})")

        def _monto_pers_si_aplica(ap):
            if ap.get("tipo") in ("Pago", "Cobro"):
                m = float(ap.get("monto") or 0.0)
                return m if m > 0 else 0.0
            return 0.0

        vencido_monto = (
            sum(p['tarifa'] for p in pagos if p['days_left'] < 0)
            + sum(c['saldo'] for c in cobros if c.get('es_vencido'))
            + sum(_monto_pers_si_aplica(ap) for ap in personalizadas if ap.get('dias_restantes', 0) < 0)
        )
        vencido_casos = (
            sum(1 for p in pagos if p['days_left'] < 0)
            + sum(1 for c in cobros if c.get('es_vencido'))
            + sum(1 for ap in personalizadas if ap.get('dias_restantes', 0) < 0)
        )

        urgente_monto = (
            sum(p['tarifa'] for p in pagos if 0 <= p['days_left'] <= 7)
            + sum(c['saldo'] for c in cobros if (0 <= c.get('dias_cuota_diff', 999) <= 7 and not c.get('es_vencido')))
            + sum(_monto_pers_si_aplica(ap) for ap in personalizadas if 0 <= ap.get('dias_restantes', 999) <= 7)
        )
        urgente_casos = (
            sum(1 for p in pagos if 0 <= p['days_left'] <= 7)
            + sum(1 for c in cobros if (0 <= c.get('dias_cuota_diff', 999) <= 7 and not c.get('es_vencido')))
            + sum(1 for ap in personalizadas if 0 <= ap.get('dias_restantes', 999) <= 7)
        )

        futuro_monto = (
            sum(p['tarifa'] for p in pagos if p['days_left'] > 7)
            + sum(c['saldo'] for c in cobros if (c.get('dias_cuota_diff', 0) > 7 and not c.get('es_vencido')))
            + sum(_monto_pers_si_aplica(ap) for ap in personalizadas if ap.get('dias_restantes', 0) > 7)
        )
        futuro_casos = (
            sum(1 for p in pagos if p['days_left'] > 7)
            + sum(1 for c in cobros if (c.get('dias_cuota_diff', 0) > 7 and not c.get('es_vencido')))
            + sum(1 for ap in personalizadas if ap.get('dias_restantes', 0) > 7)
        )

        self.card_vencido._lbl_monto.configure(text=f"${vencido_monto:,.2f} MXN")
        self.card_vencido._lbl_badge.configure(text=f"{vencido_casos} casos")

        self.card_urgente._lbl_monto.configure(text=f"${urgente_monto:,.2f} MXN")
        self.card_urgente._lbl_badge.configure(text=f"{urgente_casos} casos")

        self.card_futuro._lbl_monto.configure(text=f"${futuro_monto:,.2f} MXN")
        self.card_futuro._lbl_badge.configure(text=f"{futuro_casos} casos")

    # =========================================================================
    # RENDERIZADO VISUAL DEL FEED DE ALERTAS
    # =========================================================================
    def _renderizar_feed_activo(self):
        if not self.winfo_exists():
            return

        for w in self.feed_container.winfo_children():
            w.destroy()

        lista_activa = self._obtener_lista_activa()
        total_items = len(lista_activa)
        max_paginas = self._calcular_max_paginas()

        if self.pagina_actual > max_paginas:
            self.pagina_actual = max_paginas

        inicio = (self.pagina_actual - 1) * self.items_por_pagina
        fin = min(inicio + self.items_por_pagina, total_items)
        lote = lista_activa[inicio:fin]

        self.lbl_conteo_mostrado.configure(
            text=f"Mostrando {inicio + 1 if total_items > 0 else 0} - {fin} de {total_items} alertas"
        )
        self.lbl_num_pag.configure(text=f"Pág. {self.pagina_actual} de {max_paginas}")
        self.btn_pag_ant.configure(state="normal" if self.pagina_actual > 1 else "disabled")
        self.btn_pag_sig.configure(state="normal" if self.pagina_actual < max_paginas else "disabled")

        if not lote:
            empty_card = ctk.CTkFrame(
                self.feed_container,
                corner_radius=8,
                fg_color=TEMA_ERP["surface_container_low"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
            )
            empty_card.pack(fill="x", pady=20)
            ctk.CTkLabel(
                empty_card,
                text="No hay alertas que coincidan con los filtros seleccionados.",
                font=GestorFuentes.fuente_texto(size=13),
                text_color=TEMA_ERP["outline"],
            ).pack(pady=35)
            return

        for item in lote:
            self._construir_tarjeta_alerta(self.feed_container, item)

    def _construir_tarjeta_alerta(self, parent, item):
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color=TEMA_ERP["surface_container_low"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
        )
        card.pack(fill="x", pady=5)
        card.grid_columnconfigure(1, weight=1)

        color_stripe = TEMA_ERP["card_futuro_stripe"]
        if self.categoria_activa == "pagos":
            if item.get("days_left", 999) < 0:
                color_stripe = TEMA_ERP["card_vencido_stripe"]
            elif item.get("days_left", 999) <= 3:
                color_stripe = TEMA_ERP["card_urgente_stripe"]
            elif item.get("days_left", 999) <= 7:
                color_stripe = TEMA_ERP["card_proximo_stripe"]
        elif self.categoria_activa == "cobros":
            if item.get("es_vencido"):
                color_stripe = TEMA_ERP["card_vencido_stripe"]
            elif item.get("dias_cuota_diff", 999) <= 3:
                color_stripe = TEMA_ERP["card_urgente_stripe"]
            elif item.get("dias_cuota_diff", 999) <= 7:
                color_stripe = TEMA_ERP["card_proximo_stripe"]
        elif self.categoria_activa == "personalizadas":
            d_p = item.get("dias_restantes", 999)
            if d_p < 0:
                color_stripe = TEMA_ERP["card_vencido_stripe"]
            elif d_p <= 3:
                color_stripe = TEMA_ERP["card_urgente_stripe"]
            elif d_p <= 7:
                color_stripe = TEMA_ERP["card_proximo_stripe"]
        else:
            color_stripe = TEMA_ERP["secondary"] if item.get("tipo_alerta") == "REGRESO" else TEMA_ERP["primary_container"]

        stripe = ctk.CTkFrame(card, width=6, corner_radius=0, fg_color=color_stripe)
        stripe.grid(row=0, column=0, sticky="ns", padx=(0, 10))

        cuerpo = ctk.CTkFrame(card, fg_color="transparent")
        cuerpo.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=12)
        cuerpo.grid_columnconfigure(0, weight=4)
        cuerpo.grid_columnconfigure(1, weight=3)
        cuerpo.grid_columnconfigure(2, weight=0)

        col_a = ctk.CTkFrame(cuerpo, fg_color="transparent")
        col_a.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        fila_tags = ctk.CTkFrame(col_a, fg_color="transparent")
        fila_tags.pack(anchor="w", pady=(0, 4))

        if self.categoria_activa == "pagos":
            tag_txt = item["urgency"]
            tag_color = color_stripe
            tag_bg = TEMA_ERP["error_container"] if "VENCIDO" in tag_txt else TEMA_ERP["surface_container"]
            tipo_label = item.get("tipo_res", "Individual")
            folio_ref = f"#RES-{item.get('id_ref', '0000')}"
            nom_asesor = item.get("asesor") or "General"
            titular_main = item.get("referencia", "Cliente")
            hotel_operadora = f"🏢 {item.get('hotel', 'Hotel')}   •   Operadora: {item.get('operadora') or 'No asignada'}"

        elif self.categoria_activa == "cobros":
            tag_txt = item["urgency"]
            tag_color = color_stripe
            tag_bg = TEMA_ERP["error_container"] if item.get("es_vencido") else TEMA_ERP["surface_container"]
            tipo_label = "Grupo" if item.get("grupo") else "Individual"
            folio_ref = f"#HAB-{item.get('id_hab', '0000')}"
            nom_asesor = item.get("asesor") or "General"
            titular_main = item.get("titular", "Cliente")
            hotel_operadora = f"🏢 {item.get('hotel') or item.get('grupo') or 'Destino'}"

        elif self.categoria_activa == "personalizadas":
            tag_txt = item["urgency"]
            tag_color = color_stripe
            tag_bg = TEMA_ERP["error_container"] if item.get("dias_restantes", 0) < 0 else TEMA_ERP["surface_container"]
            tipo_label = item.get("tipo", "Recordatorio")
            turno_txt = item.get("hora_turno") or "Todo el día"
            folio_ref = f"⏰ {turno_txt}"
            nom_asesor = item.get("asesor") or "General"
            titular_main = item.get("titulo", "Alarma")
            ref_str = item.get("referencia") or "Sin referencia asociada"
            notas_str = f"   •   📝 {item['notas']}" if item.get("notas") else ""
            hotel_operadora = f"📌 {ref_str}{notas_str}"

        else:
            tag_txt = item["etiqueta"]
            tag_color = color_stripe
            tag_bg = TEMA_ERP["surface_container"]
            tipo_label = item.get("tipo_alerta", "SEGUIMIENTO")
            folio_ref = f"#HAB-{item.get('id_hab', '0000')}"
            nom_asesor = item.get("asesor") or "General"
            titular_main = item.get("titular", "Cliente")
            hotel_operadora = f"📍 {item.get('alojamiento_str', 'Destino')}   •   Fecha: {item.get('fecha_evento_str')}"

        ctk.CTkLabel(
            fila_tags,
            text=f"  {tag_txt}  ",
            fg_color=tag_bg,
            text_color=tag_color,
            corner_radius=4,
            font=GestorFuentes.fuente_titulo(size=10, weight="bold"),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            fila_tags,
            text=f" {tipo_label} ",
            fg_color=TEMA_ERP["surface_container_high"],
            text_color=TEMA_ERP["primary"] if self.categoria_activa == "personalizadas" else TEMA_ERP["outline"],
            corner_radius=4,
            font=GestorFuentes.fuente_titulo(size=10, weight="bold") if self.categoria_activa == "personalizadas" else GestorFuentes.fuente_texto(size=10),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            fila_tags,
            text=folio_ref,
            font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
            text_color=TEMA_ERP["tertiary"] if self.categoria_activa == "personalizadas" else TEMA_ERP["primary"],
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            fila_tags,
            text=f"•   Asesor: {nom_asesor}",
            font=GestorFuentes.fuente_texto(size=11),
            text_color=TEMA_ERP["on_surface_variant"],
        ).pack(side="left")

        ctk.CTkLabel(
            col_a,
            text=titular_main,
            font=GestorFuentes.fuente_titulo(size=15, weight="bold"),
            text_color=TEMA_ERP["on_surface"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            col_a,
            text=hotel_operadora,
            font=GestorFuentes.fuente_texto(size=12),
            text_color=TEMA_ERP["outline"],
        ).pack(anchor="w", pady=(2, 0))

        col_b = ctk.CTkFrame(
            cuerpo,
            fg_color=TEMA_ERP["surface_container_lowest"],
            border_width=1,
            border_color=TEMA_ERP["outline_variant"],
            corner_radius=8,
        )
        col_b.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=2)
        col_b.grid_columnconfigure((0, 1, 2), weight=1)

        if self.categoria_activa == "pagos":
            self._crear_celda_tabular(col_b, 0, "ADEUDO OPERADORA", f"${item['tarifa']:,.2f}", TEMA_ERP["error"] if item.get('days_left', 0) < 0 else TEMA_ERP["on_surface"])
            f_lim = Utilidades.db_to_str_date(item.get('fecha_pago_db'))
            self._crear_celda_tabular(col_b, 1, "FECHA LÍMITE PAGO", f_lim, color_stripe)
            self._crear_celda_tabular(col_b, 2, "TIPO PROVEEDOR", item.get("operadora") or "N/A", TEMA_ERP["outline"])

        elif self.categoria_activa == "cobros":
            self._crear_celda_tabular(col_b, 0, "SALDO PENDIENTE", f"${item['saldo']:,.2f}", TEMA_ERP["error"] if item.get('es_vencido') else TEMA_ERP["tertiary"])
            venc_cobro = Utilidades.db_to_str_date(item['due_date'].strftime("%Y-%m-%d")) if item.get('due_date') else "Pendiente"
            self._crear_celda_tabular(col_b, 1, "PRÓX. VENCIMIENTO", venc_cobro, color_stripe)
            cuota_txt = f"${item['cuota_exigible']:,.2f}" if item.get('frecuencia') != "Único / Al Límite" else "Pago Único"
            self._crear_celda_tabular(col_b, 2, f"CUOTA ({item.get('frecuencia', '')})", cuota_txt, TEMA_ERP["secondary"])

        elif self.categoria_activa == "personalizadas":
            monto_p = float(item.get("monto") or 0.0)
            if item.get("tipo") in ("Pago", "Cobro") and monto_p > 0:
                monto_str = f"${monto_p:,.2f}"
                monto_col = TEMA_ERP["error"] if item.get("dias_restantes", 0) < 0 else TEMA_ERP["secondary"]
            else:
                monto_str = "Sin monto"
                monto_col = TEMA_ERP["outline"]

            self._crear_celda_tabular(col_b, 0, "MONTO ASOCIADO", monto_str, monto_col)
            f_obj_str = Utilidades.db_to_str_date(str(item.get("fecha_objetivo") or ""))
            self._crear_celda_tabular(col_b, 1, "FECHA OBJETIVO", f_obj_str, color_stripe)
            d_ant = int(item.get("dias_anticipacion") if item.get("dias_anticipacion") is not None else 1)
            ant_txt = "Siempre visible" if d_ant == -1 else ("Mismo día" if d_ant == 0 else f"{d_ant} día(s) antes")
            self._crear_celda_tabular(col_b, 2, "ANTICIPACIÓN", ant_txt, TEMA_ERP["primary"])

        else:
            tel_txt = item.get("telefono") or "Sin teléfono"
            self._crear_celda_tabular(col_b, 0, "CONTACTO CLIENTE", tel_txt, TEMA_ERP["secondary"] if item.get("telefono") else TEMA_ERP["error"])
            self._crear_celda_tabular(col_b, 1, "FECHA CLAVE", item.get("fecha_evento_str"), TEMA_ERP["primary"])
            self._crear_celda_tabular(col_b, 2, "TIPO ACCIÓN", item.get("tipo_alerta"), TEMA_ERP["outline"])

        col_c = ctk.CTkFrame(cuerpo, fg_color="transparent")
        col_c.grid(row=0, column=2, sticky="nse", pady=2)

        if self.categoria_activa == "pagos":
            if SessionManager.es_admin():
                btn_pagar = ctk.CTkButton(
                    col_c,
                    text="💳 Pagar Operadora",
                    height=32,
                    corner_radius=6,
                    fg_color=TEMA_ERP["primary"],
                    hover_color=TEMA_ERP["primary_container"],
                    text_color=TEMA_ERP["on_primary"],
                    font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                    command=lambda tid=item['id_ref'], tip=item['tipo_res']: self.accion_pagar_operadora(tid, tip),
                )
                btn_pagar.pack(side="left", padx=3)

            btn_desc = ctk.CTkButton(
                col_c,
                text="Descartar ✕",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["error_container"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface_variant"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_descartar_alerta(it['clave_descarte']),
            )
            btn_desc.pack(side="left", padx=3)

        elif self.categoria_activa == "cobros":
            btn_cta = ctk.CTkButton(
                col_c,
                text="Ver Cuenta",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["surface_container_high"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda hid=item['id_hab']: self.accion_ver_estado_cuenta(hid),
            )
            btn_cta.pack(side="left", padx=3)

            btn_abono = ctk.CTkButton(
                col_c,
                text="💵 Abonar",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["secondary_container"],
                hover_color="#008055",
                text_color="#FFFFFF",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda hid=item['id_hab']: self.accion_abonar(hid),
            )
            btn_abono.pack(side="left", padx=3)

            btn_desc = ctk.CTkButton(
                col_c,
                text="Descartar ✕",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["error_container"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface_variant"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_descartar_alerta(it['clave_descarte']),
            )
            btn_desc.pack(side="left", padx=3)

        elif self.categoria_activa == "personalizadas":
            tel_digitos = re.sub(r'\D', '', str(item.get("telefono") or ""))
            if len(tel_digitos) >= 10:
                ctk.CTkButton(
                    col_c,
                    text="💬 WhatsApp",
                    height=32,
                    corner_radius=6,
                    fg_color=TEMA_ERP["secondary_container"],
                    hover_color="#008055",
                    text_color="#FFFFFF",
                    font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                    command=lambda it=item: self.accion_whatsapp_alarma_personalizada(it),
                ).pack(side="left", padx=3)

            ctk.CTkButton(
                col_c,
                text="⏰ +1 Día",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["surface_container_high"],
                border_width=1,
                border_color=TEMA_ERP["tertiary"],
                text_color=TEMA_ERP["tertiary"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_posponer_alarma_personalizada(it, 1),
            ).pack(side="left", padx=3)

            ctk.CTkButton(
                col_c,
                text="✎ Editar",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["surface_container_high"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.abrir_modal_nueva_alarma(alarma_editar=it),
            ).pack(side="left", padx=3)

            ctk.CTkButton(
                col_c,
                text="✓ Completar",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["primary"],
                hover_color=TEMA_ERP["primary_container"],
                text_color=TEMA_ERP["on_primary"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_completar_alarma_personalizada(it),
            ).pack(side="left", padx=3)

        else:
            btn_wa = ctk.CTkButton(
                col_c,
                text="💬 WhatsApp",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["secondary_container"],
                hover_color="#008055",
                text_color="#FFFFFF",
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_abrir_whatsapp_seguimiento(it),
            )
            btn_wa.pack(side="left", padx=3)

            texto_c = "✓ Cerrar" if item.get('tipo_alerta') == "REGRESO" else "✓ Contactado"
            btn_done = ctk.CTkButton(
                col_c,
                text=texto_c,
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["surface_container_high"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_marcar_contactado(it),
            )
            btn_done.pack(side="left", padx=3)

            btn_desc = ctk.CTkButton(
                col_c,
                text="Descartar ✕",
                height=32,
                corner_radius=6,
                fg_color=TEMA_ERP["surface_container"],
                hover_color=TEMA_ERP["error_container"],
                border_width=1,
                border_color=TEMA_ERP["outline_variant"],
                text_color=TEMA_ERP["on_surface_variant"],
                font=GestorFuentes.fuente_titulo(size=11, weight="bold"),
                command=lambda it=item: self.accion_descartar_alerta(it['clave_descarte']),
            )
            btn_desc.pack(side="left", padx=3)

    def _crear_celda_tabular(self, parent, col, titulo, valor, color_val):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=col, padx=10, pady=8, sticky="ew")

        ctk.CTkLabel(
            box,
            text=titulo,
            font=GestorFuentes.fuente_titulo(size=9, weight="bold"),
            text_color=TEMA_ERP["outline"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            box,
            text=valor,
            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
            text_color=color_val,
        ).pack(anchor="w", pady=(1, 0))

    # =========================================================================
    # CARGA INTELIGENTE CON GUARDIA DE IDEMPOTENCIA (500 ms)
    # =========================================================================
    def cargar_datos_inteligente(self, forzar: bool = False, nav_seq: int = None):
        ahora = time.monotonic()
        if not forzar:
            if self._cargando or (ahora - self._ultima_carga_ts) < 0.5:
                return

        self._cargando = True
        self._ultima_carga_ts = ahora
        seq_local = nav_seq if nav_seq is not None else self._nav_seq_esperado

        if self.winfo_exists():
            self.lbl_sync.configure(text="🔄 Sincronizando...")

        def _hilo():
            try:
                pagos = self._procesar_pagos_masivo() if SessionManager.es_admin() else []
                cobros = self._procesar_cobros_masivo()
                seguimiento = self.obtener_seguimiento_masivo_db()
                personalizadas = self._procesar_alarmas_personalizadas()

                CacheManager.guardar_datos(self.clave_cache_pagos, pagos, (len(pagos), 0))
                CacheManager.guardar_datos(self.clave_cache_cobros, cobros, (len(cobros), 0))
                CacheManager.guardar_datos(self.clave_cache_seguimiento, seguimiento, (len(seguimiento), 0))
                CacheManager.guardar_datos(self.clave_cache_personalizadas, personalizadas, (len(personalizadas), 0))

                def _fin_ok():
                    self._cargando = False
                    if not self.winfo_exists():
                        return
                    if seq_local is not None and self._nav_seq_esperado is not None and seq_local != self._nav_seq_esperado:
                        return
                    self._finalizar_carga_exitosa()

                if self.winfo_exists():
                    self.after(0, _fin_ok)
                else:
                    self._cargando = False
            except Exception as e:
                print(f"Error cargando alertas ERP: {e}")

                def _fin_err():
                    self._cargando = False
                    if self.winfo_exists():
                        self.lbl_sync.configure(text="⚠️ Error de sync")

                if self.winfo_exists():
                    self.after(0, _fin_err)
                else:
                    self._cargando = False

        threading.Thread(target=_hilo, daemon=True).start()

    def _finalizar_carga_exitosa(self):
        if not self.winfo_exists():
            return
        hora_act = datetime.now().strftime("%H:%M")
        self.lbl_sync.configure(text=f"🟢 Sincronizado a las {hora_act}")
        self.aplicar_filtros_y_paginar()

        top = self.winfo_toplevel()
        if hasattr(top, "actualizar_badge_alertas"):
            top.actualizar_badge_alertas()

    def cargar_alertas(self):
        self.cargar_datos_inteligente()

    def cargar_filtros_nube(self):
        def _proceso():
            try:
                res_a = supabase.table("asesores").select("nombre").execute()
                lista_a = [r['nombre'].strip() for r in (res_a.data or []) if r.get('nombre')]
                self.lista_asesores = ["Todos los Asesores"] + sorted(list(set(lista_a)), key=lambda x: x.lower())

                res_op = supabase.table("habitaciones").select("operadora").not_.is_("operadora", "null").neq("operadora", "").execute()
                lista_op = [r['operadora'].strip() for r in (res_op.data or []) if r.get('operadora')]
                self.lista_operadoras = ["Todas las Operadoras"] + sorted(list(set(lista_op)), key=lambda x: x.lower())

                if self.winfo_exists():
                    self.after(0, lambda: self._actualizar_listas_combos() if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error cargando filtros en nube: {e}")

        threading.Thread(target=_proceso, daemon=True).start()

    def _actualizar_listas_combos(self):
        if not self.winfo_exists():
            return
        try:
            self.combo_asesor.configure(values=self.lista_asesores)
            self.combo_operadora.configure(values=self.lista_operadoras)
            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                self.combo_asesor.set(SessionManager.nombre_asesor)
        except Exception:
            pass

    # =========================================================================
    # EXTRACTOR ESTÁTICO DE ALARMAS PERSONALIZADAS
    # =========================================================================
    @staticmethod
    def _procesar_alarmas_personalizadas():
        hoy = datetime.now().date()
        tarjetas = []
        try:
            res = (
                supabase.table("alarmas_personalizadas")
                .select("*")
                .eq("completada", False)
                .order("fecha_objetivo", desc=False)
                .execute()
            )
            asesor_sesion_norm = (
                SessionManager.nombre_asesor.strip().lower()
                if (SessionManager.es_asesor() and SessionManager.nombre_asesor)
                else ""
            )

            for row in (res.data or []):
                asesor_row = (row.get("asesor") or "").strip()
                if asesor_sesion_norm and asesor_row.lower() != asesor_sesion_norm:
                    continue

                f_obj = Utilidades.str_to_date(row.get("fecha_objetivo"))
                if not f_obj:
                    continue

                dias_restantes = (f_obj - hoy).days
                dias_ant = int(row.get("dias_anticipacion") if row.get("dias_anticipacion") is not None else 1)

                # Ventana de visibilidad: -1 (siempre visible) o dentro de días de anticipación (incluye vencidas < 0)
                if dias_ant != -1 and dias_restantes > dias_ant:
                    continue

                if dias_restantes < 0:
                    urg = f"Vencida hace {abs(dias_restantes)} día(s)"
                elif dias_restantes == 0:
                    urg = "¡Vence HOY!"
                elif dias_restantes <= 3:
                    urg = f"En {dias_restantes} día(s) ({dias_restantes * 24} hrs)"
                elif dias_restantes <= 7:
                    urg = f"En {dias_restantes} días"
                else:
                    urg = f"Programada • En {dias_restantes} días"

                item = dict(row)
                item["dias_restantes"] = dias_restantes
                item["urgency"] = urg
                tarjetas.append(item)
        except Exception as e:
            print(f"Aviso consultando alarmas_personalizadas: {e}")
        return tarjetas

    # =========================================================================
    # EXTRACTORES DE DATOS FINANCIEROS Y OPERATIVOS
    # =========================================================================
    def _procesar_pagos_masivo(self):
        hoy = datetime.now().date()
        deudas = []
        try:
            res_egr = supabase.table("pagos").select("id_grupo, id_habitacion, cantidad").eq("tipo", "Egreso").execute()
            pagos_g = {}
            pagos_h = {}
            for p in (res_egr.data or []):
                g_id = p.get('id_grupo')
                h_id = p.get('id_habitacion')
                cant = float(p.get('cantidad', 0.0) or 0.0)
                if g_id:
                    pagos_g[g_id] = pagos_g.get(g_id, 0.0) + cant
                if h_id:
                    pagos_h[h_id] = pagos_h.get(h_id, 0.0) + cant

            res_g = supabase.table("grupos").select(
                "id, nombre_grupo, hotel, operadora, tarifa_proveedor, fecha_pago_proveedor, notas"
            ).eq("estado", "Activo").not_.is_("fecha_pago_proveedor", "null").neq("fecha_pago_proveedor", "").execute()

            for g in (res_g.data or []):
                g_id = g['id']
                clave_desc = f"pago_grupo_{g_id}"
                if self.esta_descartada(clave_desc, g.get('notas', '')):
                    continue
                tarifa = float(g.get('tarifa_proveedor', 0.0) or 0.0)
                deuda = tarifa - pagos_g.get(g_id, 0.0)
                if deuda > 0.01:
                    deudas.append({
                        "id_ref": g_id,
                        "tipo_res": "Grupo",
                        "referencia": g.get('nombre_grupo'),
                        "hotel": g.get('hotel') or g.get('nombre_grupo'),
                        "operadora": g.get('operadora') or "Operadora Grupos",
                        "tarifa": deuda,
                        "fecha_pago_db": g.get('fecha_pago_proveedor'),
                        "asesor": "Administrador",
                        "clave_descarte": clave_desc,
                    })

            q_h = supabase.table("habitaciones").select(
                "id, titular, hotel, destino, operadora, tarifa_proveedor, fecha_pago_proveedor, fecha_liquidacion, id_grupo, asesor, notas"
            )
            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                q_h = q_h.eq("asesor", SessionManager.nombre_asesor)
            res_h = q_h.execute()

            for h in (res_h.data or []):
                if h.get('id_grupo') is not None and h.get('id_grupo') != 0:
                    continue
                h_id = h['id']
                clave_desc = f"pago_hab_{h_id}"
                if self.esta_descartada(clave_desc, h.get('notas', '')):
                    continue
                tarifa = float(h.get('tarifa_proveedor', 0.0) or 0.0)
                deuda = tarifa - pagos_h.get(h_id, 0.0)
                f_pago = h.get('fecha_pago_proveedor') or h.get('fecha_liquidacion')
                if deuda > 0.01 and f_pago and str(f_pago).strip() not in ("Pendiente", ""):
                    deudas.append({
                        "id_ref": h_id,
                        "tipo_res": "Individual",
                        "referencia": h.get('titular'),
                        "hotel": h.get('hotel') or h.get('destino') or 'Individual',
                        "operadora": h.get('operadora') or "Operadora",
                        "tarifa": deuda,
                        "fecha_pago_db": f_pago,
                        "asesor": h.get('asesor'),
                        "clave_descarte": clave_desc,
                    })
        except Exception as e:
            print(f"Error procesando pagos operadoras: {e}")

        tarjetas = []
        for d in deudas:
            f_dt = Utilidades.str_to_date(d['fecha_pago_db'])
            if not f_dt:
                continue
            d_left = (f_dt - hoy).days
            if d_left < 0:
                urg = f"Límite vencido hace {abs(d_left)} días"
            elif d_left <= 3:
                urg = f"Vence en {d_left} días ({d_left * 24} hrs)"
            elif d_left <= 7:
                urg = f"Vence en {d_left} días"
            else:
                urg = f"Programado • Vence en {d_left} días"

            d["days_left"] = d_left
            d["urgency"] = urg
            tarjetas.append(d)
        return tarjetas

    def _procesar_cobros_masivo(self):
        hoy = datetime.now().date()
        tarjetas = []
        try:
            cols_base = (
                "id, titular, saldo_pendiente, asesor, id_grupo, fecha_limite_pago, "
                "fecha_ultimo_abono, fecha_reserva, monto_abonado, hotel, "
                "id_cliente_responsable, id_cliente, notas, "
                "grupos(nombre_grupo, fecha_entrada)"
            )

            def _consultar_cobros(con_frecuencia: bool):
                cols = f"{cols_base}, frecuencia_pago" if con_frecuencia else cols_base
                q = supabase.table("habitaciones").select(cols).gt("saldo_pendiente", 0)
                if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                    q = q.eq("asesor", SessionManager.nombre_asesor)
                return q.execute()

            try:
                res = _consultar_cobros(True)
            except Exception as e_col:
                if "frecuencia_pago" in str(e_col).lower():
                    res = _consultar_cobros(False)
                else:
                    raise

            cuentas_map = {}
            for h in (res.data or []):
                pagador_id = h.get('id_cliente_responsable') or h.get('id_cliente') or h['id']
                grp_id = h.get('id_grupo')
                clave = f"grp_{grp_id}_{pagador_id}" if grp_id else f"ind_{h.get('hotel')}_{pagador_id}"
                cuentas_map.setdefault(clave, []).append(h)

            for clave, habs in cuentas_map.items():
                saldo_tot = sum(float(x.get('saldo_pendiente', 0.0) or 0.0) for x in habs)
                if saldo_tot <= 0.01:
                    continue

                h_lead = habs[0]
                clave_desc = f"cobro_{clave}"
                notas_txt = " ".join([str(x.get("notas", "")) for x in habs])
                if self.esta_descartada(clave_desc, notas_txt):
                    continue

                g_info = h_lead.get('grupos') or {}
                hotel = h_lead.get('hotel') or g_info.get('nombre_grupo') or 'Destino Individual'
                asesor = h_lead.get('asesor') or 'Sin asesor'

                frecuencia = "Único / Al Límite"
                for h_item in habs:
                    f_col = str(h_item.get("frecuencia_pago") or "").strip()
                    if f_col in ["Semanal", "Quincenal", "Mensual", "Único / Al Límite"]:
                        frecuencia = f_col
                        break
                    n_txt = str(h_item.get("notas") or "")
                    if "[Frecuencia:" in n_txt:
                        m_f = re.search(r"\[Frecuencia:\s*([^\]]+)\]", n_txt)
                        if m_f:
                            f_ext = m_f.group(1).strip()
                            if f_ext in ["Semanal", "Quincenal", "Mensual", "Único / Al Límite"]:
                                frecuencia = f_ext
                                break

                fecha_lim = None
                for h_item in habs:
                    fl_r = h_item.get('fecha_limite_pago')
                    if fl_r and str(fl_r).strip() not in ("Pendiente", ""):
                        f_cand = Utilidades.str_to_date(str(fl_r))
                        if f_cand and (fecha_lim is None or f_cand < fecha_lim):
                            fecha_lim = f_cand

                if fecha_lim is None and g_info.get('fecha_entrada'):
                    f_ent = Utilidades.str_to_date(str(g_info.get('fecha_entrada')))
                    if f_ent:
                        fecha_lim = f_ent - timedelta(days=22)

                dias_lim = (fecha_lim - hoy).days if fecha_lim else 999
                es_venc = dias_lim < 0

                if frecuencia == "Único / Al Límite":
                    cuota_exigible = saldo_tot
                else:
                    cuota_exigible, _, _, _ = Utilidades.calcular_plan_pagos(
                        saldo_tot,
                        None,
                        fecha_lim.strftime("%Y-%m-%d") if fecha_lim else None,
                        frecuencia,
                    )

                if es_venc:
                    urg = f"Liquidación Vencida hace {abs(dias_lim)} días"
                elif dias_lim <= 3:
                    urg = f"Vence en {dias_lim} días ({dias_lim * 24} hrs)"
                elif dias_lim <= 7:
                    urg = f"Vence en {dias_lim} días"
                else:
                    urg = f"Programado • Vence en {dias_lim} días"

                tarjetas.append({
                    "id_hab": h_lead['id'],
                    "titular": h_lead.get('titular'),
                    "hotel": hotel,
                    "grupo": g_info.get('nombre_grupo'),
                    "asesor": asesor,
                    "saldo": saldo_tot,
                    "cuota_exigible": cuota_exigible,
                    "frecuencia": frecuencia,
                    "due_date": fecha_lim,
                    "es_vencido": es_venc,
                    "dias_retraso": abs(dias_lim) if es_venc else 0,
                    "dias_cuota_diff": dias_lim,
                    "urgency": urg,
                    "clave_descarte": clave_desc,
                })
        except Exception as e:
            print(f"Error procesando cobros ERP: {e}")
        return tarjetas

    @staticmethod
    def obtener_seguimiento_masivo_db():
        hoy = datetime.now().date()
        tarjetas = []
        try:
            q_seg = supabase.table("habitaciones").select(
                "id, titular, destino, hotel, fecha_entrada, fecha_salida, asesor, id_cliente, notas, viaje_cerrado"
            ).or_("id_grupo.is.null,id_grupo.eq.0")
            if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                q_seg = q_seg.eq("asesor", SessionManager.nombre_asesor)
            res = q_seg.execute()

            ids_cli = list({h.get("id_cliente") for h in (res.data or []) if h.get("id_cliente")})
            tel_map = {}
            if ids_cli:
                try:
                    res_c = supabase.table("clientes").select("id, telefono, telefono_adicional").in_("id", ids_cli).execute()
                    for c in (res_c.data or []):
                        tel_map[c["id"]] = (c.get("telefono") or "").strip() or (c.get("telefono_adicional") or "").strip()
                except Exception:
                    try:
                        res_c = supabase.table("clientes").select("id, telefono").in_("id", ids_cli).execute()
                        for c in (res_c.data or []):
                            tel_map[c["id"]] = (c.get("telefono") or "").strip()
                    except Exception:
                        pass

            for h in (res.data or []):
                if bool(h.get("viaje_cerrado")):
                    continue
                id_hab = h["id"]
                clave_desc = f"seg_{id_hab}"
                notas = str(h.get("notas") or "")
                if VistaAlertas.esta_descartada(clave_desc, notas):
                    continue

                titular = (h.get("titular") or "Cliente").strip()
                hotel_dest = h.get("hotel") or h.get("destino") or "Viaje Individual"
                f_in = Utilidades.str_to_date(h.get("fecha_entrada"))
                f_out = Utilidades.str_to_date(h.get("fecha_salida")) or f_in
                tel = tel_map.get(h.get("id_cliente"), "")

                if f_in and "[CONTACTADO SALIDA]" not in notas.upper():
                    d_sal = (f_in - hoy).days
                    if d_sal >= 0:
                        tarjetas.append({
                            "id_hab": id_hab,
                            "titular": titular,
                            "telefono": tel,
                            "alojamiento_str": hotel_dest,
                            "asesor": h.get("asesor") or "Sin Asignar",
                            "tipo_alerta": "SALIDA",
                            "etiqueta": f"Salida en {d_sal} día(s)" if d_sal > 0 else "¡Sale HOY!",
                            "fecha_evento_str": Utilidades.db_to_str_date(f_in.strftime("%Y-%m-%d")),
                            "dias_diff": d_sal,
                            "mensaje_wa": f"¡Hola {titular}! Te deseamos un excelente viaje a {hotel_dest}.",
                            "prioridad": 1 if d_sal <= 1 else 3,
                            "clave_descarte": clave_desc,
                        })

                if f_out and "[CONTACTADO REGRESO]" not in notas.upper():
                    d_reg = (hoy - f_out).days
                    if d_reg >= 0:
                        tarjetas.append({
                            "id_hab": id_hab,
                            "titular": titular,
                            "telefono": tel,
                            "alojamiento_str": hotel_dest,
                            "asesor": h.get("asesor") or "Sin Asignar",
                            "tipo_alerta": "REGRESO",
                            "etiqueta": f"Regreso hace {d_reg} día(s)" if d_reg > 0 else "Regreso HOY",
                            "fecha_evento_str": Utilidades.db_to_str_date(f_out.strftime("%Y-%m-%d")),
                            "dias_diff": -d_reg,
                            "mensaje_wa": f"¡Hola {titular}! Esperamos que hayas disfrutado de {hotel_dest}.",
                            "prioridad": 2 if d_reg == 0 else 4,
                            "clave_descarte": clave_desc,
                        })
        except Exception as e:
            print(f"Error procesando seguimiento: {e}")
        return tarjetas

    # =========================================================================
    # ACCIONES RÁPIDAS PARA ALARMAS PERSONALIZADAS
    # =========================================================================
    def accion_completar_alarma_personalizada(self, item):
        id_al = item.get("id")
        if not id_al:
            return
        if not mb.askyesno("Completar Alarma", f"¿Marcar '{item.get('titulo')}' como completada?"):
            return

        def _ejecutar():
            try:
                supabase.table("alarmas_personalizadas").update({"completada": True}).eq("id", id_al).execute()
                CacheManager.invalidar_todo_operativo()
                if self.winfo_exists():
                    self.after(0, lambda: self.cargar_datos_inteligente(forzar=True) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error completando alarma personalizada: {e}")

        threading.Thread(target=_ejecutar, daemon=True).start()

    def accion_posponer_alarma_personalizada(self, item, dias: int = 1):
        id_al = item.get("id")
        f_dt = Utilidades.str_to_date(item.get("fecha_objetivo"))
        if not id_al or not f_dt:
            return

        nueva_fecha = (f_dt + timedelta(days=dias)).strftime("%Y-%m-%d")

        def _ejecutar():
            try:
                supabase.table("alarmas_personalizadas").update({"fecha_objetivo": nueva_fecha}).eq("id", id_al).execute()
                CacheManager.invalidar_todo_operativo()
                if self.winfo_exists():
                    self.after(0, lambda: self.cargar_datos_inteligente(forzar=True) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error posponiendo alarma personalizada: {e}")

        threading.Thread(target=_ejecutar, daemon=True).start()

    def accion_whatsapp_alarma_personalizada(self, item):
        tel_limpio = re.sub(r'\D', '', str(item.get("telefono") or ""))
        if len(tel_limpio) < 10:
            mb.showwarning("Teléfono no disponible", "Esta alarma no tiene un teléfono válido registrado.")
            return
        if len(tel_limpio) == 10:
            tel_limpio = f"52{tel_limpio}"

        ref = item.get("referencia") or item.get("titulo") or ""
        msg = f"¡Hola! Te escribimos de OpenTrip en seguimiento a: {ref}."
        url = f"https://wa.me/{tel_limpio}?text={urllib.parse.quote(msg)}"
        try:
            webbrowser.open(url)
        except Exception as e:
            mb.showerror("Error", f"No se pudo abrir WhatsApp: {e}")

    # =========================================================================
    # ACCIONES OPERATIVAS Y MENSAJERÍA
    # =========================================================================
    def accion_descartar_alerta(self, clave_descarte):
        if not mb.askyesno("Descartar Alerta", "¿Deseas ocultar esta alerta para este periodo?"):
            return
        self.guardar_descarte_local(clave_descarte)
        CacheManager.invalidar_todo_operativo()
        self.cargar_datos_inteligente(forzar=True)

    def accion_pagar_operadora(self, id_ref, tipo_res):
        top = self.winfo_toplevel()
        if hasattr(top, 'vista_finanzas') and top.vista_finanzas:
            if tipo_res == 'Grupo':
                top.vista_finanzas.modal_registrar_egreso(id_grupo_predefinido=id_ref)
            else:
                top.vista_finanzas.modal_registrar_egreso(id_hab_predefinida=id_ref)
        elif hasattr(top, 'mostrar_finanzas'):
            top.mostrar_finanzas()

    def accion_ver_estado_cuenta(self, id_habitacion):
        top = self.winfo_toplevel()
        if hasattr(top, 'mostrar_estado_cuenta'):
            top.mostrar_estado_cuenta(id_habitacion)

    def accion_abonar(self, id_habitacion):
        top = self.winfo_toplevel()
        if hasattr(top, 'vista_finanzas') and top.vista_finanzas:
            top.vista_finanzas.modal_registrar_ingreso(id_hab_predefinida=id_habitacion)
        elif hasattr(top, 'mostrar_finanzas'):
            top.mostrar_finanzas()

    def accion_abrir_whatsapp_seguimiento(self, item):
        tel_limpio = re.sub(r'\D', '', str(item.get('telefono') or ''))
        if not tel_limpio or len(tel_limpio) < 10:
            mb.showwarning("Teléfono no disponible", f"El cliente '{item.get('titular')}' no tiene teléfono válido.")
            return
        if len(tel_limpio) == 10:
            tel_limpio = f"52{tel_limpio}"

        url = f"https://wa.me/{tel_limpio}?text={urllib.parse.quote(item.get('mensaje_wa', ''))}"
        try:
            webbrowser.open(url)
        except Exception as e:
            mb.showerror("Error", f"No se pudo abrir WhatsApp: {e}")

    def accion_marcar_contactado(self, item):
        id_hab = item.get('id_hab')
        tipo = item.get('tipo_alerta')
        titular = item.get('titular')
        tag_nota = "[CONTACTADO SALIDA]" if tipo == "SALIDA" else "[CONTACTADO REGRESO]"

        if not mb.askyesno("Confirmar Seguimiento", f"¿Marcar a '{titular}' como contactado ({tipo})?"):
            return

        def _guardar():
            try:
                res = supabase.table("habitaciones").select("notas").eq("id", id_hab).execute()
                notas_act = str(res.data[0].get("notas") or "").strip() if res.data else ""
                nuevas_notas = f"{notas_act} {tag_nota}".strip() if tag_nota not in notas_act else notas_act
                payload = {"notas": nuevas_notas}
                if tipo == "REGRESO":
                    payload["viaje_cerrado"] = True
                try:
                    supabase.table("habitaciones").update(payload).eq("id", id_hab).execute()
                except Exception:
                    payload.pop("viaje_cerrado", None)
                    supabase.table("habitaciones").update(payload).eq("id", id_hab).execute()

                CacheManager.invalidar_todo_operativo()
                if self.winfo_exists():
                    self.after(0, lambda: self.cargar_datos_inteligente(forzar=True) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Error guardando seguimiento: {e}")

        threading.Thread(target=_guardar, daemon=True).start()

    # =========================================================================
    # EXPORTACIÓN TXT Y GESTIÓN DE DESCARTES
    # =========================================================================
    def exportar_alertas_txt(self):
        import subprocess
        cobros = self.alertas_cobros_filtradas
        pagos = self.alertas_pagos_filtradas if SessionManager.es_admin() else []
        seguimiento = self.alertas_seguimiento_filtradas
        personalizadas = self.alertas_personalizadas_filtradas

        if not cobros and not pagos and not seguimiento and not personalizadas:
            mb.showwarning("Aviso", "No hay alertas visibles con los filtros activos.")
            return

        txt = "=====================================================================\n"
        txt += "             OPENTRIP - REPORTE DE ALERTAS Y COBRANZA                \n"
        txt += "=====================================================================\n"
        txt += f"Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}  |  Asesor: {self.filtro_asesor}\n\n"

        if pagos:
            txt += "=== PAGOS A OPERADORAS PENDIENTES ===\n"
            for p in pagos:
                txt += f"• {p['referencia']} ({p['hotel']}) | Adeudo: ${p['tarifa']:,.2f} | Vence: {Utilidades.db_to_str_date(p['fecha_pago_db'])}\n"
            txt += "\n"

        if cobros:
            txt += "=== COBROS A CLIENTES PRIORITARIOS ===\n"
            for c in cobros:
                venc = Utilidades.db_to_str_date(c['due_date'].strftime("%Y-%m-%d")) if c.get('due_date') else "Pendiente"
                txt += f"• {c['titular']} ({c['hotel']}) | Saldo: ${c['saldo']:,.2f} | Vence: {venc}\n"
            txt += "\n"

        if seguimiento:
            txt += "=== SEGUIMIENTO AL CLIENTE ===\n"
            for s in seguimiento:
                txt += f"• {s['titular']} | {s['alojamiento_str']} | {s['etiqueta']} ({s['fecha_evento_str']})\n"
            txt += "\n"

        if personalizadas:
            txt += "=== ALARMAS PERSONALIZADAS ===\n"
            for ap in personalizadas:
                f_str = Utilidades.db_to_str_date(str(ap.get("fecha_objetivo") or ""))
                turno = ap.get("hora_turno") or "Todo el día"
                ref = f" | Ref: {ap['referencia']}" if ap.get("referencia") else ""
                m_val = float(ap.get("monto") or 0.0)
                m_str = f" | Monto: ${m_val:,.2f}" if (ap.get("tipo") in ("Pago", "Cobro") and m_val > 0) else ""
                txt += f"• [{ap.get('tipo')}] {ap.get('titulo')} | Fecha: {f_str} ({turno}){m_str}{ref} | Asesor: {ap.get('asesor')}\n"

        try:
            salida_dir = os.path.join(os.path.expanduser("~"), "Downloads")
            os.makedirs(salida_dir, exist_ok=True)
            ruta = os.path.join(salida_dir, f"Alertas_OpenTrip_{datetime.now().strftime('%Y%m%d_%H%M')}.txt")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(txt)
            if os.name == "nt":
                os.startfile(ruta)
            else:
                subprocess.call(["open" if "darwin" in os.uname().sysname.lower() else "xdg-open", ruta])
            mb.showinfo("Exportado", f"Reporte exportado exitosamente en:\n{ruta}")
        except Exception as e:
            mb.showerror("Error", f"No se pudo guardar el archivo: {e}")

    @classmethod
    def _obtener_ruta_descartes(cls):
        return Utilidades.ruta_datos_persistentes(cls.ARCHIVO_DESCARTES)

    @classmethod
    def cargar_descartes_locales(cls):
        ruta = cls._obtener_ruta_descartes()
        if os.path.exists(ruta):
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    @classmethod
    def guardar_descarte_local(cls, clave):
        ruta = cls._obtener_ruta_descartes()
        descartes = cls.cargar_descartes_locales()
        descartes[clave] = datetime.now().strftime("%Y-%m-%d")
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(descartes, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error guardando descarte: {e}")

    @classmethod
    def esta_descartada(cls, clave, notas=""):
        if f"[ALERTA_DESCARTADA:{clave}]" in str(notas):
            return True
        descartes = cls.cargar_descartes_locales()
        if clave in descartes:
            try:
                dt = datetime.strptime(descartes[clave], "%Y-%m-%d").date()
                if (datetime.now().date() - dt).days <= 30:
                    return True
            except Exception:
                return True
        return False

    @staticmethod
    def consultar_conteo_urgentes_global():
        count = 0
        try:
            inst = VistaAlertas.__new__(VistaAlertas)

            if SessionManager.es_admin():
                pagos = inst._procesar_pagos_masivo()
                count += len([p for p in pagos if p.get('days_left', 99) <= 7])

            cobros = inst._procesar_cobros_masivo()
            for c in cobros:
                if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                    if (c.get('asesor') or '').strip().lower() != SessionManager.nombre_asesor.strip().lower():
                        continue
                if c.get('es_vencido') or c.get('dias_cuota_diff', 99) <= 7:
                    count += 1

            seguimientos = VistaAlertas.obtener_seguimiento_masivo_db()
            for s in seguimientos:
                if SessionManager.es_asesor() and SessionManager.nombre_asesor:
                    if (s.get('asesor') or '').strip().lower() != SessionManager.nombre_asesor.strip().lower():
                        continue
                if s.get('dias_diff', 99) in (0, 1, -1):
                    count += 1

            personalizadas = VistaAlertas._procesar_alarmas_personalizadas()
            for ap in personalizadas:
                if ap.get('dias_restantes', 99) <= 7:
                    count += 1
        except Exception as e:
            print(f"Error calculando conteo de alertas: {e}")
        return count

    def obtener_conteo_urgentes(self):
        return VistaAlertas.consultar_conteo_urgentes_global()


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaAlertas OpenTrip")
    root.geometry("1366x768")
    vista = VistaAlertas(root)
    vista.pack(fill="both", expand=True)
    root.mainloop()