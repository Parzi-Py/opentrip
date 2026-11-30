# vistas/vista_reportes.py
import time
import threading
import customtkinter as ctk
import pandas as pd
from tkinter import ttk, filedialog, messagebox as mb
from datetime import datetime
from openpyxl.utils import get_column_letter
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from utilidades import Utilidades
from ui_componentes import GoogleAutocompleteEntry
from base_datos import supabase
from auth_manager import SessionManager
from estilos import COLORES, GestorFuentes


class VistaReportes(ctk.CTkFrame):

    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.current_data = []
        self.current_headers = []
        self.lista_asesores_cache = []

        # Guardias de idempotencia y secuencia de navegación
        self._cargando = False
        self._ultima_carga_ts = 0.0
        self._nav_seq_esperado = None

        self.barra_herramientas = ctk.CTkFrame(self, fg_color="transparent")
        self.barra_herramientas.pack(fill="x", padx=20, pady=(20, 10))

        titulo_rep = (
            "Inteligencia de Negocios y Reportes"
            if SessionManager.es_admin()
            else f"Reportes de Ventas y Cobranza — {SessionManager.nombre_asesor}"
        )
        ctk.CTkLabel(
            self.barra_herramientas,
            text=titulo_rep,
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(side="left", padx=(125, 0))

        self.btn_excel = ctk.CTkButton(
            self.barra_herramientas,
            text="Descargar Mis Reportes (Excel)" if SessionManager.es_asesor() else "Descargar Excel Completo",
            fg_color="#27ae60",
            hover_color="#219150",
            font=ctk.CTkFont(weight="bold"),
            command=self.exportar_excel,
        )
        self.btn_excel.pack(side="right", padx=10)

        self.frame_filtros = ctk.CTkFrame(self, fg_color="#182B21", corner_radius=10)
        self.frame_filtros.pack(fill="x", padx=20, pady=(0, 15), ipadx=10, ipady=10)

        # Fila 1 de Filtros
        f1 = ctk.CTkFrame(self.frame_filtros, fg_color="transparent")
        f1.pack(fill="x", pady=5)

        ctk.CTkLabel(f1, text="1. Reporte a generar:", font=ctk.CTkFont(weight="bold"), text_color="#7DD3FC").pack(side="left", padx=(5, 5))

        if SessionManager.es_admin():
            opciones_reporte = [
                "1. Grupos Completos",
                "1b. Rooming por Grupo",
                "2. Reservas Individuales",
                "4. Flujo de Caja Histórico (Solo Ingresos/Egresos)",
                "5. Cuentas por Cobrar (Deuda de Clientes)",
                "6. Cuentas por Pagar (Deuda a Proveedores)",
                "7. Top Referidores (Monedero y Ventas)",
            ]
        else:
            opciones_reporte = [
                "1. Grupos Completos",
                "1b. Rooming por Grupo",
                "2. Reservas Individuales",
                "4. Flujo de Caja (Mis Cobros)",
                "5. Cuentas por Cobrar (Mis Clientes)",
            ]

        self.combo_tipo = ctk.CTkOptionMenu(
            f1,
            values=opciones_reporte,
            width=320,
            command=lambda e: self.generar_reporte(forzar=True),
        )
        self.combo_tipo.pack(side="left", padx=5)

        ctk.CTkLabel(f1, text="Asesor:", font=ctk.CTkFont(weight="bold"), text_color="#7DD3FC").pack(side="left", padx=(10, 2))
        self.combo_asesor = ctk.CTkOptionMenu(
            f1,
            values=[SessionManager.nombre_asesor] if SessionManager.es_asesor() else ["Todos"],
            width=140,
            command=lambda e: self.generar_reporte(forzar=True),
        )
        self.combo_asesor.pack(side="left", padx=2)

        if SessionManager.es_asesor():
            self.combo_asesor.set(SessionManager.nombre_asesor)
            self.combo_asesor.configure(state="disabled")
        else:
            self._cargar_asesores_en_combo()

        ctk.CTkLabel(f1, text="2. Rango Fechas:", font=ctk.CTkFont(weight="bold"), text_color="#7DD3FC").pack(side="left", padx=(15, 2))
        self.ent_desde = ctk.CTkEntry(f1, width=110, placeholder_text="Desde (DD/MM/YYYY)")
        self.ent_desde.pack(side="left", padx=2)
        self.ent_hasta = ctk.CTkEntry(f1, width=110, placeholder_text="Hasta (DD/MM/YYYY)")
        self.ent_hasta.pack(side="left", padx=2)

        # Fila 2 de Filtros
        f2 = ctk.CTkFrame(self.frame_filtros, fg_color="transparent")
        f2.pack(fill="x", pady=(10, 5))

        ctk.CTkLabel(f2, text="Cliente:", font=ctk.CTkFont(weight="bold"), text_color="#7DD3FC").pack(side="left", padx=(5, 5))
        self.ent_cliente = GoogleAutocompleteEntry(
            f2,
            tabla="clientes",
            cols="nombre, telefono, correo",
            placeholder_text="Buscar cliente...",
            width=180,
            on_select_callback=lambda e: self.generar_reporte(forzar=True),
        )
        self.ent_cliente.pack(side="left", padx=5)

        ctk.CTkLabel(f2, text="Grupo/Destino:", font=ctk.CTkFont(weight="bold"), text_color="#7DD3FC").pack(side="left", padx=(15, 5))
        self.ent_grupo = GoogleAutocompleteEntry(
            f2,
            tabla="grupos",
            cols="nombre_grupo, hotel, operadora",
            placeholder_text="Buscar grupo/hotel...",
            width=180,
            on_select_callback=lambda e: self.generar_reporte(forzar=True),
        )
        self.ent_grupo.pack(side="left", padx=5)

        self.btn_generar = ctk.CTkButton(
            f2,
            text="Aplicar Filtros",
            fg_color="#2980b9",
            hover_color="#1f618d",
            width=120,
            command=lambda: self.generar_reporte(forzar=True),
        )
        self.btn_generar.pack(side="right", padx=(5, 10))

        self.btn_restablecer = ctk.CTkButton(
            f2,
            text="Restablecer",
            fg_color="gray40",
            hover_color="gray30",
            width=90,
            command=self.restablecer_filtros,
        )
        self.btn_restablecer.pack(side="right", padx=5)

        for entry in [self.ent_desde, self.ent_hasta]:
            entry.bind("<Return>", lambda e: self.generar_reporte(forzar=True))

        self.scroll_resultados = ctk.CTkFrame(self, fg_color="transparent")
        self.scroll_resultados.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        self.lbl_estado = ctk.CTkLabel(self.barra_herramientas, text="", font=ctk.CTkFont(weight="bold"), text_color="#f1c40f")
        self.lbl_estado.pack(side="left", padx=20)

        self.generar_reporte()

    def _cargar_asesores_en_combo(self):
        def _proceso():
            try:
                res = supabase.table("asesores").select("nombre").order("nombre", desc=False).execute()
                if res.data:
                    nombres = ["Todos"] + [a["nombre"].strip() for a in res.data if a.get("nombre")]
                    self.lista_asesores_cache = nombres
                    if self.winfo_exists():
                        self.after(0, lambda: self.combo_asesor.configure(values=nombres) if self.winfo_exists() else None)
            except Exception as e:
                print(f"Aviso cargando asesores en reportes: {e}")

        threading.Thread(target=_proceso, daemon=True).start()

    def cargar_datos_inteligente(self, forzar: bool = False, nav_seq: int = None):
        self.generar_reporte(forzar=forzar, nav_seq=nav_seq)

    def restablecer_filtros(self):
        self.combo_tipo.set("1. Grupos Completos")
        if SessionManager.es_admin():
            self.combo_asesor.set("Todos")
        else:
            self.combo_asesor.set(SessionManager.nombre_asesor)
        self.ent_desde.delete(0, 'end')
        self.ent_hasta.delete(0, 'end')
        self.ent_cliente.delete(0, 'end')
        self.ent_grupo.delete(0, 'end')
        self.generar_reporte(forzar=True)

    def _mostrar_overlay_carga(self):
        if not self.winfo_exists():
            return
        for w in self.scroll_resultados.winfo_children():
            w.destroy()
        self.lbl_estado.configure(text="⏳ Calculando y descargando reporte de Supabase...")
        self.overlay = ctk.CTkFrame(self.scroll_resultados, fg_color="#182B21", corner_radius=10)
        self.overlay.pack(fill="both", expand=True, pady=40)
        ctk.CTkLabel(
            self.overlay,
            text="Generando Reporte Inteligente\nPor favor espera...",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#7DD3FC",
        ).pack(expand=True)
        self.update_idletasks()

    def generar_reporte(self, forzar: bool = False, nav_seq: int = None):
        ahora = time.monotonic()
        if not forzar:
            if self._cargando or (ahora - self._ultima_carga_ts) < 0.5:
                return

        self._cargando = True
        self._ultima_carga_ts = ahora
        seq_local = nav_seq if nav_seq is not None else self._nav_seq_esperado

        self._mostrar_overlay_carga()
        tipo = self.combo_tipo.get()
        f_desde = Utilidades.str_to_db_date(self.ent_desde.get().strip())
        f_hasta = Utilidades.str_to_db_date(self.ent_hasta.get().strip())
        cliente = self.ent_cliente.get().strip().lower()
        grupo = self.ent_grupo.get().strip().lower()

        if SessionManager.es_asesor():
            asesor_filtro = SessionManager.nombre_asesor
        else:
            asesor_filtro = self.combo_asesor.get() if hasattr(self, 'combo_asesor') else "Todos"

        threading.Thread(
            target=self._hilo_generar_reporte,
            args=(tipo, f_desde, f_hasta, cliente, grupo, asesor_filtro, seq_local),
            daemon=True,
        ).start()

    @staticmethod
    def _detalle_egresos(lista):
        if not lista:
            return 0.0, ""
        total = sum(float(x.get("cantidad") or 0) for x in lista)
        partes = []
        for x in sorted(lista, key=lambda z: str(z.get("fecha") or "")):
            concepto = x.get("concepto") or x.get("modalidad") or "Egreso"
            fecha = str(x.get("fecha") or "")[:10]
            forma = x.get("forma_pago") or ""
            cant = float(x.get("cantidad") or 0)
            partes.append(f"{fecha} | {concepto} | {forma} | ${cant:,.2f}")
        return total, "\n".join(partes)

    def _hilo_generar_reporte(self, tipo, f_desde, f_hasta, cliente, grupo, asesor_filtro, seq_local=None):
        datos_nuevos = []
        headers_nuevos = []
        try:
            res_clientes_map = supabase.table("clientes").select("id, nombre").execute()
            mapa_clientes = {c['id']: c['nombre'] for c in res_clientes_map.data} if res_clientes_map.data else {}

            if tipo == "1. Grupos Completos":
                res = supabase.table("habitaciones").select(
                    "*, grupos(*), clientes:clientes!habitaciones_id_cliente_fkey(telefono, correo)"
                ).not_.is_("id_grupo", "null").neq("id_grupo", 0).execute()
                habitaciones = res.data if res.data else []
                filas = []
                for h in habitaciones:
                    asesor_h = h.get('asesor') or ''
                    if SessionManager.es_asesor() and asesor_h != SessionManager.nombre_asesor:
                        continue
                    if asesor_filtro != "Todos" and asesor_h != asesor_filtro:
                        continue

                    g = h.get('grupos') or {}
                    c = h.get('clientes') or {}
                    if not g:
                        continue
                    g_nom = g.get('nombre_grupo', '')
                    h_tit = h.get('titular', '')
                    g_in = g.get('fecha_entrada', '')
                    tel_cli = c.get('telefono', '')
                    id_resp = h.get('id_cliente_responsable')
                    nom_resp = mapa_clientes.get(id_resp, 'N/A') if id_resp else 'N/A'

                    if grupo and grupo not in g_nom.lower():
                        continue
                    if cliente and cliente not in h_tit.lower():
                        continue
                    if f_desde and g_in and g_in < f_desde:
                        continue
                    if f_hasta and g_in and g_in > f_hasta:
                        continue

                    costo_tot = (
                        (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0))
                        if (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0)) > 0
                        else (h.get('costo_habitacion', 0.0) or 0.0)
                    )
                    fila = [
                        g_nom, g.get('hotel'), g.get('fecha_entrada'), g.get('fecha_salida'), g.get('total_habitaciones'),
                        g.get('cortesias_venta'), g.get('cortesias_coordinador'), g.get('tarifa_adulto'),
                        g.get('tarifa_junior'), g.get('tarifa_menor'), g.get('tarifa_infante'), g.get('edad_infante'),
                        g.get('edad_menor'), g.get('edad_junior'), g.get('tarifa_proveedor'), g.get('fecha_pago_proveedor'),
                        g.get('operadora'), g.get('folio'), g.get('estado'), g.get('notas'), h.get('tipo_habitacion'),
                        h.get('tipo_tarifa'), h_tit, nom_resp, tel_cli, h.get('acompanantes'), h.get('juniors'),
                        h.get('menores'), h.get('infantes'), costo_tot, h.get('monto_abonado', 0.0),
                        h.get('saldo_pendiente', 0.0), h.get('estado_pago'), h.get('fecha_limite_pago'), asesor_h, h.get('notas'),
                    ]
                    filas.append(fila)
                filas.sort(key=lambda x: (str(x[2]), str(x[0]), str(x[20])))
                datos_nuevos = filas
                headers_nuevos = [
                    "Grupo", "Hotel (Grupo)", "Entrada (Grupo)", "Salida (Grupo)", "Total Hab.", "Cort. Venta",
                    "Cort. Coord.", "Tarifa Ad.", "Tarifa Jr.", "Tarifa Mn.", "Tarifa Inf.", "Edad Infante",
                    "Edad Menor", "Edad Junior", "Tarifa Prov.", "Fecha Pago Prov.", "Operadora (Grupo)",
                    "Folio (Grupo)", "Estatus Grupo", "Notas Grupo", "Tipo Hab.", "Tarifa Aplicada",
                    "Titular Reserva", "Cliente Responsable", "Teléfono Titular", "Acompañantes", "Jrs", "Mns",
                    "Infs", "Costo Total Viaje", "Monto Abonado", "Saldo Pendiente", "Estatus Hab.", "Límite Pago",
                    "Asesor", "Notas Hab.",
                ]

            elif tipo == "1b. Rooming por Grupo":
                res = supabase.table("habitaciones").select(
                    "*, grupos(*), clientes:clientes!habitaciones_id_cliente_fkey(telefono, correo, nombre)"
                ).not_.is_("id_grupo", "null").neq("id_grupo", 0).execute()
                habitaciones = res.data if res.data else []

                grupos_dict = {}
                for h in habitaciones:
                    asesor_h = h.get('asesor') or ''
                    if SessionManager.es_asesor() and asesor_h != SessionManager.nombre_asesor:
                        continue
                    if asesor_filtro != "Todos" and asesor_h != asesor_filtro:
                        continue

                    g = h.get("grupos") or {}
                    if not g:
                        continue
                    gid = g.get("id")
                    if gid not in grupos_dict:
                        grupos_dict[gid] = {"grupo": g, "habitaciones": []}
                    grupos_dict[gid]["habitaciones"].append(h)

                if grupo:
                    grupos_dict = {
                        k: v for k, v in grupos_dict.items()
                        if grupo in (v["grupo"].get("nombre_grupo") or "").lower()
                    }
                if f_desde or f_hasta:
                    filtrados = {}
                    for k, v in grupos_dict.items():
                        g_in = v["grupo"].get("fecha_entrada") or ""
                        if f_desde and g_in and g_in < f_desde:
                            continue
                        if f_hasta and g_in and g_in > f_hasta:
                            continue
                        filtrados[k] = v
                    grupos_dict = filtrados
                if cliente:
                    filtrados = {}
                    for k, v in grupos_dict.items():
                        if any(cliente in (h.get("titular") or "").lower() for h in v["habitaciones"]):
                            filtrados[k] = v
                    grupos_dict = filtrados

                def limpiar_pax(val_str):
                    if not val_str:
                        return 0
                    val_str = str(val_str).strip()
                    if not val_str:
                        return 0
                    if val_str.isdigit():
                        return int(val_str)
                    if "," in val_str:
                        return len(val_str.split(","))
                    return 1

                filas = []
                for gid, data in grupos_dict.items():
                    g = data["grupo"]
                    hotel = g.get("hotel") or ""
                    operadora = g.get("operadora") or ""
                    folio_g = g.get("folio") or ""
                    f_ent = g.get("fecha_entrada") or ""
                    f_sal = g.get("fecha_salida") or ""
                    tarifa_ad = float(g.get("tarifa_adulto") or 0)
                    tarifa_jr = float(g.get("tarifa_junior") or 0)
                    tarifa_mn = float(g.get("tarifa_menor") or 0)

                    encabezado = [
                        g.get("nombre_grupo") or "", hotel, folio_g, f_ent, f_sal, operadora,
                        g.get("estado") or "", tarifa_ad, tarifa_jr, tarifa_mn, 0.0,
                    ]

                    for idx, h in enumerate(sorted(data["habitaciones"], key=lambda x: str(x.get("titular") or "")), start=1):
                        try:
                            d1 = datetime.strptime(str(f_ent)[:10], "%Y-%m-%d")
                            d2 = datetime.strptime(str(f_sal)[:10], "%Y-%m-%d")
                            noches = (d2 - d1).days
                        except Exception:
                            noches = 1

                        adultos_extra = limpiar_pax(h.get("acompanantes"))
                        jrs = limpiar_pax(h.get("juniors"))
                        mns = limpiar_pax(h.get("menores"))
                        adultos = 1 + adultos_extra

                        if adultos <= 1:
                            tarifa_hab_noche = tarifa_ad * 1
                        elif adultos == 2:
                            tarifa_hab_noche = tarifa_ad * 2
                        else:
                            tarifa_hab_noche = tarifa_ad * 3

                        tarifa_jr_noche = tarifa_jr * jrs
                        tarifa_mn_noche = tarifa_mn * mns
                        tarifa_total_noche = tarifa_hab_noche + tarifa_jr_noche + tarifa_mn_noche
                        total_estancia = tarifa_total_noche * noches

                        comision_pct = float(h.get("comision_agencia") or 0.0)
                        comision_monto = total_estancia * comision_pct
                        neto = total_estancia - comision_monto

                        titular = h.get("titular") or ""
                        ac1 = h.get("acompanantes") or ""
                        men1 = h.get("menores") or ""
                        edades = f"Jrs: {h.get('edad_junior') or '-'} | Mns: {h.get('edad_menor') or '-'}"

                        if idx == 1:
                            encabezado[10] = comision_pct

                        filas.append(encabezado + [
                            idx, h.get("folio") or "", f_ent, f_sal, noches,
                            h.get("tipo_habitacion") or "",
                            adultos, jrs, mns,
                            edades,
                            titular, ac1, "", men1, "",
                            tarifa_hab_noche, tarifa_jr_noche, tarifa_mn_noche,
                            tarifa_total_noche, total_estancia,
                            comision_monto, neto,
                            h.get("notas") or "",
                        ])

                datos_nuevos = filas
                headers_nuevos = [
                    "Grupo", "Hotel", "Folio Grupo", "Check-In", "Check-Out", "Operadora",
                    "Estatus", "Tarifa Ad.", "Tarifa Jr.", "Tarifa Mn.", "Comisión %",
                    "#", "No. Confirmación", "In", "Out", "Noches", "Categoría Hab.",
                    "Adultos", "Junior", "Menores", "Edad Menores",
                    "Titular", "Acompañante 1", "Acompañante 2", "Menor 1", "Menor 2",
                    "Tarifa Hab./Noche", "Tarifa Jr./Noche", "Tarifa Mn./Noche",
                    "Tarifa Total/Noche", "Total por Estancia",
                    "Comisión Agencia", "Neto Agencia", "Observaciones",
                ]

            elif tipo == "2. Reservas Individuales":
                res = supabase.table("habitaciones").select(
                    "*, clientes:clientes!habitaciones_id_cliente_fkey(telefono, correo)"
                ).or_("id_grupo.is.null,id_grupo.eq.0").execute()
                habitaciones = res.data if res.data else []
                filas = []
                for h in habitaciones:
                    asesor_h = h.get('asesor') or ''
                    if SessionManager.es_asesor() and asesor_h != SessionManager.nombre_asesor:
                        continue
                    if asesor_filtro != "Todos" and asesor_h != asesor_filtro:
                        continue

                    c = h.get('clientes') or {}
                    tit = h.get('titular', '')
                    f_in = h.get('fecha_entrada', '')
                    hotel = h.get('hotel', '') or ""
                    destino = h.get('destino', '') or ""
                    operadora = h.get('operadora', '') or ""
                    id_resp = h.get('id_cliente_responsable')
                    nom_resp = mapa_clientes.get(id_resp, 'N/A') if id_resp else 'N/A'

                    if f_desde and f_in and f_in < f_desde:
                        continue
                    if f_hasta and f_in and f_in > f_hasta:
                        continue
                    if cliente and cliente not in tit.lower():
                        continue
                    if grupo and (grupo not in hotel.lower() and grupo not in destino.lower() and grupo not in operadora.lower()):
                        continue

                    costo_tot = (
                        (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0))
                        if (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0)) > 0
                        else (h.get('costo_habitacion', 0.0) or 0.0)
                    )
                    fila = [
                        tit, nom_resp, c.get('telefono'), c.get('correo'), destino, hotel, operadora, h.get('folio'),
                        f_in, h.get('fecha_salida'), h.get('fecha_limite_pago'), h.get('tipo_habitacion'),
                        h.get('tipo_tarifa'), h.get('acompanantes'), h.get('juniors'), h.get('menores'), h.get('infantes'),
                        h.get('costo_habitacion'), h.get('comision_agencia'), h.get('tipo_transporte'),
                        h.get('costo_transporte'), h.get('comision_transporte'), h.get('tarifa_proveedor'),
                        h.get('fecha_pago_proveedor'), costo_tot, h.get('monto_abonado', 0.0),
                        h.get('saldo_pendiente', 0.0), h.get('estado_pago'), asesor_h, h.get('notas'),
                    ]
                    filas.append(fila)
                filas.sort(key=lambda x: str(x[8]))
                datos_nuevos = filas
                headers_nuevos = [
                    "Titular", "Cliente Responsable", "Teléfono", "Correo", "Destino", "Hotel", "Operadora", "Folio",
                    "Entrada", "Salida", "Límite Pago", "Tipo Hab.", "Tipo Tarifa", "Acompañantes", "Jrs", "Mns",
                    "Infs", "Costo Hab.", "Comisión Ag.", "Transporte", "Costo Transp.", "Comisión Transp.",
                    "Deuda Proveedor Inicial", "Límite Proveedor", "Costo Total Viaje", "Abonado", "Saldo Pdt.",
                    "Estatus", "Asesor", "Notas",
                ]

            elif "Flujo de Caja" in tipo:
                res_p = supabase.table("pagos").select(
                    "*, habitaciones(destino, hotel, id_cliente, asesor, clientes:clientes!habitaciones_id_cliente_fkey(nombre)), grupos(nombre_grupo), operadoras(nombre)"
                ).execute()
                pagos = res_p.data if res_p.data else []
                filas = []
                for p in pagos:
                    h = p.get('habitaciones') or {}
                    asesor_p = h.get('asesor') or ''

                    if SessionManager.es_asesor():
                        if p.get('tipo') != "Ingreso":
                            continue
                        if asesor_p != SessionManager.nombre_asesor:
                            continue
                    elif asesor_filtro != "Todos" and asesor_p != asesor_filtro:
                        continue

                    g = p.get('grupos') or {}
                    c = h.get('clientes') or {}
                    o = p.get('operadoras') or {}
                    fec = p.get('fecha', '')
                    if f_desde and fec and fec < f_desde:
                        continue
                    if f_hasta and fec and fec > f_hasta:
                        continue
                    entidad = c.get('nombre') or o.get('nombre') or 'General'
                    viaje = g.get('nombre_grupo') or h.get('hotel') or h.get('destino') or 'N/A'
                    if cliente and cliente not in entidad.lower():
                        continue
                    if grupo and grupo not in viaje.lower():
                        continue
                    filas.append([
                        fec, p.get('folio'), p.get('tipo'), p.get('modalidad'), entidad, viaje,
                        p.get('concepto'), p.get('forma_pago'), p.get('cantidad', 0.0), p.get('recibo'),
                    ])
                filas.sort(key=lambda x: str(x[0]), reverse=True)
                datos_nuevos = filas
                headers_nuevos = [
                    "Fecha Movimiento", "Folio Recibo", "Tipo Mov.", "Modalidad", "Entidad",
                    "Viaje Ref.", "Concepto", "Forma de Pago", "Monto ($)", "Notas/Recibo",
                ]

            elif "Cuentas por Cobrar" in tipo:
                res = supabase.table("habitaciones").select(
                    "*, grupos(nombre_grupo, fecha_entrada), clientes:clientes!habitaciones_id_cliente_fkey(telefono, nombre)"
                ).gt("saldo_pendiente", 0).execute()
                habitaciones = res.data if res.data else []
                filas = []
                for h in habitaciones:
                    asesor_h = h.get('asesor') or ''
                    if SessionManager.es_asesor() and asesor_h != SessionManager.nombre_asesor:
                        continue
                    if asesor_filtro != "Todos" and asesor_h != asesor_filtro:
                        continue

                    g = h.get('grupos') or {}
                    c = h.get('clientes') or {}
                    tit = h.get('titular', '')
                    f_lim = h.get('fecha_limite_pago', '')
                    viaje = g.get('nombre_grupo') or h.get('destino') or ''
                    id_resp = h.get('id_cliente_responsable')
                    nom_resp = mapa_clientes.get(id_resp, 'N/A') if id_resp else 'N/A'
                    if f_desde and f_lim and f_lim < f_desde:
                        continue
                    if f_hasta and f_lim and f_lim > f_hasta:
                        continue
                    if cliente and cliente not in tit.lower():
                        continue
                    if grupo and grupo not in viaje.lower():
                        continue
                    costo_tot = (
                        (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0))
                        if (h.get('saldo_pendiente', 0.0) + h.get('monto_abonado', 0.0)) > 0
                        else (h.get('costo_habitacion', 0.0) or 0.0)
                    )
                    filas.append([
                        tit, nom_resp, c.get('telefono'), viaje, h.get('hotel'), h.get('folio'),
                        g.get('fecha_entrada') or h.get('fecha_entrada'), f_lim, costo_tot,
                        h.get('monto_abonado', 0.0), h.get('saldo_pendiente', 0.0), h.get('estado_pago'),
                        asesor_h, h.get('notas'),
                    ])
                filas.sort(key=lambda x: str(x[7]))
                datos_nuevos = filas
                headers_nuevos = [
                    "Cliente Deudor", "Cliente Responsable", "Teléfono", "Viaje / Destino", "Hotel", "Folio",
                    "Entrada", "Límite Pago", "Costo Total", "Abonado", "Saldo Pendiente", "Estatus Hab.",
                    "Asesor", "Notas",
                ]

            elif tipo == "6. Cuentas por Pagar (Deuda a Proveedores)":
                if not SessionManager.es_admin():
                    datos_nuevos = []
                    headers_nuevos = ["Aviso"]
                else:
                    filas = []
                    res_egresos = supabase.table("pagos").select(
                        "id, fecha, tipo, modalidad, concepto, forma_pago, cantidad, folio, "
                        "recibo, id_grupo, id_habitacion, operadoras(nombre)"
                    ).eq("tipo", "Egreso").execute()
                    egresos = res_egresos.data if res_egresos.data else []

                    egresos_por_grupo = {}
                    egresos_por_hab = {}
                    for e in egresos:
                        if e.get("id_grupo"):
                            egresos_por_grupo.setdefault(e["id_grupo"], []).append(e)
                        if e.get("id_habitacion"):
                            egresos_por_hab.setdefault(e["id_habitacion"], []).append(e)

                    res_g = supabase.table("grupos").select(
                        "id, nombre_grupo, hotel, operadora, tarifa_proveedor, fecha_pago_proveedor"
                    ).eq("estado", "Activo").not_.is_("fecha_pago_proveedor", "null").neq(
                        "fecha_pago_proveedor", ""
                    ).execute()

                    for g in (res_g.data or []):
                        lista_eg = egresos_por_grupo.get(g["id"], [])
                        total_pagos, detalle = self._detalle_egresos(lista_eg)
                        tarifa_prov = float(g.get("tarifa_proveedor") or 0.0)
                        deuda = tarifa_prov - total_pagos
                        if deuda <= 0.01:
                            continue
                        f_pag = g.get("fecha_pago_proveedor")
                        if f_desde and f_pag and f_pag < f_desde:
                            continue
                        if f_hasta and f_pag and f_pag > f_hasta:
                            continue
                        ref = g.get("nombre_grupo") or ""
                        hotel_g = g.get("hotel") or ""
                        ope_g = g.get("operadora") or ""
                        if grupo and (grupo not in ref.lower() and grupo not in hotel_g.lower() and grupo not in ope_g.lower()):
                            continue
                        filas.append([
                            "Grupo", ref, hotel_g, ope_g,
                            tarifa_prov, total_pagos, deuda, f_pag,
                            len(lista_eg), detalle,
                        ])

                    res_h = supabase.table("habitaciones").select(
                        "id, titular, hotel, destino, operadora, tarifa_proveedor, fecha_pago_proveedor"
                    ).or_("id_grupo.is.null,id_grupo.eq.0").not_.is_(
                        "fecha_pago_proveedor", "null"
                    ).neq("fecha_pago_proveedor", "").execute()

                    for h in (res_h.data or []):
                        lista_eg = egresos_por_hab.get(h["id"], [])
                        total_pagos_h, detalle_h = self._detalle_egresos(lista_eg)
                        tarifa_prov_h = float(h.get("tarifa_proveedor") or 0.0)
                        deuda_h = tarifa_prov_h - total_pagos_h
                        if deuda_h <= 0.01:
                            continue
                        f_pag_h = h.get("fecha_pago_proveedor")
                        if f_desde and f_pag_h and f_pag_h < f_desde:
                            continue
                        if f_hasta and f_pag_h and f_pag_h > f_hasta:
                            continue
                        tit_h = h.get("titular") or ""
                        dest_h = h.get("destino") or ""
                        hotel_h = h.get("hotel") or ""
                        ope_h = h.get("operadora") or ""
                        if cliente and cliente not in tit_h.lower():
                            continue
                        if grupo and (grupo not in dest_h.lower() and grupo not in hotel_h.lower() and grupo not in ope_h.lower()):
                            continue
                        ref_indiv = f"Individual ({tit_h} - {dest_h})"
                        filas.append([
                            "Individual", ref_indiv, hotel_h, ope_h,
                            tarifa_prov_h, total_pagos_h, deuda_h, f_pag_h,
                            len(lista_eg), detalle_h,
                        ])

                    filas.sort(key=lambda x: str(x[7]))
                    datos_nuevos = filas
                    headers_nuevos = [
                        "Tipo", "Referencia", "Hotel", "Operadora",
                        "Tarifa Proveedor", "Pagado a Proveedor", "Deuda Proveedor (Pendiente)",
                        "Fecha Límite Pago Prov.", "# Egresos Registrados",
                        "Detalle de Egresos (Fecha | Concepto | Forma | Monto)",
                    ]

            elif tipo == "7. Top Referidores (Monedero y Ventas)":
                if not SessionManager.es_admin():
                    datos_nuevos = []
                    headers_nuevos = ["Aviso"]
                else:
                    res_cli = supabase.table("clientes").select(
                        "id, nombre, telefono, correo, saldo_favor, referidos_acumulado, nivel_referidor"
                    ).order("referidos_acumulado", desc=True).execute()
                    clientes_db = res_cli.data if res_cli.data else []

                    res_ledger = supabase.table("referidos_ledger").select("id_referente, monto_generado").execute()
                    ledger_data = res_ledger.data if res_ledger.data else []

                    ventas_por_referente = {}
                    for row in ledger_data:
                        id_ref = row.get("id_referente")
                        monto = float(row.get("monto_generado") or 0.0)
                        if id_ref:
                            ventas_por_referente[id_ref] = ventas_por_referente.get(id_ref, 0.0) + monto

                    filas = []
                    for cli in clientes_db:
                        id_c = cli['id']
                        nom = cli.get('nombre', '')
                        tel = cli.get('telefono', '')
                        cor = cli.get('correo', '')
                        saldo_fav = float(cli.get('saldo_favor', 0.0) or 0.0)
                        nivel = cli.get('nivel_referidor', 'Inicial') or 'Inicial'
                        volumen_historico = ventas_por_referente.get(id_c, 0.0)
                        ref_acum = float(cli.get('referidos_acumulado', 0.0) or 0.0)

                        if cliente and cliente not in nom.lower():
                            continue
                        if ref_acum <= 0 and volumen_historico == 0:
                            continue

                        filas.append([nom, tel, cor, nivel, int(ref_acum), volumen_historico, saldo_fav])

                    filas.sort(key=lambda x: x[5], reverse=True)
                    datos_nuevos = filas
                    headers_nuevos = [
                        "Nombre del Promotor / Referidor", "Teléfono", "Correo", "Nivel de Promotor",
                        "Habitaciones Referidas", "Volumen Histórico Generado ($)", "Saldo a Favor Actual ($)",
                    ]

            def _aplicar_ui():
                self._cargando = False
                if not self.winfo_exists():
                    return
                if seq_local is not None and self._nav_seq_esperado is not None and seq_local != self._nav_seq_esperado:
                    return
                self.current_data = datos_nuevos
                self.current_headers = headers_nuevos
                self.renderizar_tabla_ui()

            if self.winfo_exists():
                self.after(0, _aplicar_ui)
            else:
                self._cargando = False
        except Exception as e:
            print(f"Error generando reporte: {e}")

            def _err_ui():
                self._cargando = False
                if self.winfo_exists():
                    self.lbl_estado.configure(text="Error de conexión.", text_color="red")

            if self.winfo_exists():
                self.after(0, _err_ui)
            else:
                self._cargando = False

    def renderizar_tabla_ui(self):
        if not self.winfo_exists():
            return

        for w in self.scroll_resultados.winfo_children():
            w.destroy()
        self.lbl_estado.configure(text="")

        if not self.current_data:
            ctk.CTkLabel(
                self.scroll_resultados,
                text="No hay registros que coincidan con los filtros o tu nivel de acceso.",
                font=ctk.CTkFont(size=14, slant="italic"),
                text_color="gray70",
            ).pack(pady=30)
            return

        estilo = ttk.Style()
        estilo.theme_use("default")

        bg_color = "#242424"
        header_bg = "#2b2b2b"
        text_color = "#dce4ee"

        estilo.configure(
            "Treeview",
            background=bg_color,
            foreground=text_color,
            fieldbackground=bg_color,
            borderwidth=0,
            rowheight=40,
            font=("Arial", 12),
        )

        estilo.configure(
            "Treeview.Heading",
            background=header_bg,
            foreground="white",
            borderwidth=0,
            relief="flat",
            font=("Arial", 12, "bold"),
        )

        estilo.map("Treeview", background=[('selected', '#1f538d')])
        estilo.map("Treeview.Heading", background=[('active', '#3a3a3a')])
        estilo.layout("Treeview", [('Treeview.treearea', {'sticky': 'nswe'})])

        frame_tree = ctk.CTkFrame(self.scroll_resultados, fg_color="transparent")
        frame_tree.pack(fill="both", expand=True)

        columnas = tuple(range(len(self.current_headers)))
        self.tabla_nativa = ttk.Treeview(frame_tree, columns=columnas, show="headings", selectmode="browse")

        for i, cabecera in enumerate(self.current_headers):
            self.tabla_nativa.heading(i, text=cabecera)
            self.tabla_nativa.column(i, width=160, anchor="center", minwidth=100)

        scrollbar_y = ctk.CTkScrollbar(frame_tree, orientation="vertical", command=self.tabla_nativa.yview)
        scrollbar_x = ctk.CTkScrollbar(frame_tree, orientation="horizontal", command=self.tabla_nativa.xview)

        self.tabla_nativa.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)

        self.tabla_nativa.grid(row=0, column=0, sticky="nsew")
        scrollbar_y.grid(row=0, column=1, sticky="ns")
        scrollbar_x.grid(row=1, column=0, sticky="ew")

        frame_tree.grid_rowconfigure(0, weight=1)
        frame_tree.grid_columnconfigure(0, weight=1)

        self.tabla_nativa.tag_configure("even", background="#2b2b2b")
        self.tabla_nativa.tag_configure("odd", background="#242424")

        for index, row_data in enumerate(self.current_data):
            valores = tuple(str(x) if x is not None else "" for x in row_data)
            tag = "even" if index % 2 == 0 else "odd"
            self.tabla_nativa.insert("", "end", values=valores, tags=(tag,))

    def _exportar_rooming_plantilla(self, ruta):
        wb = Workbook()
        ws = wb.active
        ws.title = "Rooming"

        bold = Font(bold=True)
        center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left = Alignment(horizontal="left", vertical="center", wrap_text=True)
        thin = Side(style="thin", color="999999")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        grupos = {}
        for fila in self.current_data:
            clave = (fila[0], fila[1], fila[2], fila[3], fila[4])
            grupos.setdefault(clave, []).append(fila)

        fila_actual = 1
        for (g_nom, hotel, folio_g, f_in, f_out), habs in grupos.items():
            ws.cell(fila_actual, 6, "Nombre de la agencia:").font = bold
            ws.cell(fila_actual, 7, "OPENTRIP ERP")
            fila_actual += 1
            ws.cell(fila_actual, 6, "% de comisión de la agencia:").font = bold
            ws.cell(fila_actual, 7, habs[0][10])
            fila_actual += 1
            ws.cell(fila_actual, 6, "Hotel:").font = bold
            ws.cell(fila_actual, 7, hotel)
            fila_actual += 1
            ws.cell(fila_actual, 6, "Código del grupo:").font = bold
            ws.cell(fila_actual, 7, g_nom)
            fila_actual += 1
            ws.cell(fila_actual, 6, "Folio:").font = bold
            ws.cell(fila_actual, 7, folio_g)
            fila_actual += 1
            ws.cell(fila_actual, 6, "Check in:").font = bold
            ws.cell(fila_actual, 7, f_in)
            fila_actual += 1
            ws.cell(fila_actual, 6, "Check out:").font = bold
            ws.cell(fila_actual, 7, f_out)
            fila_actual += 2

            ws.cell(fila_actual, 6, "Tarifas por habitación por noche").font = bold
            ws.cell(fila_actual, 8, "OCUPACIÓN").font = bold
            ws.cell(fila_actual, 11, "PÚBLICAS").font = bold
            fila_actual += 1
            for etiqueta, idx_tarifa in [
                ("SGL:", 7), ("DBL:", 7), ("TPL:", 7),
                ("JR (13 - 17):", 8), ("MNR (5 - 12):", 9),
            ]:
                ws.cell(fila_actual, 8, etiqueta).font = bold
                ws.cell(fila_actual, 11, habs[0][idx_tarifa])
                fila_actual += 1
            fila_actual += 2

            headers_hab = [
                "#", "No confirmación", "In", "Out", "Noches", "Categoría de habitación",
                "Adultos", "Junior", "Menores", "Edad Menores", "Titular",
                "Acompañante 1", "Acompañante 2", "Menor", "Menor 2",
                "Tarifa publica por habitacion por noche",
                "Tarifa publica por junior por noche",
                "Tarifa publica por menor por noche",
                "Tarifa total pública por noche", "Total por estancia",
                "Comisión agencia", "Neto agencia", "Observaciones",
            ]
            for i, h in enumerate(headers_hab, start=1):
                c = ws.cell(fila_actual, i, h)
                c.font = bold
                c.alignment = center
                c.fill = PatternFill("solid", fgColor="D9E1F2")
                c.border = border
            fila_actual += 1

            total_adultos = total_menores = 0
            total_estancia_sum = total_comision = total_neto = 0.0
            for h in habs:
                datos = h[11:]
                for i, v in enumerate(datos, start=1):
                    c = ws.cell(fila_actual, i, v)
                    c.border = border
                    c.alignment = left if i in (6, 11, 12, 13, 14, 15, 23) else center
                total_adultos += int(datos[6] or 0)
                total_menores += int(datos[8] or 0)
                total_estancia_sum += float(datos[19] or 0)
                total_comision += float(datos[20] or 0)
                total_neto += float(datos[21] or 0)
                fila_actual += 1

            ws.cell(fila_actual, 1, "Total").font = bold
            ws.cell(fila_actual, 7, total_adultos)
            ws.cell(fila_actual, 9, total_menores)
            ws.cell(fila_actual, 20, total_estancia_sum)
            ws.cell(fila_actual, 21, total_comision)
            ws.cell(fila_actual, 22, total_neto)
            fila_actual += 3

        for col in ws.columns:
            max_len = max((len(str(c.value)) for c in col if c.value), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 45)

        wb.save(ruta)

    def exportar_excel(self):
        if not self.current_data:
            mb.showwarning("Sin datos", "No hay datos generados para exportar. Aplica los filtros primero.")
            return
        fecha_str = datetime.now().strftime("%Y%m%d_%H%M")
        raw_tipo = self.combo_tipo.get()
        tipo_reporte = (raw_tipo.split(". ")[1] if ". " in raw_tipo else raw_tipo)[:15].replace(" ", "_")

        prefijo_asesor = f"_{SessionManager.nombre_asesor}" if SessionManager.es_asesor() else ""
        nombre_sugerido = f"Reporte_{tipo_reporte}{prefijo_asesor}_{fecha_str}.xlsx"

        ruta_guardado = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=nombre_sugerido,
            title="Guardar Reporte Excel",
            filetypes=[("Archivos de Excel", "*.xlsx"), ("Todos los archivos", "*.*")],
        )
        if not ruta_guardado:
            return

        try:
            self.btn_excel.configure(text="Generando...", state="disabled")

            if raw_tipo == "1b. Rooming por Grupo":
                self._exportar_rooming_plantilla(ruta_guardado)
                mb.showinfo("Éxito", f"Plantilla de rooming exportada correctamente a:\n{ruta_guardado}")
                return

            df = pd.DataFrame(self.current_data, columns=self.current_headers)
            with pd.ExcelWriter(ruta_guardado, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name='Reporte Maestro')
                worksheet = writer.sheets['Reporte Maestro']
                for idx, col in enumerate(df.columns):
                    max_len_series = df[col].astype(str).map(len).max() if not df.empty else 0
                    max_length = max(int(max_len_series or 0), len(str(col))) + 2
                    col_letter = get_column_letter(idx + 1)
                    worksheet.column_dimensions[col_letter].width = min(max(max_length, 12), 45)
            mb.showinfo("Éxito", f"Reporte exportado correctamente a:\n{ruta_guardado}")
        except Exception as e:
            mb.showerror("Error al Exportar", f"Hubo un problema al generar el archivo Excel:\n{str(e)}")
        finally:
            txt_btn_normal = "Descargar Mis Reportes (Excel)" if SessionManager.es_asesor() else "Descargar Excel Completo"
            self.btn_excel.configure(text=txt_btn_normal, state="normal")


if __name__ == "__main__":
    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Prueba Independiente - VistaReportes OpenTrip")
    root.geometry("1366x768")
    vista = VistaReportes(root)
    vista.pack(fill="both", expand=True)
    root.mainloop()