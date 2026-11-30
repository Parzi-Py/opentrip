# servicios/finanzas_service.py
import json
import time
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from postgrest.exceptions import APIError
from base_datos import supabase
from auth_manager import SessionManager
from cache_manager import CacheManager
from utilidades import Utilidades

DOS_DECIMALES = Decimal("0.01")
TOPE_MONEDERO_PCT = Decimal("0.80")


class PermisoDenegadoError(Exception):
    """Excepción de dominio para bloqueos por políticas RLS (Zero Trust)."""
    pass


class ReglaNegocioFinanzasError(Exception):
    """Excepción para violaciones de reglas financieras o transaccionales."""
    pass


class Moneda:
    """Utilidad financiera para aritmética exacta en coma fija (estándar bancario)."""

    @staticmethod
    def a_decimal(valor) -> Decimal:
        if valor is None or valor == "":
            return Decimal("0.00")
        if isinstance(valor, Decimal):
            return valor.quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
        try:
            limpio = str(valor).replace("$", "").replace(",", "").strip()
            return Decimal(limpio).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            raise ReglaNegocioFinanzasError(f"Monto financiero inválido: '{valor}'")

    @staticmethod
    def formatear(valor) -> str:
        dec = Moneda.a_decimal(valor)
        return f"${dec:,.2f}"


class FinanzasService:
    """
    Repositorio y Capa de Servicio para el módulo de Finanzas.
    Desacopla Supabase/PostgREST de la interfaz CustomTkinter.
    """

    _soporta_cliente_pagador = True

    @staticmethod
    def _es_error_columna_o_relacion(err: Exception, nombre: str = "id_cliente_pagador") -> bool:
        txt = str(err).lower()
        return nombre.lower() in txt and (
            "does not exist" in txt
            or "could not find" in txt
            or "schema cache" in txt
            or "pgrst200" in txt
            or "pgrst204" in txt
            or "42703" in txt
        )

    @staticmethod
    def _ejecutar_seguro(query_o_rpc, max_intentos=3):
        for intento in range(max_intentos):
            try:
                return query_o_rpc.execute()
            except APIError as e:
                codigo = getattr(e, "code", "") or ""
                mensaje = getattr(e, "message", str(e)) or str(e)
                if (
                    codigo in ("42501", "PGRST301", "401", "403")
                    or "permission denied" in mensaje.lower()
                    or "row-level security" in mensaje.lower()
                ):
                    raise PermisoDenegadoError(
                        "Acceso denegado por políticas de seguridad del servidor (RLS). "
                        "No cuentas con privilegios para ejecutar esta operación."
                    ) from e
                raise ReglaNegocioFinanzasError(mensaje) from e
            except Exception as e:
                err_str = str(e).lower()
                if ("10035" in err_str or "timeout" in err_str) and intento < max_intentos - 1:
                    time.sleep(1.2)
                    continue
                raise

    @classmethod
    def obtener_firma_sincronizacion(cls) -> tuple:
        """Verifica de forma ultraligera en servidor si hubo cambios usando Joins nativos."""
        if SessionManager.es_admin():
            q = supabase.table("pagos").select("id", count="exact").order("id", desc=True).limit(1)
        else:
            q = (
                supabase.table("pagos")
                .select("id, habitaciones!inner(asesor)", count="exact")
                .eq("tipo", "Ingreso")
                .eq("habitaciones.asesor", SessionManager.nombre_asesor)
                .order("id", desc=True)
                .limit(1)
            )
        res = cls._ejecutar_seguro(q)
        total = res.count if res.count is not None else 0
        max_id = res.data[0]["id"] if res.data else 0
        return (total, max_id)

    @classmethod
    def listar_movimientos(cls, filtro_tipo="Todos", fecha_desde="", fecha_hasta="", busqueda="") -> dict:
        es_admin = SessionManager.es_admin()

        hab_join = (
            "habitaciones(titular, hotel, destino, id_grupo, id_cliente_responsable, id_cliente, asesor, grupos(nombre_grupo, hotel))"
            if es_admin
            else "habitaciones!inner(titular, hotel, destino, id_grupo, id_cliente_responsable, id_cliente, asesor, grupos(nombre_grupo, hotel))"
        )

        def _construir_query(incluir_pagador: bool):
            cols_base = (
                f"id, folio, fecha, tipo, modalidad, concepto, cantidad, forma_pago, recibo_snapshot, "
                f"id_habitacion, {hab_join}, operadoras(nombre)"
            )
            if incluir_pagador:
                cols_base += ", id_cliente_pagador, pagador:clientes!id_cliente_pagador(nombre)"

            q = supabase.table("pagos").select(cols_base)
            if not es_admin:
                q = q.eq("tipo", "Ingreso").eq("habitaciones.asesor", SessionManager.nombre_asesor)
            else:
                if filtro_tipo == "Ingresos":
                    q = q.eq("tipo", "Ingreso")
                elif filtro_tipo == "Egresos":
                    q = q.eq("tipo", "Egreso")

            if fecha_desde:
                q = q.gte("fecha", fecha_desde)
            if fecha_hasta:
                q = q.lte("fecha", fecha_hasta)

            return q.order("fecha", desc=True).order("id", desc=True)

        if cls._soporta_cliente_pagador:
            try:
                res = cls._ejecutar_seguro(_construir_query(True))
            except Exception as e:
                if cls._es_error_columna_o_relacion(e, "id_cliente_pagador"):
                    cls._soporta_cliente_pagador = False
                    res = cls._ejecutar_seguro(_construir_query(False))
                else:
                    raise
        else:
            res = cls._ejecutar_seguro(_construir_query(False))

        datos_crudos = res.data or []

        sum_ingresos = Decimal("0.00")
        sum_egresos = Decimal("0.00")
        pagos_agrupados = {}
        busq_lower = busqueda.strip().lower()

        for reg in datos_crudos:
            h = reg.get("habitaciones") or {}
            g = h.get("grupos") or {}
            o = reg.get("operadoras") or {}
            pagador_rel = reg.get("pagador") or {}

            snap_pagador = ""
            if reg.get("recibo_snapshot"):
                try:
                    snap_dict = json.loads(reg["recibo_snapshot"])
                    snap_pagador = snap_dict.get("pagador_nombre") or ""
                except Exception:
                    pass

            pagador_real = (
                pagador_rel.get("nombre")
                or snap_pagador
                or h.get("titular")
                or ""
            )

            tit = h.get("titular") or ""
            nom_grupo = g.get("nombre_grupo") or ""
            hotel_hab = h.get("hotel") or g.get("hotel") or h.get("destino") or ""
            ope = o.get("nombre") or ""
            folio = reg.get("folio") or ""
            concepto = reg.get("concepto") or ""
            tip = reg.get("tipo") or ""

            if busq_lower:
                coincide = any(
                    busq_lower in campo.lower()
                    for campo in (folio, tit, pagador_real, ope, concepto, nom_grupo, hotel_hab)
                )
                if not coincide:
                    continue

            cant_dec = Moneda.a_decimal(reg.get("cantidad"))
            reg_copia = dict(reg)
            reg_copia["cantidad_decimal"] = cant_dec
            reg_copia["pagador_real"] = pagador_real

            if folio and "ING-" in folio and tip == "Ingreso":
                if folio not in pagos_agrupados:
                    pagos_agrupados[folio] = reg_copia
                else:
                    pagos_agrupados[folio]["cantidad_decimal"] += cant_dec
            else:
                pagos_agrupados[reg["id"]] = reg_copia

        lista_final = list(pagos_agrupados.values())
        for item in lista_final:
            if item.get("tipo") == "Ingreso":
                sum_ingresos += item["cantidad_decimal"]
            else:
                sum_egresos += item["cantidad_decimal"]

        return {
            "movimientos": lista_final,
            "total_ingresos": sum_ingresos,
            "total_egresos": sum_egresos,
        }

    @classmethod
    def obtener_estado_cuenta(cls, id_habitacion: int) -> dict:
        def _query_hab_ancla(con_desc: bool):
            cols = (
                "id, titular, saldo_pendiente, monto_abonado, costo_habitacion, costo_transporte, "
                "fecha_liquidacion, hotel, id_grupo, id_cliente_responsable, id_cliente, destino, asesor, "
                "grupos(nombre_grupo)"
            )
            if con_desc:
                cols += ", descuento_referidos"
            return supabase.table("habitaciones").select(cols).eq("id", id_habitacion)

        try:
            res_h = cls._ejecutar_seguro(_query_hab_ancla(True))
        except Exception as e:
            if cls._es_error_columna_o_relacion(e, "descuento_referidos"):
                res_h = cls._ejecutar_seguro(_query_hab_ancla(False))
            else:
                raise

        if not res_h.data:
            raise ReglaNegocioFinanzasError("No se encontró la habitación solicitada.")

        h_ancla = res_h.data[0]
        if not SessionManager.es_admin() and h_ancla.get("asesor") != SessionManager.nombre_asesor:
            raise PermisoDenegadoError("No tienes permisos para consultar el estado de cuenta de otro asesor.")

        id_payer = h_ancla.get("id_cliente_responsable") or h_ancla.get("id_cliente")
        saldo_favor = Decimal("0.00")
        nombre_payer = h_ancla.get("titular") or "Responsable"

        if id_payer:
            res_cli = cls._ejecutar_seguro(
                supabase.table("clientes").select("saldo_favor, nombre").eq("id", id_payer)
            )
            if res_cli.data:
                saldo_favor = Moneda.a_decimal(res_cli.data[0].get("saldo_favor"))
                nombre_payer = res_cli.data[0].get("nombre") or nombre_payer

            def _query_hermanas(con_desc: bool):
                cols = (
                    "id, titular, destino, hotel, saldo_pendiente, monto_abonado, costo_habitacion, "
                    "costo_transporte, id_cliente_responsable, id_cliente, asesor, grupos(nombre_grupo)"
                )
                if con_desc:
                    cols += ", descuento_referidos"
                q = supabase.table("habitaciones").select(cols).or_(
                    f"id_cliente_responsable.eq.{id_payer},id_cliente.eq.{id_payer}"
                )
                if not SessionManager.es_admin():
                    q = q.eq("asesor", SessionManager.nombre_asesor)
                return q

            try:
                res_all = cls._ejecutar_seguro(_query_hermanas(True))
            except Exception as e:
                if cls._es_error_columna_o_relacion(e, "descuento_referidos"):
                    res_all = cls._ejecutar_seguro(_query_hermanas(False))
                else:
                    raise

            habs_agrupadas = [
                hab for hab in (res_all.data or [])
                if (hab.get("id_cliente_responsable") or hab.get("id_cliente")) == id_payer
            ]
        else:
            habs_agrupadas = [h_ancla]

        if not habs_agrupadas:
            habs_agrupadas = [h_ancla]

        ids_habs = [hab["id"] for hab in habs_agrupadas]

        saldo_total = Decimal("0.00")
        abonado_total = Decimal("0.00")
        costo_base_total = Decimal("0.00")
        desglose_habitaciones = []

        for hab in habs_agrupadas:
            h_abonado = Moneda.a_decimal(hab.get("monto_abonado"))
            h_costo_h = Moneda.a_decimal(hab.get("costo_habitacion"))
            h_costo_t = Moneda.a_decimal(hab.get("costo_transporte"))
            h_desc = Moneda.a_decimal(hab.get("descuento_referidos"))
            h_costo = max(Decimal("0.00"), h_costo_h + h_costo_t - h_desc)
            h_saldo = max(Decimal("0.00"), h_costo - h_abonado)

            saldo_total += h_saldo
            abonado_total += h_abonado
            costo_base_total += h_costo

            g_info = hab.get("grupos") or {}
            h_hotel = hab.get("hotel") or g_info.get("nombre_grupo") or hab.get("destino") or "S/D"

            desglose_habitaciones.append({
                "id": hab["id"],
                "titular": hab.get("titular") or "",
                "hotel": h_hotel,
                "costo_total": h_costo,
                "abonado": h_abonado,
                "saldo": h_saldo,
            })

        def _query_pagos(incluir_pagador: bool):
            cols = "id, folio, fecha, tipo, concepto, cantidad, forma_pago, recibo_snapshot, id_habitacion"
            if incluir_pagador:
                cols += ", id_cliente_pagador, pagador:clientes!id_cliente_pagador(nombre)"
            q = (
                supabase.table("pagos")
                .select(cols)
                .in_("id_habitacion", ids_habs)
                .order("fecha", desc=True)
            )
            if not SessionManager.es_admin():
                q = q.eq("tipo", "Ingreso")
            return q

        if cls._soporta_cliente_pagador:
            try:
                res_p = cls._ejecutar_seguro(_query_pagos(True))
            except Exception as e:
                if cls._es_error_columna_o_relacion(e, "id_cliente_pagador"):
                    cls._soporta_cliente_pagador = False
                    res_p = cls._ejecutar_seguro(_query_pagos(False))
                else:
                    raise
        else:
            res_p = cls._ejecutar_seguro(_query_pagos(False))

        pagos_agrupados = {}
        for p in (res_p.data or []):
            fol = p.get("folio")
            cant_p = Moneda.a_decimal(p.get("cantidad"))
            p_copy = dict(p)
            p_copy["cantidad_decimal"] = cant_p

            pag_rel = p.get("pagador") or {}
            pag_nom = pag_rel.get("nombre") or ""
            if not pag_nom and p.get("recibo_snapshot"):
                try:
                    pag_nom = json.loads(p["recibo_snapshot"]).get("pagador_nombre") or ""
                except Exception:
                    pass
            p_copy["pagador_real"] = pag_nom

            if fol and "ING-" in fol and p.get("tipo") == "Ingreso":
                if fol not in pagos_agrupados:
                    pagos_agrupados[fol] = p_copy
                else:
                    pagos_agrupados[fol]["cantidad_decimal"] += cant_p
            else:
                pagos_agrupados[p["id"]] = p_copy

        es_agrupado = len(habs_agrupadas) > 1 or bool(h_ancla.get("id_cliente_responsable"))
        g_ancla = h_ancla.get("grupos") or {}
        subtitulo = (
            f"Estado de Cuenta (Agrupado por pagador): {nombre_payer}"
            if es_agrupado
            else f"Estado de Cuenta: {h_ancla.get('titular', '')} - {g_ancla.get('nombre_grupo') or h_ancla.get('hotel', '')}"
        )

        return {
            "id_habitacion_ancla": h_ancla["id"],
            "id_cliente_payer": id_payer,
            "nombre_payer": nombre_payer,
            "titulo": subtitulo,
            "asesor_propietario": h_ancla.get("asesor") or "",
            "fecha_liquidacion": h_ancla.get("fecha_liquidacion") or "Pendiente",
            "costo_total": costo_base_total,
            "abonado_total": abonado_total,
            "saldo_total": saldo_total,
            "saldo_favor": saldo_favor,
            "habitaciones": desglose_habitaciones,
            "pagos": list(pagos_agrupados.values()),
        }

    @classmethod
    def obtener_catalogo_viajes_pagador(cls, id_hab_ancla: int) -> dict:
        """
        Obtiene los viajes y las habitaciones individuales del pagador, incluyendo
        las columnas de pasajeros para generar recibos individuales y agrupados.
        """
        cols_hab_cat = (
            "id, titular, acompanantes, juniors, menores, infantes, "
            "saldo_pendiente, monto_abonado, costo_habitacion, costo_transporte, "
            "hotel, destino, folio, id_grupo, id_cliente_responsable, id_cliente, asesor, "
            "fecha_entrada, fecha_salida, grupos(id, nombre_grupo, hotel, fecha_entrada, fecha_salida)"
        )

        res = cls._ejecutar_seguro(
            supabase.table("habitaciones")
            .select(cols_hab_cat)
            .eq("id", id_hab_ancla)
        )
        if not res.data:
            raise ReglaNegocioFinanzasError("Reserva no encontrada.")

        data = res.data[0]
        if not SessionManager.es_admin() and data.get("asesor") != SessionManager.nombre_asesor:
            raise PermisoDenegadoError("No tienes permisos para cobrar sobre una reserva de otro asesor.")

        id_payer = data.get("id_cliente_responsable") or data.get("id_cliente")
        saldo_favor = Decimal("0.00")
        nombre_payer = data.get("titular") or "Responsable"

        if id_payer:
            res_cli = cls._ejecutar_seguro(
                supabase.table("clientes").select("saldo_favor, nombre").eq("id", id_payer)
            )
            if res_cli.data:
                saldo_favor = Moneda.a_decimal(res_cli.data[0].get("saldo_favor"))
                nombre_payer = res_cli.data[0].get("nombre") or nombre_payer

            q_all = (
                supabase.table("habitaciones")
                .select(cols_hab_cat)
                .or_(f"id_cliente_responsable.eq.{id_payer},id_cliente.eq.{id_payer}")
            )
            if not SessionManager.es_admin():
                q_all = q_all.eq("asesor", SessionManager.nombre_asesor)
            habs_payer = cls._ejecutar_seguro(q_all).data or []
        else:
            habs_payer = [data]

        if not any(h["id"] == data["id"] for h in habs_payer):
            habs_payer.insert(0, data)

        ids_clientes_inv = set()
        if id_payer:
            ids_clientes_inv.add(id_payer)
        for h in habs_payer:
            if h.get("id_cliente"):
                ids_clientes_inv.add(h["id_cliente"])
            if h.get("id_cliente_responsable"):
                ids_clientes_inv.add(h["id_cliente_responsable"])

        pagadores_disponibles = []
        if ids_clientes_inv:
            try:
                res_pags = cls._ejecutar_seguro(
                    supabase.table("clientes").select("id, nombre, saldo_favor").in_("id", list(ids_clientes_inv))
                )
                pagadores_disponibles = res_pags.data or []
            except Exception:
                pagadores_disponibles = []

        if not pagadores_disponibles and id_payer:
            pagadores_disponibles = [{"id": id_payer, "nombre": nombre_payer, "saldo_favor": float(saldo_favor)}]

        grupos_agrupados = {}
        individuales = []

        for h in habs_payer:
            gid = h.get("id_grupo")
            if gid:
                if gid not in grupos_agrupados:
                    grupos_agrupados[gid] = {"habs": [], "g_info": h.get("grupos") or {}, "ancla": h}
                grupos_agrupados[gid]["habs"].append(h)
            else:
                individuales.append(h)

        viajes = []
        for gid, info in grupos_agrupados.items():
            habs_g = info["habs"]
            hab_seleccionada = next((x for x in habs_g if x["id"] == id_hab_ancla), habs_g[0])
            saldo_g = sum((Moneda.a_decimal(x.get("saldo_pendiente")) for x in habs_g), Decimal("0.00"))
            costo_g = sum(
                (Moneda.a_decimal(x.get("costo_habitacion")) + Moneda.a_decimal(x.get("costo_transporte")) for x in habs_g),
                Decimal("0.00")
            )
            viajes.append({
                "tipo": "grupo",
                "id_grupo": gid,
                "id_hab_seleccionada": hab_seleccionada["id"],
                "id_hab_principal": hab_seleccionada["id"],
                "habs": habs_g,
                "g_info": info["g_info"],
                "saldo": saldo_g,
                "saldo_hab_seleccionada": Moneda.a_decimal(hab_seleccionada.get("saldo_pendiente")),
                "costo": costo_g,
                "ancla": hab_seleccionada,
            })

        for h in individuales:
            viajes.append({
                "tipo": "individual",
                "id_grupo": None,
                "id_hab_seleccionada": h["id"],
                "id_hab_principal": h["id"],
                "habs": [h],
                "g_info": {},
                "saldo": Moneda.a_decimal(h.get("saldo_pendiente")),
                "saldo_hab_seleccionada": Moneda.a_decimal(h.get("saldo_pendiente")),
                "costo": Moneda.a_decimal(h.get("costo_habitacion")) + Moneda.a_decimal(h.get("costo_transporte")),
                "ancla": h,
            })

        viajes.sort(
            key=lambda x: (
                0 if any(h["id"] == id_hab_ancla for h in x["habs"]) else 1,
                0 if x["tipo"] == "grupo" else 1,
                -x["saldo"],
            )
        )

        return {
            "id_hab_ancla": id_hab_ancla,
            "id_payer": id_payer,
            "nombre_payer": nombre_payer,
            "saldo_favor": saldo_favor,
            "pagadores_disponibles": pagadores_disponibles,
            "viajes": viajes,
        }

    @classmethod
    def _construir_snapshot_recibo(
        cls,
        viaje_data: dict,
        monto_exacto: Decimal,
        asesor_recibo: str,
        nombre_pagador_real: str,
        aplicar_consolidado: bool,
    ) -> str:
        """Genera el recibo_snapshot incluyendo pagador real, monto total, saldo y pasajeros."""
        habs = viaje_data.get("habitaciones_del_viaje") or []
        hab_objetivo = viaje_data.get("hab_objetivo") or (habs[0] if habs else {})
        g_info = viaje_data.get("g_info") or {}

        titular_hab = hab_objetivo.get("titular") or nombre_pagador_real or "Cliente"
        pagador_final = (nombre_pagador_real or titular_hab).strip()
        if pagador_final.lower() != titular_hab.strip().lower():
            bloque_titular = f"Titular: {pagador_final} (Hab. {titular_hab})"
        else:
            bloque_titular = f"Titular: {pagador_final}"

        nom_grupo = g_info.get("nombre_grupo") or ""
        hotel = hab_objetivo.get("hotel") or g_info.get("hotel") or hab_objetivo.get("destino") or ""
        hotel_txt = f"{nom_grupo} ({hotel})" if nom_grupo and hotel else (nom_grupo or hotel or "Hotel por confirmar")

        f_in_db = hab_objetivo.get("fecha_entrada") or g_info.get("fecha_entrada")
        f_out_db = hab_objetivo.get("fecha_salida") or g_info.get("fecha_salida")
        f_in = Utilidades.db_to_str_date(f_in_db) if f_in_db else ""
        f_out = Utilidades.db_to_str_date(f_out_db) if f_out_db else ""
        f_viaje = f"Del {f_in} al {f_out}" if f_in and f_out else (f_in or "Fechas por confirmar")

        if aplicar_consolidado and len(habs) > 1:
            saldo_previo = sum((Moneda.a_decimal(h.get("saldo_pendiente")) for h in habs), Decimal("0.00"))
            habs_para_pax = habs
        else:
            saldo_previo = Moneda.a_decimal(hab_objetivo.get("saldo_pendiente"))
            habs_para_pax = [hab_objetivo]

        saldo_post = max(Decimal("0.00"), saldo_previo - monto_exacto)
        pax_txt = Utilidades.calcular_texto_pasajeros(habs_para_pax)

        reserva_str = f"{bloque_titular} | {hotel_txt} | Viaje: {f_viaje} | Pax: {pax_txt}"
        return json.dumps(
            {
                "reserva_str": reserva_str,
                "monto_total": f"{monto_exacto:.2f}",
                "saldo_pdt": f"{saldo_post:.2f}",
                "asesor": asesor_recibo,
                "pagador_nombre": pagador_final,
                "id_hab_objetivo": hab_objetivo.get("id"),
                "modo_consolidado": bool(aplicar_consolidado),
            },
            ensure_ascii=False,
        )

    @classmethod
    def registrar_ingreso_transaccional(
        cls,
        monto: Decimal,
        forma_pago: str,
        fecha_db: str,
        concepto: str,
        es_extraordinario: bool,
        viaje_data: dict = None
    ) -> str:
        if es_extraordinario and not SessionManager.es_admin():
            raise PermisoDenegadoError("Solo un Administrador puede registrar ingresos extraordinarios.")

        folio = Utilidades.generar_folio_inteligente("Ingreso")
        monto_exacto = Moneda.a_decimal(monto)

        if es_extraordinario:
            params = {
                "p_folio": folio,
                "p_monto": str(monto_exacto),
                "p_forma_pago": forma_pago,
                "p_fecha": fecha_db,
                "p_concepto": concepto,
                "p_es_extraordinario": True,
            }
            cls._ejecutar_seguro(supabase.rpc("rpc_registrar_ingreso", params))
            CacheManager.invalidar_todo_operativo()
            return folio

        viaje_data = viaje_data or {}
        aplicar_consolidado = bool(viaje_data.get("aplicar_consolidado", False))
        id_hab_objetivo = int(viaje_data["id_hab_principal"])
        habs_todas = viaje_data.get("habitaciones_del_viaje") or []

        if aplicar_consolidado and len(habs_todas) > 1:
            ids_habitaciones = [id_hab_objetivo] + [
                int(h["id"]) for h in habs_todas if int(h["id"]) != id_hab_objetivo
            ]
        else:
            ids_habitaciones = [id_hab_objetivo]

        hab_obj_dict = next((h for h in habs_todas if int(h["id"]) == id_hab_objetivo), habs_todas[0] if habs_todas else {})
        asesor_recibo = (
            SessionManager.nombre_asesor
            if SessionManager.es_asesor()
            else (hab_obj_dict.get("asesor") or "")
        )

        id_cliente_pagador = (
            viaje_data.get("id_cliente_pagador")
            or viaje_data.get("id_payer")
            or hab_obj_dict.get("id_cliente")
        )
        nombre_pagador_real = (
            viaje_data.get("nombre_pagador_real")
            or viaje_data.get("nombre_payer")
            or hab_obj_dict.get("titular")
            or ""
        )

        snapshot_json = cls._construir_snapshot_recibo(
            viaje_data={**viaje_data, "hab_objetivo": hab_obj_dict},
            monto_exacto=monto_exacto,
            asesor_recibo=asesor_recibo,
            nombre_pagador_real=nombre_pagador_real,
            aplicar_consolidado=aplicar_consolidado,
        )

        params = {
            "p_folio": folio,
            "p_monto": str(monto_exacto),
            "p_forma_pago": forma_pago,
            "p_fecha": fecha_db,
            "p_concepto": concepto,
            "p_es_extraordinario": False,
            "p_id_hab_principal": id_hab_objetivo,
            "p_id_grupo": int(viaje_data["id_grupo"]) if viaje_data.get("id_grupo") else None,
            "p_ids_habitaciones": ids_habitaciones,
            "p_id_cliente_payer": int(id_cliente_pagador) if id_cliente_pagador else None,
            "p_asesor": asesor_recibo,
            "p_recibo_snapshot": snapshot_json,
        }

        try:
            cls._ejecutar_seguro(supabase.rpc("rpc_registrar_ingreso", params))
        except Exception as e:
            if "p_recibo_snapshot" in str(e).lower() or "function" in str(e).lower():
                params_legacy = {k: v for k, v in params.items() if k != "p_recibo_snapshot"}
                cls._ejecutar_seguro(supabase.rpc("rpc_registrar_ingreso", params_legacy))
                try:
                    supabase.table("pagos").update({"recibo_snapshot": snapshot_json}).eq("folio", folio).execute()
                except Exception:
                    pass
            else:
                raise

        if cls._soporta_cliente_pagador and id_cliente_pagador:
            try:
                supabase.table("pagos").update({"id_cliente_pagador": int(id_cliente_pagador)}).eq("folio", folio).execute()
            except Exception as e_col:
                if cls._es_error_columna_o_relacion(e_col, "id_cliente_pagador"):
                    cls._soporta_cliente_pagador = False

        if forma_pago == "Saldo a Favor" and id_cliente_pagador:
            Utilidades.registrar_movimiento_saldo_favor(
                int(id_cliente_pagador),
                float(-monto_exacto),
                f"Pago de reserva con Monedero (Folio {folio})"
            )

        CacheManager.invalidar_todo_operativo()
        return folio

    @classmethod
    def listar_operadoras(cls) -> list:
        try:
            res = cls._ejecutar_seguro(supabase.table("operadoras").select("nombre"))
            nombres = [r["nombre"] for r in (res.data or []) if r.get("nombre")]
            return nombres if nombres else ["Generica"]
        except Exception:
            return ["Generica"]

    @classmethod
    def obtener_info_operadora_reserva(cls, id_hab=None, id_grupo=None) -> dict:
        if id_hab:
            res = cls._ejecutar_seguro(
                supabase.table("habitaciones").select("titular, operadora, id_grupo").eq("id", id_hab)
            )
            if res.data:
                d = res.data[0]
                return {
                    "etiqueta": f"Asignando costo a: {d.get('titular')}\nOperadora/Prov: {d.get('operadora') or 'No asignada'}",
                    "operadora": d.get("operadora"),
                    "id_grupo": d.get("id_grupo"),
                }
        elif id_grupo:
            res = cls._ejecutar_seguro(
                supabase.table("grupos").select("nombre_grupo, operadora").eq("id", id_grupo)
            )
            if res.data:
                d = res.data[0]
                return {
                    "etiqueta": f"Grupo: {d.get('nombre_grupo')}\nOperadora: {d.get('operadora') or 'No asignada'}",
                    "operadora": d.get("operadora"),
                    "id_grupo": id_grupo,
                }
        return {"etiqueta": "", "operadora": None, "id_grupo": id_grupo}

    @classmethod
    def registrar_egreso(
        cls,
        monto: Decimal,
        forma_pago: str,
        fecha_db: str,
        concepto: str,
        operadora_nombre: str,
        es_extraordinario: bool,
        id_hab: int = None,
        id_grupo: int = None
    ) -> str:
        if not SessionManager.es_admin():
            raise PermisoDenegadoError("Solo el Administrador tiene autorización para registrar egresos de agencia.")

        monto_exacto = Moneda.a_decimal(monto)
        folio = Utilidades.generar_folio_inteligente("Egreso")

        res_op = cls._ejecutar_seguro(
            supabase.table("operadoras").select("id").eq("nombre", operadora_nombre)
        )
        id_ope = res_op.data[0]["id"] if res_op.data else None

        if es_extraordinario:
            payload = {
                "folio": folio,
                "tipo": "Egreso",
                "modalidad": "Extraordinario",
                "id_operadora": id_ope,
                "concepto": concepto,
                "cantidad": str(monto_exacto),
                "fecha": fecha_db,
                "forma_pago": forma_pago,
            }
        else:
            id_grupo_final = id_grupo
            if id_hab and not id_grupo_final:
                info = cls.obtener_info_operadora_reserva(id_hab=id_hab)
                id_grupo_final = info.get("id_grupo")
            modalidad = "Grupal" if id_grupo_final else ("Individual" if id_hab else "General")
            payload = {
                "folio": folio,
                "tipo": "Egreso",
                "modalidad": modalidad,
                "id_habitacion": id_hab,
                "id_grupo": id_grupo_final,
                "id_operadora": id_ope,
                "concepto": concepto,
                "cantidad": str(monto_exacto),
                "fecha": fecha_db,
                "forma_pago": forma_pago,
            }

        cls._ejecutar_seguro(supabase.table("pagos").insert(payload))
        CacheManager.invalidar_todo_operativo()
        return folio

    @classmethod
    def eliminar_movimiento_transaccional(cls, folio: str, asesor_propietario: str = ""):
        if not SessionManager.es_admin() and asesor_propietario and asesor_propietario != SessionManager.nombre_asesor:
            raise PermisoDenegadoError("No tienes permisos para eliminar transacciones de otro asesor.")

        grupos_afectados = set()
        try:
            res_p = cls._ejecutar_seguro(
                supabase.table("pagos").select("id_grupo").eq("folio", folio)
            )
            for r in (res_p.data or []):
                if r.get("id_grupo"):
                    grupos_afectados.add(r["id_grupo"])
        except Exception:
            pass

        cls._ejecutar_seguro(supabase.rpc("eliminar_pago_transaccional_rpc", {"p_folio": str(folio)}))

        for gid in grupos_afectados:
            try:
                Utilidades.sincronizar_descuentos_grupo(gid)
            except Exception:
                pass

        CacheManager.invalidar_todo_operativo()

    @classmethod
    def eliminar_entidad_operativa(cls, tipo: str, entidad_id: int) -> dict:
        res = cls._ejecutar_seguro(
            supabase.rpc("eliminar_entidad_operativa_rpc", {"p_tipo": tipo, "p_id": int(entidad_id)})
        )
        data = res.data if isinstance(res.data, dict) else {}
        grupos_afectados = data.get("grupos_afectados") or []
        for gid in grupos_afectados:
            if gid:
                try:
                    Utilidades.sincronizar_descuentos_grupo(gid)
                except Exception:
                    pass
        CacheManager.invalidar_todo_operativo()
        return data

    @classmethod
    def obtener_datos_recibo_por_folio(cls, folio: str):
        res = cls._ejecutar_seguro(supabase.table("pagos").select("id").eq("folio", folio).limit(1))
        if res.data:
            return res.data[0]["id"]
        return None

    @classmethod
    def construir_recibo_pdf(cls, id_pago: int) -> str:
        res_p = cls._ejecutar_seguro(supabase.table("pagos").select("*").eq("id", id_pago))
        if not res_p.data:
            raise ReglaNegocioFinanzasError("No se encontró el registro del pago.")
        pago_data = res_p.data[0]

        folio = pago_data.get("folio")
        f_pago_db = pago_data.get("fecha") or ""
        f_pago = Utilidades.db_to_str_date(f_pago_db) if "-" in f_pago_db else f_pago_db
        monto_dec = Moneda.a_decimal(pago_data.get("cantidad"))
        concepto = pago_data.get("concepto")
        forma = pago_data.get("forma_pago")
        id_hab = pago_data.get("id_habitacion")
        id_cli_pagador = pago_data.get("id_cliente_pagador")
        snapshot_str = pago_data.get("recibo_snapshot")

        # Sumar todas las partidas del mismo folio (cuentas agrupadas divididas en varias habitaciones)
        filas_mismo_folio = []
        if folio:
            try:
                res_folio = cls._ejecutar_seguro(
                    supabase.table("pagos")
                    .select("id, id_habitacion, cantidad, recibo_snapshot")
                    .eq("folio", folio)
                    .eq("tipo", "Ingreso")
                )
                filas_mismo_folio = res_folio.data or []
                if filas_mismo_folio:
                    monto_dec = sum(
                        (Moneda.a_decimal(r.get("cantidad")) for r in filas_mismo_folio),
                        Decimal("0.00"),
                    )
                    if not snapshot_str:
                        snapshot_str = next(
                            (r.get("recibo_snapshot") for r in filas_mismo_folio if r.get("recibo_snapshot")),
                            None,
                        )
            except Exception:
                pass

        monto = float(monto_dec)

        def resolver_telefono_asesor(nombre_as):
            nom_limpio = (nombre_as or "").strip().lower()
            try:
                res_ase = cls._ejecutar_seguro(supabase.table("asesores").select("nombre, telefono"))
                for a in (res_ase.data or []):
                    if (a.get("nombre") or "").strip().lower() == nom_limpio:
                        tel = (a.get("telefono") or "").strip()
                        if tel and tel.lower() != "por asignar":
                            return tel
            except Exception:
                pass
            return "Por asignar"

        if snapshot_str:
            snap = json.loads(snapshot_str)
            reserva_str = snap.get("reserva_str", "")
            asesor = snap.get("asesor", "")
            saldo_pdt = float(Moneda.a_decimal(snap.get("saldo_pdt")))

            if snap.get("monto_total") is not None:
                monto_snap = float(Moneda.a_decimal(snap.get("monto_total")))
                if monto_snap > monto:
                    monto = monto_snap

            if "Fechas por confirmar" in reserva_str and id_hab:
                res_h = cls._ejecutar_seguro(
                    supabase.table("habitaciones")
                    .select("fecha_entrada, fecha_salida, id_grupo, grupos(fecha_entrada, fecha_salida)")
                    .eq("id", id_hab)
                )
                if res_h.data:
                    hd = res_h.data[0]
                    grp = hd.get("grupos") or {}
                    f_in_db = hd.get("fecha_entrada") or grp.get("fecha_entrada")
                    f_out_db = hd.get("fecha_salida") or grp.get("fecha_salida")
                    if f_in_db and f_out_db:
                        f_in = Utilidades.db_to_str_date(f_in_db)
                        f_out = Utilidades.db_to_str_date(f_out_db)
                        reserva_str = reserva_str.replace("Fechas por confirmar", f"Del {f_in} al {f_out}")
        else:
            if not id_hab:
                return None

            ids_habs_folio = [id_hab]
            if filas_mismo_folio:
                encontrados = [r["id_habitacion"] for r in filas_mismo_folio if r.get("id_habitacion")]
                if encontrados:
                    ids_habs_folio = list(dict.fromkeys(encontrados))

            res_h = cls._ejecutar_seguro(
                supabase.table("habitaciones")
                .select(
                    "id, titular, hotel, fecha_entrada, fecha_salida, acompanantes, juniors, menores, infantes, "
                    "tipo_transporte, saldo_pendiente, asesor, id_grupo, id_cliente_responsable, "
                    "grupos(nombre_grupo, fecha_entrada, fecha_salida)"
                )
                .in_("id", ids_habs_folio)
            )
            if not res_h.data:
                return None

            hab_data = next((h for h in res_h.data if h["id"] == id_hab), res_h.data[0])
            g = hab_data.get("grupos") or {}
            tit = hab_data.get("titular") or ""

            pagador_nombre = tit
            if id_cli_pagador:
                try:
                    res_cp = cls._ejecutar_seguro(
                        supabase.table("clientes").select("nombre").eq("id", id_cli_pagador)
                    )
                    if res_cp.data and res_cp.data[0].get("nombre"):
                        nom_cp = res_cp.data[0]["nombre"].strip()
                        pagador_nombre = f"{nom_cp} (Hab. {tit})" if nom_cp.lower() != tit.strip().lower() else nom_cp
                except Exception:
                    pass

            hotel = hab_data.get("hotel") or ""
            nom_grupo = g.get("nombre_grupo") or ""
            asesor = hab_data.get("asesor") or ""
            f_in_db = hab_data.get("fecha_entrada") or g.get("fecha_entrada")
            f_out_db = hab_data.get("fecha_salida") or g.get("fecha_salida")

            saldo_pdt = float(
                sum((Moneda.a_decimal(h.get("saldo_pendiente")) for h in res_h.data), Decimal("0.00"))
            )
            pax_txt = Utilidades.calcular_texto_pasajeros(res_h.data)

            f_in = Utilidades.db_to_str_date(f_in_db) if f_in_db else ""
            f_out = Utilidades.db_to_str_date(f_out_db) if f_out_db else ""
            f_viaje = f"Del {f_in} al {f_out}" if f_in and f_out else (f_in or "Fechas por confirmar")
            hotel_txt = f"{nom_grupo} ({hotel})" if nom_grupo and hotel else (nom_grupo or hotel or "Hotel por confirmar")
            reserva_str = f"Titular: {pagador_nombre} | {hotel_txt} | Viaje: {f_viaje} | Pax: {pax_txt}"

        tel_asesor = resolver_telefono_asesor(asesor)
        try:
            return Utilidades.generar_recibo_pdf(
                folio, f_pago, reserva_str, monto, concepto, forma, saldo_pdt, asesor, tel_asesor
            )
        except TypeError:
            return Utilidades.generar_recibo_pdf(
                folio, f_pago, reserva_str, monto, concepto, forma, saldo_pdt, asesor
            )