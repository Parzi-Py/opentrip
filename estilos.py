# estilos.py
import sys
import ctypes
import tkinter.font as tkfont
import customtkinter as ctk
from PIL import Image, ImageDraw


# ==========================================
# PARCHE GLOBAL ANTI-SMEAR EN SCROLL (WINDOWS)
# ==========================================
def _parchear_scroll_sin_fantasmas():
    """
    Evita el efecto de texto/widgets duplicados (smearing/ghosting) al hacer scroll
    en CTkScrollableFrame sobre Windows forzando repintado síncrono sin parpadeo.
    """
    if getattr(ctk.CTkScrollableFrame, "_opentrip_scroll_parcheado", False):
        return

    _orig_init = ctk.CTkScrollableFrame.__init__

    def _refrescar_canvas_scroll(canvas):
        try:
            if not canvas.winfo_exists():
                return
            canvas.update_idletasks()
            if sys.platform.startswith("win"):
                hwnd = canvas.winfo_id()
                if hwnd:
                    # RDW_INVALIDATE (0x0001) | RDW_ERASE (0x0004) | RDW_ALLCHILDREN (0x0080) | RDW_UPDATENOW (0x0100)
                    ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)
        except Exception:
            pass

    def _nuevo_init(self, *args, **kwargs):
        _orig_init(self, *args, **kwargs)
        try:
            canvas = self._parent_canvas
            orig_yview = canvas.yview
            orig_xview = canvas.xview

            def _yview_limpio(*yargs):
                res = orig_yview(*yargs)
                if yargs:
                    _refrescar_canvas_scroll(canvas)
                return res

            def _xview_limpio(*xargs):
                res = orig_xview(*xargs)
                if xargs:
                    _refrescar_canvas_scroll(canvas)
                return res

            canvas.yview = _yview_limpio
            canvas.xview = _xview_limpio

            if self._orientation == "vertical":
                self._scrollbar.configure(command=_yview_limpio)
            elif self._orientation == "horizontal":
                self._scrollbar.configure(command=_xview_limpio)
        except Exception:
            pass

    ctk.CTkScrollableFrame.__init__ = _nuevo_init
    ctk.CTkScrollableFrame._opentrip_scroll_parcheado = True


_parchear_scroll_sin_fantasmas()

# ==========================================
# PALETA DE COLORES ERGONÓMICA (OpenTrip Dark UI - Verde & Amarillo)
# ==========================================
COLORES = {
    # Barra Lateral Flotante (Sidebar Drawer)
    "sidebar_bg": "#0D1712",
    "sidebar_activo": "#059669",
    "sidebar_hover": "#15251D",
    "sidebar_footer": "#060B08",
    "sidebar_borde": "#1B3126",

    # Panel Principal y Superficies
    "topbar_bg": "#0B130F",
    "main_bg": "#080E0B",
    "card_bg": "#101C16",
    "card_border": "#1E3529",
    "header_tabla_bg": "#13241C",
    "fila_hover": "#192F24",
    "input_bg": "#09110D",
    "input_border": "#234232",

    # Textos y Jerarquía Visual
    "texto_blanco": "#F0FDF4",
    "texto_gris": "#A7C4B5",
    "texto_muted": "#6B8E7B",

    # Acentos y Estados Operativos (Amarillos & Verdes complementarios)
    "alerta_mostaza": "#EAB308",
    "flecha_amarilla": "#FACC15",
    "exito_verde": "#22C55E",
    "badge_verde_bg": "#064E3B",
    "danger_bg": "#991B1B",
    "danger_hover": "#B91C1C",

    # Botones y Controles
    "btn_nuevo_bg": "#16A34A",
    "btn_nuevo_hover": "#15803D",
    "btn_amarillo_bg": "#CA8A04",
    "btn_amarillo_hover": "#EAB308",
    "btn_refresh_bg": "#182B21",
    "btn_refresh_hover": "#233E30",
    "btn_outline_borde": "#284737",
    "btn_outline_hover": "#16271E",

    # Botones de Acción en Tablas
    "pill_verde_bg": "#065F46",
    "pill_verde_hover": "#047857",
}


# ==========================================
# GESTOR DE TIPOGRAFÍAS CON CACHÉ Y FALLBACK NATIVO
# ==========================================
class GestorFuentes:
    _inicializado = False
    _familia_titulos = "Segoe UI"
    _familia_textos = "Segoe UI"
    _cache_fuentes: dict[tuple[str, int, str], ctk.CTkFont] = {}

    @classmethod
    def inicializar(cls):
        """Detecta si Hanken Grotesk/Roboto y Fredoka están instaladas; si no, aplica fallback nativo."""
        if cls._inicializado:
            return
        try:
            familias_instaladas = {f.lower(): f for f in tkfont.families()}

            if "hanken grotesk" in familias_instaladas:
                cls._familia_titulos = familias_instaladas["hanken grotesk"]
            elif "roboto" in familias_instaladas:
                cls._familia_titulos = familias_instaladas["roboto"]
            elif "segoe ui" in familias_instaladas:
                cls._familia_titulos = familias_instaladas["segoe ui"]
            else:
                cls._familia_titulos = "Helvetica"

            if "fredoka" in familias_instaladas:
                cls._familia_textos = familias_instaladas["fredoka"]
            elif "segoe ui" in familias_instaladas:
                cls._familia_textos = familias_instaladas["segoe ui"]
            else:
                cls._familia_textos = "Helvetica"

            cls._inicializado = True
        except Exception:
            cls._familia_titulos = "Helvetica"
            cls._familia_textos = "Helvetica"

    @classmethod
    def _obtener_fuente(cls, familia: str, size: int, weight: str) -> ctk.CTkFont:
        clave = (familia, int(size), str(weight))
        fuente = cls._cache_fuentes.get(clave)
        if fuente is None:
            fuente = ctk.CTkFont(family=familia, size=int(size), weight=weight)
            cls._cache_fuentes[clave] = fuente
        return fuente

    @classmethod
    def fuente_titulo(cls, size=14, weight="bold"):
        cls.inicializar()
        return cls._obtener_fuente(cls._familia_titulos, size, weight)

    @classmethod
    def fuente_texto(cls, size=14, weight="normal"):
        cls.inicializar()
        return cls._obtener_fuente(cls._familia_textos, size, weight)


# ==========================================
# GENERADOR DE ICONOS VECTORIALES CON CACHÉ EN MEMORIA
# ==========================================
class IconosUI:
    """Dibuja y cachea iconos vectoriales (4x supersampling) sin requerir PNGs externos."""

    _cache_iconos: dict[tuple[str, int, str], ctk.CTkImage] = {}

    @classmethod
    def _obtener_o_crear(cls, nombre_icono: str, size: int, color: str, builder_fn) -> ctk.CTkImage:
        import tkinter as tk
        root_id = id(tk._default_root) if tk._default_root is not None else 0
        clave = (root_id, nombre_icono, int(size), str(color))
        icono = cls._cache_iconos.get(clave)
        if icono is None:
            icono = builder_fn(int(size), color)
            cls._cache_iconos[clave] = icono
        return icono

    @classmethod
    def lupa(cls, size=18, color="#94A3B8"):
        def _build(sz, col):
            escala = 4
            s = sz * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = 2 * escala
            draw.ellipse([2 * escala, 2 * escala, 11 * escala, 11 * escala], outline=col, width=w)
            draw.line([9.5 * escala, 9.5 * escala, 15.5 * escala, 15.5 * escala], fill=col, width=w + 2)
            img = img.resize((sz, sz), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(sz, sz))

        return cls._obtener_o_crear("lupa", size, color, _build)

    @classmethod
    def filtro(cls, size=18, color="#94A3B8"):
        def _build(sz, col):
            escala = 4
            s = sz * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = int(1.8 * escala)
            puntos = [
                (2 * escala, 3 * escala), (18 * escala, 3 * escala),
                (11.5 * escala, 10.5 * escala), (11.5 * escala, 17 * escala),
                (8.5 * escala, 15.5 * escala), (8.5 * escala, 10.5 * escala),
            ]
            draw.polygon(puntos, outline=col, width=w)
            img = img.resize((sz, sz), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(sz, sz))

        return cls._obtener_o_crear("filtro", size, color, _build)

    @classmethod
    def refrescar(cls, size=18, color="#94A3B8"):
        def _build(sz, col):
            escala = 4
            s = sz * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            w = 2 * escala
            bbox = [3 * escala, 3 * escala, (sz - 3) * escala, (sz - 3) * escala]
            draw.arc(bbox, start=25, end=165, fill=col, width=w)
            draw.arc(bbox, start=205, end=345, fill=col, width=w)
            draw.polygon([(3 * escala, 8 * escala), (1 * escala, 13 * escala), (6.5 * escala, 12 * escala)], fill=col)
            draw.polygon(
                [
                    ((sz - 3) * escala, (sz - 8) * escala),
                    ((sz - 1) * escala, (sz - 13) * escala),
                    ((sz - 6.5) * escala, (sz - 12) * escala),
                ],
                fill=col,
            )
            img = img.resize((sz, sz), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(sz, sz))

        return cls._obtener_o_crear("refrescar", size, color, _build)

    @classmethod
    def hamburguesa(cls, size=22, color="#F8FAFC"):
        def _build(sz, col):
            escala = 4
            s = sz * escala
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            h_barra = int(2.5 * escala)
            for y_pos in [4.5, 11, 17.5]:
                y0 = int(y_pos * escala)
                draw.rounded_rectangle([3 * escala, y0, (sz - 3) * escala, y0 + h_barra], radius=escala, fill=col)
            img = img.resize((sz, sz), Image.Resampling.LANCZOS)
            return ctk.CTkImage(light_image=img, dark_image=img, size=(sz, sz))

        return cls._obtener_o_crear("hamburguesa", size, color, _build)


# ==========================================
# MOTOR DE TEMA AUTOMÁTICO ADAPTATIVO (UNA SOLA PASADA)
# ==========================================
def aplicar_tema_jaratrip(raiz_vista):
    """
    Aplica la paleta de modo oscuro ergonómico en una sola pasada,
    marcando los widgets procesados para no repetir trabajo en re-navegaciones.
    """
    if raiz_vista is None:
        return

    try:
        if isinstance(raiz_vista, ctk.CTkFrame) and not getattr(raiz_vista, "_jaratrip_estilizado", False):
            raiz_vista.configure(fg_color=COLORES["main_bg"], corner_radius=0)
            raiz_vista._jaratrip_estilizado = True
    except Exception:
        pass

    def _estilizar_nodo(widget, nivel=0):
        for hijo in widget.winfo_children():
            ya_estilizado = getattr(hijo, "_jaratrip_estilizado", False)
            if not ya_estilizado:
                try:
                    # A) CONTENEDORES Y TABLAS
                    if isinstance(hijo, ctk.CTkScrollableFrame):
                        hijo.configure(
                            fg_color=COLORES["main_bg"],
                            scrollbar_button_color="#1E3529",
                            scrollbar_button_hover_color="#284737",
                        )
                    elif isinstance(hijo, ctk.CTkFrame) and not isinstance(
                        hijo, (ctk.CTkButton, ctk.CTkEntry, ctk.CTkOptionMenu)
                    ):
                        fg_actual = str(hijo.cget("fg_color")).lower()
                        if fg_actual != "transparent":
                            if nivel == 0 and hijo.winfo_y() < 35 and hijo.winfo_reqheight() < 120:
                                hijo.configure(fg_color=COLORES["topbar_bg"], corner_radius=0)
                            elif any(c in fg_actual for c in ("#4a4a4a", "gray20", "gray25", "#333333", "#161f30")):
                                hijo.configure(fg_color=COLORES["header_tabla_bg"])
                            else:
                                hijo.configure(
                                    fg_color=COLORES["card_bg"],
                                    border_width=1,
                                    border_color=COLORES["card_border"],
                                    corner_radius=8,
                                )

                    # B) TEXTOS Y ENCABEZADOS
                    elif isinstance(hijo, ctk.CTkLabel):
                        font_obj = hijo.cget("font")
                        tamano = 14
                        es_bold = False

                        if isinstance(font_obj, ctk.CTkFont):
                            tamano = int(font_obj.cget("size"))
                            es_bold = font_obj.cget("weight") == "bold"
                        elif isinstance(font_obj, tuple) and len(font_obj) >= 2:
                            tamano = int(font_obj[1])
                            es_bold = "bold" in str(font_obj).lower()

                        if abs(tamano) >= 18 or es_bold:
                            hijo.configure(
                                font=GestorFuentes.fuente_titulo(size=max(13, abs(tamano)), weight="bold"),
                                text_color=COLORES["texto_blanco"],
                            )
                        else:
                            hijo.configure(
                                font=GestorFuentes.fuente_texto(size=max(12, abs(tamano)), weight="normal")
                            )

                    # C) BOTONES
                    elif isinstance(hijo, ctk.CTkButton):
                        txt_btn = str(hijo.cget("text") or "").strip()
                        txt_low = txt_btn.lower()
                        hijo.configure(font=GestorFuentes.fuente_titulo(size=13, weight="bold"))

                        if txt_btn in ("🔄", "↻", "⟳") or "refrescar" in txt_low or "actualizar" in txt_low:
                            icono_ref = IconosUI.refrescar(size=16, color=COLORES["texto_blanco"])
                            hijo._icono_ref_keep = icono_ref
                            hijo.configure(
                                text="" if len(txt_btn) <= 2 else txt_btn,
                                image=icono_ref,
                                fg_color=COLORES["btn_refresh_bg"],
                                hover_color=COLORES["btn_refresh_hover"],
                                corner_radius=6,
                            )
                        elif "buscar" in txt_low or txt_btn == "🔍":
                            icono_lup = IconosUI.lupa(size=15, color=COLORES["texto_blanco"])
                            hijo._icono_lup_keep = icono_lup
                            hijo.configure(
                                image=icono_lup,
                                fg_color=COLORES["input_bg"],
                                hover_color=COLORES["btn_outline_hover"],
                                border_width=1,
                                border_color=COLORES["btn_outline_borde"],
                                corner_radius=8,
                            )
                        elif "filtr" in txt_low:
                            icono_fil = IconosUI.filtro(size=16, color=COLORES["texto_blanco"])
                            hijo._icono_fil_keep = icono_fil
                            hijo.configure(
                                image=icono_fil,
                                fg_color=COLORES["input_bg"],
                                hover_color=COLORES["btn_outline_hover"],
                                border_width=1,
                                border_color=COLORES["btn_outline_borde"],
                                corner_radius=8,
                            )
                        elif any(p in txt_low for p in ("eliminar", "borrar", "cancelar", "baja", "✕", "✖")):
                            hijo.configure(
                                fg_color=COLORES["danger_bg"],
                                hover_color=COLORES["danger_hover"],
                                text_color=COLORES["texto_blanco"],
                                corner_radius=6,
                            )
                        elif any(
                            p in txt_low
                            for p in ("→", "->", "ver", "abrir", "pagos", "recibo", "guardar", "confirmar", "abonar")
                        ):
                            hijo.configure(
                                fg_color=COLORES["pill_verde_bg"],
                                hover_color=COLORES["pill_verde_hover"],
                                text_color=COLORES["flecha_amarilla"] if txt_btn in ("→", "->") else COLORES["texto_blanco"],
                                corner_radius=8,
                            )
                        elif any(p in txt_low for p in ("volver", "regresar", "←", "anterior")):
                            hijo.configure(
                                fg_color="transparent",
                                hover_color=COLORES["btn_outline_hover"],
                                border_width=1,
                                border_color=COLORES["btn_outline_borde"],
                                text_color=COLORES["texto_gris"],
                                corner_radius=8,
                            )
                        elif str(hijo.cget("fg_color")).lower() != "transparent":
                            hijo.configure(
                                fg_color=COLORES["btn_nuevo_bg"],
                                hover_color=COLORES["btn_nuevo_hover"],
                                text_color=COLORES["texto_blanco"],
                                corner_radius=6,
                            )

                    # D) ENTRADAS DE TEXTO
                    elif isinstance(hijo, ctk.CTkEntry):
                        hijo.configure(
                            fg_color=COLORES["input_bg"],
                            border_color=COLORES["input_border"],
                            border_width=1,
                            text_color=COLORES["texto_blanco"],
                            font=GestorFuentes.fuente_texto(size=13, weight="normal"),
                            corner_radius=6,
                        )

                    # E) SELECTORES Y COMBOBOX
                    elif isinstance(hijo, ctk.CTkOptionMenu):
                        hijo.configure(
                            fg_color=COLORES["input_bg"],
                            button_color=COLORES["btn_nuevo_bg"],
                            button_hover_color=COLORES["btn_nuevo_hover"],
                            text_color=COLORES["texto_blanco"],
                            font=GestorFuentes.fuente_texto(size=13),
                            corner_radius=6,
                        )
                    elif isinstance(hijo, ctk.CTkComboBox):
                        hijo.configure(
                            fg_color=COLORES["input_bg"],
                            border_color=COLORES["input_border"],
                            button_color=COLORES["btn_nuevo_bg"],
                            button_hover_color=COLORES["btn_nuevo_hover"],
                            text_color=COLORES["texto_blanco"],
                            font=GestorFuentes.fuente_texto(size=13),
                            corner_radius=6,
                        )

                    # F) PESTAÑAS Y SEGMENTOS
                    elif isinstance(hijo, ctk.CTkTabview):
                        hijo.configure(
                            fg_color=COLORES["main_bg"],
                            segmented_button_fg_color=COLORES["topbar_bg"],
                            segmented_button_selected_color=COLORES["sidebar_activo"],
                            segmented_button_selected_hover_color=COLORES["btn_nuevo_hover"],
                            segmented_button_unselected_color=COLORES["header_tabla_bg"],
                            text_color=COLORES["texto_blanco"],
                        )
                    elif isinstance(hijo, ctk.CTkSegmentedButton):
                        hijo.configure(
                            fg_color=COLORES["topbar_bg"],
                            selected_color=COLORES["sidebar_activo"],
                            selected_hover_color=COLORES["btn_nuevo_hover"],
                            unselected_color=COLORES["header_tabla_bg"],
                            text_color=COLORES["texto_blanco"],
                            font=GestorFuentes.fuente_titulo(size=13, weight="bold"),
                        )

                    # G) CAJAS DE TEXTO MULTILÍNEA
                    elif isinstance(hijo, ctk.CTkTextbox):
                        hijo.configure(
                            fg_color=COLORES["input_bg"],
                            text_color=COLORES["texto_blanco"],
                            font=GestorFuentes.fuente_texto(size=13),
                        )

                    hijo._jaratrip_estilizado = True
                except Exception:
                    pass

            if hijo.winfo_children():
                _estilizar_nodo(hijo, nivel + 1)

    _estilizar_nodo(raiz_vista, nivel=0)