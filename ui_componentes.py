# ui_componentes.py
import customtkinter as ctk
from base_datos import supabase

class GoogleAutocompleteEntry(ctk.CTkEntry):
    """Componente autocompletable genérico para clientes, grupos y operadoras."""
    def __init__(self, master, on_select_callback=None, tabla="clientes", cols="nombre, telefono, correo", **kwargs):
        super().__init__(master, **kwargs)
        self.on_select_callback = on_select_callback
        self.tabla = tabla
        self.cols = cols
        self.dropdown = None
        self.ignorar_busqueda = False
        
        self.bind("<KeyRelease>", self.on_keyrelease)
        self.bind("<FocusOut>", self.on_focusout)
        self._debounce_timer = None

    def insertar_silencioso(self, texto):
        """Inserta texto sin disparar el menú desplegable (útil para ventanas de edición)"""
        self.ignorar_busqueda = True
        self.delete(0, "end")
        self.insert(0, str(texto))
        self.after(500, self.desbloquear_busqueda)

    def on_keyrelease(self, event):
        if getattr(self, 'ignorar_busqueda', False): return
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Shift_L", "Shift_R"): return
        
        if self._debounce_timer:
            self.after_cancel(self._debounce_timer)
        self._debounce_timer = self.after(400, self._ejecutar_busqueda)

    def _ejecutar_busqueda(self):
        term = self.get().strip()
        if len(term) < 2:
            self.hide_dropdown()
            return
            
        try:
            columnas = [c.strip() for c in self.cols.split(",")]
            query = supabase.table(self.tabla).select(self.cols)
            or_conds = ",".join([f"{c}.ilike.%{term}%" for c in columnas])
            res = query.or_(or_conds).limit(6).execute()
            
            if res.data:
                listado_tuplas = [tuple(row.values()) for row in res.data]
                self.show_dropdown(listado_tuplas)
            else:
                self.hide_dropdown()
        except Exception as e:
            print(f"Error autocompletado: {e}")
            self.hide_dropdown()

    def show_dropdown(self, resultados):
        try:
            top_win = self.winfo_toplevel()
            x = self.winfo_rootx()
            y = self.winfo_rooty() + self.winfo_height()
            width = self.winfo_width()
            
            if self.dropdown is None or not self.dropdown.winfo_exists():
                self.dropdown = ctk.CTkToplevel(top_win)
                self.dropdown.wm_overrideredirect(True)
                self.dropdown.attributes("-topmost", True)
                self.dropdown.configure(fg_color="#2b2b2b")
            else:
                for widget in self.dropdown.winfo_children():
                    widget.destroy()
                    
            self.dropdown.geometry(f"{width}x{len(resultados) * 35}+{x}+{y}")
            self.dropdown.deiconify()
            self.dropdown.lift()
            
            for cli in resultados:
                texto_visible = " | ".join([str(val) for val in cli if val])
                btn = ctk.CTkButton(
                    self.dropdown, text=texto_visible, anchor="w", 
                    fg_color="#2b2b2b", hover_color="#3a3a3a", text_color="white", corner_radius=0, 
                    command=lambda c=cli: self.select_item(c)
                )
                btn.pack(fill="x", pady=1)
        except Exception:
            pass

    def select_item(self, item):
        self.ignorar_busqueda = True
        self.delete(0, "end")
        self.insert(0, str(item[0]))
        self.hide_dropdown()
        if self.on_select_callback: 
            self.on_select_callback(item)
        self.after(500, self.desbloquear_busqueda)
        
    def desbloquear_busqueda(self):
        self.ignorar_busqueda = False

    def on_focusout(self, event):
        try:
            focus_actual = self.winfo_toplevel().focus_get()
            if focus_actual and self.dropdown and str(focus_actual).startswith(str(self.dropdown)):
                return
        except Exception:
            pass
        self.after(250, self.hide_dropdown)

    def hide_dropdown(self, event=None):
        if self.dropdown and self.dropdown.winfo_exists():
            try: self.dropdown.destroy()
            except: pass


class ReservaAutocompleteEntry(GoogleAutocompleteEntry):
    """Componente derivado para buscar reservas específicas en Finanzas."""
    def __init__(self, master, on_select_callback=None, tipo_busqueda="Ingreso", **kwargs):
        super().__init__(master, on_select_callback=on_select_callback, **kwargs)
        self.tipo_busqueda = tipo_busqueda

    def _ejecutar_busqueda(self):
        term = self.get().strip()
        if len(term) < 1:
            self.hide_dropdown()
            return
            
        try:
            if self.tipo_busqueda == "Ingreso":
                res = supabase.table("habitaciones").select("id, titular, saldo_pendiente, id_grupo, grupos(nombre_grupo), destino").or_(f"titular.ilike.%{term}%,folio.ilike.%{term}%").limit(6).execute()
                resultados_raw = res.data if res.data else []
                resultados = []
                for h in resultados_raw:
                    g = h.get('grupos') or {}
                    nom_grupo = g.get('nombre_grupo') or h.get('destino') or 'N/A'
                    resultados.append((h['id'], f"{h.get('titular')} | {nom_grupo} | Saldo: ${h.get('saldo_pendiente', 0.0):,.2f}"))
            else:
                res = supabase.table("habitaciones").select("id, titular, operadora, saldo_pendiente, monto_abonado, costo_habitacion, folio, id_grupo").or_(f"titular.ilike.%{term}%,operadora.ilike.%{term}%,folio.ilike.%{term}%").limit(6).execute()
                resultados_raw = res.data if res.data else []
                resultados = []
                for h in resultados_raw:
                    costo = (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0)) if (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0)) > 0 else h.get('costo_habitacion', 0.0)
                    resultados.append((h['id'], f"{h.get('titular')} | Ope: {h.get('operadora')} | Costo: ${costo:,.2f}"))
                    
            if resultados: self.show_dropdown(resultados)
            else: self.hide_dropdown()
        except Exception as e:
            print(f"Error autocompletado finanzas: {e}")
            self.hide_dropdown()


class UIFactory:
    """Fábrica centralizada para construir inputs y elementos de formularios sin código repetitivo."""
    
    @staticmethod
    def construir_campo(padre, label_txt, fila, col, tipo="texto", ancho=200, placeholder="", val_inicial="", validacion=None, opciones=None, state="normal", columnspan=1):
        ctk.CTkLabel(padre, text=label_txt, anchor="w").grid(row=fila, column=col, sticky="w", padx=5)
        
        if tipo == "texto":
            widget = ctk.CTkEntry(padre, width=ancho, placeholder_text=placeholder)
            if validacion: 
                widget.configure(validate="key", validatecommand=validacion)
            if val_inicial not in ("", None): 
                widget.insert(0, str(val_inicial))
            if state != "normal": 
                widget.configure(state=state)
            widget.grid(row=fila+1, column=col, columnspan=columnspan, sticky="ew", padx=5)
            return widget
            
        elif tipo == "combo":
            opciones = opciones or ["N/A"]
            widget = ctk.CTkOptionMenu(padre, values=opciones, width=ancho)
            if val_inicial and val_inicial in opciones: 
                widget.set(val_inicial)
            elif opciones:
                widget.set(opciones[0])
            widget.grid(row=fila+1, column=col, columnspan=columnspan, sticky="ew", padx=5)
            return widget
            
        elif tipo == "texto_largo":
            widget = ctk.CTkTextbox(padre, height=ancho)
            if val_inicial: 
                widget.insert("1.0", str(val_inicial))
            widget.grid(row=fila+1, column=col, columnspan=columnspan, sticky="ew", padx=5)
            return widget

    @staticmethod
    def construir_fila_acomp(padre, val_nombre="", val_tel="", val_edad=None, es_menor=False, validacion_num=None, comando_eliminar=None):
        fila = ctk.CTkFrame(padre, fg_color="transparent")
        fila.pack(fill="x", pady=2)
        
        ent_nom = ctk.CTkEntry(fila, width=250 if not es_menor else 230, placeholder_text="Nombre completo")
        ent_nom.pack(side="left", pady=5, padx=(0, 5))
        if val_nombre: ent_nom.insert(0, val_nombre)
        
        if es_menor:
            ent_sec = ctk.CTkEntry(fila, width=120, placeholder_text="Edad", validate="key", validatecommand=validacion_num)
            if val_edad is not None: ent_sec.insert(0, str(val_edad))
        else:
            ent_sec = ctk.CTkEntry(fila, width=150, placeholder_text="Teléfono (Opcional)", validate="key", validatecommand=validacion_num)
            if val_tel: ent_sec.insert(0, val_tel)
            
        ent_sec.pack(side="left", pady=5)
        
        diccionario_ref = {"frame": fila, "nombre" if es_menor else "ent_nom": ent_nom, "edad" if es_menor else "ent_tel": ent_sec}
        
        btn_del = ctk.CTkButton(fila, text="X", width=30, fg_color="#c0392b", hover_color="#922b21", command=lambda: comando_eliminar(diccionario_ref))
        btn_del.pack(side="left", padx=5)
        
        return diccionario_ref


class BDHelper:
    """Envoltorio estándar para operaciones transaccionales seguras en Supabase."""
    
    @staticmethod
    def guardar_registro(tabla, payload, id_registro=None):
        try:
            if id_registro:
                return supabase.table(tabla).update(payload).eq("id", id_registro).execute()
            return supabase.table(tabla).insert(payload).execute()
        except Exception as e:
            print(f"Error crítico en BDHelper ({tabla}): {e}")
            return None