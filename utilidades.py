# utilidades.py
import sqlite3
import os
import sys
import logging
import traceback
import jinja2
import pdfkit
import qrcode
import tkinter.messagebox as mb
from datetime import datetime, timedelta
from base_datos import supabase

# ----------------------------------------------------------------------
# LOGGING A ARCHIVO
# ----------------------------------------------------------------------
try:
    logging.basicConfig(
        filename='utilidades_error.log',
        level=logging.ERROR,
        format='%(asctime)s | %(levelname)s | %(message)s',
        encoding='utf-8'
    )
except Exception:
    pass


def _log_error(msg):
    """Registra errores en log y consola de forma segura."""
    try:
        logging.error(msg)
    except Exception:
        pass
    try:
        print(f"[ERROR] {msg}")
    except UnicodeEncodeError:
        print("[ERROR] (mensaje no imprimible en consola)")


class Utilidades:

    # ==================================================================
    # NIVELES Y PUNTOS (JARAPOINTS)
    # ==================================================================

    @staticmethod
    def calcular_nivel_lealtad(puntos_historicos):
        if puntos_historicos <= 60: return 'Bronce'
        elif puntos_historicos <= 130: return 'Plata'
        elif puntos_historicos <= 320: return 'Oro'
        elif puntos_historicos <= 700: return 'Platino'
        else: return 'Diamante'

    @staticmethod
    def registrar_movimiento_puntos(id_cliente, cantidad, motivo, fecha_movimiento=None, id_habitacion=None):
        if cantidad == 0: return
        try:
            if not fecha_movimiento:
                fecha_movimiento = datetime.now().strftime("%Y-%m-%d")

            payload = {
                "id_cliente": id_cliente,
                "cantidad": cantidad,
                "motivo": motivo,
                "fecha_registro": fecha_movimiento
            }
            if id_habitacion is not None:
                payload["id_habitacion"] = id_habitacion

            supabase.table("historial_puntos").insert(payload).execute()

            res = supabase.table("clientes").select("puntos, puntos_historicos, fecha_registro").eq("id", id_cliente).execute()
            if res.data:
                cli = res.data[0]
                puntos_actuales = int(cli.get('puntos') or 0)
                historicos_actuales = int(cli.get('puntos_historicos') or 0)
                fecha_reg_actual = cli.get('fecha_registro')

                nuevos_puntos = max(0, puntos_actuales + cantidad)
                nuevos_historicos = max(0, historicos_actuales + cantidad if cantidad > 0 else historicos_actuales)
                nuevo_nivel = Utilidades.calcular_nivel_lealtad(nuevos_historicos)

                datos_update = {
                    "puntos": nuevos_puntos,
                    "puntos_historicos": nuevos_historicos,
                    "nivel_calculado": nuevo_nivel
                }
                if not fecha_reg_actual and cantidad > 0:
                    datos_update["fecha_registro"] = fecha_movimiento
                supabase.table("clientes").update(datos_update).eq("id", id_cliente).execute()
        except Exception as e:
            _log_error(f"registrar_movimiento_puntos: {e}")

    @staticmethod
    def degradar_nivel_vencido(nivel_actual):
        jerarquia = ["Bronce", "Plata", "Oro", "Platino", "Diamante"]
        if nivel_actual not in jerarquia or nivel_actual == "Bronce": return "Bronce"
        return jerarquia[jerarquia.index(nivel_actual) - 1]

    # ==================================================================
    # MONEDERO / SALDO A FAVOR (REFERIDOS_ACUMULADO)
    # ==================================================================

    @staticmethod
    def registrar_movimiento_saldo_favor(id_cliente, cantidad, motivo, id_referido_ledger=None):
        if abs(cantidad) < 0.01: return
        fecha_actual = datetime.now().strftime("%Y-%m-%d")
        try:
            res_c = supabase.table("clientes").select("saldo_favor, referidos_acumulado").eq("id", id_cliente).execute()
            if not res_c.data:
                return

            s_fav = float(res_c.data[0].get('saldo_favor', 0.0) or 0.0)
            r_acum = float(res_c.data[0].get('referidos_acumulado', 0.0) or 0.0)
            nuevo_saldo = max(0.0, s_fav + cantidad)
            nuevo_acum = max(0.0, r_acum + cantidad if cantidad > 0 else r_acum + cantidad)

            supabase.table("clientes").update({
                "saldo_favor": nuevo_saldo,
                "referidos_acumulado": nuevo_acum
            }).eq("id", id_cliente).execute()

            if cantidad > 0:
                tipo = "Credito"
            elif "Reversion" in motivo or "reversion" in motivo.lower():
                tipo = "Reversion"
            else:
                tipo = "Debito"

            payload_hist = {
                "id_cliente": id_cliente,
                "cantidad": cantidad,
                "concepto": motivo,
                "fecha": fecha_actual,
                "tipo": tipo
            }
            if id_referido_ledger is not None:
                payload_hist["id_referido_ledger"] = id_referido_ledger

            try:
                supabase.table("historial_saldo_favor").insert(payload_hist).execute()
            except Exception as e_hist:
                _log_error(f"registrar_movimiento_saldo_favor (historial): {e_hist}")

        except Exception as e:
            _log_error(f"registrar_movimiento_saldo_favor: {e}")

    # ==================================================================
    # CÁLCULOS OFICIALES DE REFERIDOS (EMPIRE VISION)
    # ==================================================================

    @staticmethod
    def calcular_descuento_interno_grupo(num_habitaciones_referidas, tarifa_adulto_grupo, costo_transporte_grupo=0.0):
        """
        DESCUENTO INTERNO GRUPAL:
        Aplica ÚNICAMENTE si el referente viaja en el grupo.
        Base: 1 persona adulta (tarifa_adulto - costo_transporte).
        - 3 a 5 habs: 15%
        - 6 a 10 habs: 50%
        - 11 a 14 habs: 75%
        - 15+ habs: 100%
        """
        base_neta = max(0.0, float(tarifa_adulto_grupo or 0.0) - float(costo_transporte_grupo or 0.0))
        pct = 0
        if 3 <= num_habitaciones_referidas <= 5: pct = 15
        elif 6 <= num_habitaciones_referidas <= 10: pct = 50
        elif 11 <= num_habitaciones_referidas <= 14: pct = 75
        elif num_habitaciones_referidas >= 15: pct = 100
        return base_neta * (pct / 100.0), pct

    @staticmethod
    def calcular_saldo_favor_externo(id_referente, costo_nueva_reserva):
        """
        SALDO A FAVOR EXTERNO (Monedero):
        Escala móvil de 365 días NO retroactiva:
        - Socio Plata (0 a $50,000): 2.0%
        - Socio Oro ($50,001 a $200,000): 2.75%
        - Socio Platino (> $200,000): 3.5%
        Calcula por tramos la reserva entrante sin alterar liquidaciones pasadas.
        """
        costo_nueva = max(0.0, float(costo_nueva_reserva or 0.0))
        if costo_nueva <= 0.0:
            return 0.0, 2.0

        fecha_limite = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        try:
            res = supabase.table("referidos_ledger").select("valor_base") \
                .eq("id_referente", id_referente).gte("fecha", fecha_limite).execute()
            acumulado_previo = sum(float(r.get('valor_base', 0.0) or 0.0) for r in (res.data or []))
        except Exception:
            acumulado_previo = 0.0

        a_ini = acumulado_previo
        a_fin = acumulado_previo + costo_nueva

        tramo1 = max(0.0, min(a_fin, 50000.0) - max(a_ini, 0.0))
        tramo2 = max(0.0, min(a_fin, 200000.0) - max(a_ini, 50000.0))
        tramo3 = max(0.0, a_fin - max(a_ini, 200000.0))

        comision_total = (tramo1 * 0.02) + (tramo2 * 0.0275) + (tramo3 * 0.035)
        pct_efectivo = round((comision_total / costo_nueva) * 100.0, 2) if costo_nueva > 0 else 2.0

        return comision_total, pct_efectivo

    # ==================================================================
    # ALGORITMO FINANCIERO: PLAN DE PAGOS POR FRECUENCIA
    # ==================================================================

    @staticmethod
    def calcular_plan_pagos(saldo_pendiente, fecha_inicio_str, fecha_limite_str, frecuencia="Quincenal"):
        saldo = max(0.0, float(saldo_pendiente or 0.0))
        f_ini = Utilidades.str_to_date(fecha_inicio_str) or datetime.now().date()
        f_lim = Utilidades.str_to_date(fecha_limite_str) or (f_ini + timedelta(days=30))

        if f_lim <= f_ini:
            f_lim = f_ini + timedelta(days=7)

        dias_disponibles = max(1, (f_lim - f_ini).days)

        frec = str(frecuencia or "Único / Al Límite").strip()
        if frec == "Semanal":
            intervalo = 7
            num_periodos = max(1, dias_disponibles // 7)
        elif frec == "Quincenal":
            intervalo = 15
            num_periodos = max(1, dias_disponibles // 15)
        elif frec == "Mensual":
            intervalo = 30
            num_periodos = max(1, dias_disponibles // 30)
        else:
            intervalo = dias_disponibles
            num_periodos = 1

        cuota_sugerida = round(saldo / num_periodos, 2) if num_periodos > 0 else saldo
        fecha_proximo_pago = f_ini + timedelta(days=intervalo)
        if fecha_proximo_pago > f_lim:
            fecha_proximo_pago = f_lim

        return cuota_sugerida, num_periodos, fecha_proximo_pago, intervalo

    # ==================================================================
    # SINCRONIZACIÓN Y REVERSIBILIDAD DE REFERIDOS
    # ==================================================================

    @staticmethod
    def sincronizar_descuentos_grupo(id_grupo):
        if not id_grupo:
            return
        try:
            res_todas = supabase.table("habitaciones").select("*").eq("id_grupo", id_grupo).execute()
            if not res_todas.data:
                Utilidades._revertir_referidos_grupo(id_grupo, [])
                return
            habitaciones = res_todas.data

            res_g = supabase.table("grupos").select("tarifa_adulto, costo_transporte").eq("id", id_grupo).execute()
            g_info = res_g.data[0] if res_g.data else {}
            tarifa_adulto_grupo = float(g_info.get("tarifa_adulto", 0.0) or 0.0)
            costo_transporte_grupo = float(g_info.get("costo_transporte", 0.0) or 0.0)

            Utilidades._revertir_referidos_grupo(id_grupo, habitaciones)

            conteo_habs_ref = {}
            for h in habitaciones:
                ref = h.get('id_referente')
                cli = h.get('id_cliente')
                if ref and ref != cli:
                    conteo_habs_ref[ref] = conteo_habs_ref.get(ref, 0) + 1

            clientes_viajando = {h.get('id_cliente') for h in habitaciones if h.get('id_cliente')}
            referentes_internos = set(conteo_habs_ref.keys()).intersection(clientes_viajando)
            referentes_externos = set(conteo_habs_ref.keys()) - clientes_viajando

            for ref_id in referentes_internos:
                num_ref = conteo_habs_ref[ref_id]
                desc_monto, desc_pct = Utilidades.calcular_descuento_interno_grupo(
                    num_ref, tarifa_adulto_grupo, costo_transporte_grupo
                )
                if desc_monto <= 0:
                    continue

                hab_ref = next((h for h in habitaciones if h.get('id_cliente') == ref_id), None)
                if not hab_ref:
                    continue

                id_hab = hab_ref['id']
                costo_base = float(hab_ref.get('costo_habitacion', 0.0) or 0.0)
                costo_total_hab = costo_base + float(hab_ref.get('costo_transporte', 0.0) or 0.0)

                res_pagos = supabase.table("pagos").select("cantidad").eq("tipo", "Ingreso").eq("id_habitacion", id_hab).execute()
                abonado_real = sum(float(p['cantidad'] or 0.0) for p in (res_pagos.data or []))

                saldo_matematico = costo_total_hab - desc_monto - abonado_real
                saldo_nuevo = max(0.0, saldo_matematico)

                txt_pct = f" (Desc. {desc_pct}%)" if desc_monto > 0 else ""
                estatus_nuevo = f"${saldo_nuevo:,.2f} Pdt.{txt_pct}" if saldo_nuevo > 0 else f"Liquidado{txt_pct}"

                upd_payload = {
                    "monto_abonado": abonado_real,
                    "saldo_pendiente": saldo_nuevo,
                    "estado_pago": estatus_nuevo
                }
                try:
                    upd_con_desc = {**upd_payload, "descuento_referidos": desc_monto}
                    supabase.table("habitaciones").update(upd_con_desc).eq("id", id_hab).execute()
                except Exception:
                    supabase.table("habitaciones").update(upd_payload).eq("id", id_hab).execute()

                excedente = abs(saldo_matematico) if saldo_matematico < 0 else 0.0
                if excedente > 0.01:
                    Utilidades.registrar_movimiento_saldo_favor(
                        ref_id, excedente, f"Excedente de descuento interno (Grupo {id_grupo})"
                    )

            for referrer in referentes_externos:
                habs_de_este_ref = [h for h in habitaciones if h.get('id_referente') == referrer]
                for h_ext in habs_de_este_ref:
                    c_hab = float(h_ext.get('costo_habitacion', 0.0) or 0.0) + float(h_ext.get('costo_transporte', 0.0) or 0.0)
                    monto_ganado, pct = Utilidades.calcular_saldo_favor_externo(referrer, c_hab)

                    res_led = supabase.table("referidos_ledger").insert({
                        "id_referente": referrer,
                        "id_habitacion_nueva": h_ext['id'],
                        "monto_generado": monto_ganado,
                        "saldo_otorgado": monto_ganado,
                        "fecha": datetime.now().strftime("%Y-%m-%d"),
                        "valor_base": c_hab,
                        "porcentaje_aplicado": pct
                    }).execute()

                    ledger_id = res_led.data[0].get('id') if res_led.data else None
                    Utilidades.registrar_movimiento_saldo_favor(
                        referrer, monto_ganado,
                        f"Comisión referido grupal ({pct}%)",
                        id_referido_ledger=ledger_id
                    )

            for h in habitaciones:
                ref = h.get('id_referente')
                cli = h.get('id_cliente')
                if ref and ref != cli:
                    Utilidades.registrar_movimiento_puntos(
                        ref, 10, "Bono Referido", id_habitacion=h['id']
                    )

        except Exception:
            _log_error(f"sincronizar_descuentos_grupo:\n{traceback.format_exc()}")

    @staticmethod
    def _revertir_referidos_grupo(id_grupo, habitaciones):
        ids_hab = [h['id'] for h in habitaciones if h.get('id')]
        if not ids_hab:
            return

        for hab in habitaciones:
            desc_prev = float(hab.get('descuento_referidos', 0.0) or 0.0)
            if desc_prev > 0.0:
                costo_total = float(hab.get('costo_habitacion', 0.0) or 0.0) + float(hab.get('costo_transporte', 0.0) or 0.0)
                abono_real = float(hab.get('monto_abonado', 0.0) or 0.0)
                excedente_previo = max(0.0, desc_prev - (costo_total - abono_real))
                if excedente_previo > 0.01 and hab.get('id_cliente'):
                    Utilidades.registrar_movimiento_saldo_favor(
                        hab['id_cliente'], -excedente_previo,
                        "Reversión de excedente interno (Grupo)"
                    )
                try:
                    supabase.table("habitaciones").update({"descuento_referidos": 0.0}).eq("id", hab['id']).execute()
                except Exception:
                    pass
                hab['descuento_referidos'] = 0.0

        try:
            res_led = supabase.table("referidos_ledger").select("id, id_referente, monto_generado").in_("id_habitacion_nueva", ids_hab).execute()
            if res_led.data:
                for led in res_led.data:
                    monto = float(led.get('monto_generado', 0.0) or 0.0)
                    if monto > 0:
                        Utilidades.registrar_movimiento_saldo_favor(
                            led['id_referente'], -monto,
                            "Reversión de comisión por referido grupal",
                            id_referido_ledger=led.get('id')
                        )
                supabase.table("referidos_ledger").delete().in_("id", [l['id'] for l in res_led.data]).execute()
        except Exception as e:
            _log_error(f"_revertir_referidos_grupo ledger: {e}")

        try:
            res_p = supabase.table("historial_puntos").select("id, id_cliente, cantidad").eq("motivo", "Bono Referido").in_("id_habitacion", ids_hab).execute()
            if res_p.data:
                ajustes = {}
                for p in res_p.data:
                    ajustes[p['id_cliente']] = ajustes.get(p['id_cliente'], 0) + int(p['cantidad'] or 0)
                for cli_id, pts in ajustes.items():
                    res_c = supabase.table("clientes").select("puntos, puntos_historicos").eq("id", cli_id).execute()
                    if res_c.data:
                        nuevos_p = max(0, int(res_c.data[0].get("puntos") or 0) - pts)
                        nuevos_hist = max(0, int(res_c.data[0].get("puntos_historicos") or 0) - pts)
                        nivel = Utilidades.calcular_nivel_lealtad(nuevos_hist)
                        supabase.table("clientes").update({
                            "puntos": nuevos_p,
                            "puntos_historicos": nuevos_hist,
                            "nivel_calculado": nivel
                        }).eq("id", cli_id).execute()
                supabase.table("historial_puntos").delete().in_("id", [p['id'] for p in res_p.data]).execute()
        except Exception as e:
            _log_error(f"_revertir_referidos_grupo puntos: {e}")

    @staticmethod
    def revertir_referido_habitacion(id_habitacion):
        if not id_habitacion:
            return
        try:
            res_led = supabase.table("referidos_ledger").select("id, id_referente, monto_generado").eq("id_habitacion_nueva", id_habitacion).execute()
            for led in (res_led.data or []):
                monto = float(led.get('monto_generado', 0.0) or 0.0)
                if monto > 0:
                    Utilidades.registrar_movimiento_saldo_favor(
                        led['id_referente'], -monto,
                        "Reversión comisión por habitación desvinculada/eliminada",
                        id_referido_ledger=led.get('id')
                    )
            if res_led.data:
                supabase.table("referidos_ledger").delete().eq("id_habitacion_nueva", id_habitacion).execute()

            res_p = supabase.table("historial_puntos").select("id, id_cliente, cantidad").eq("motivo", "Bono Referido").eq("id_habitacion", id_habitacion).execute()
            for p in (res_p.data or []):
                cli_id = p.get('id_cliente')
                pts = int(p.get('cantidad') or 0)
                res_c = supabase.table("clientes").select("puntos, puntos_historicos").eq("id", cli_id).execute()
                if res_c.data:
                    nuevos_p = max(0, int(res_c.data[0].get('puntos') or 0) - pts)
                    nuevos_hist = max(0, int(res_c.data[0].get('puntos_historicos') or 0) - pts)
                    nivel = Utilidades.calcular_nivel_lealtad(nuevos_hist)
                    supabase.table("clientes").update({
                        "puntos": nuevos_p,
                        "puntos_historicos": nuevos_hist,
                        "nivel_calculado": nivel
                    }).eq("id", cli_id).execute()
            if res_p.data:
                supabase.table("historial_puntos").delete().eq("motivo", "Bono Referido").eq("id_habitacion", id_habitacion).execute()
        except Exception as e:
            _log_error(f"revertir_referido_habitacion: {e}")

    @staticmethod
    def procesar_referido_externo(id_referente, id_habitacion_nueva):
        try:
            res_hab = supabase.table("habitaciones").select("costo_habitacion, costo_transporte, id_cliente").eq("id", id_habitacion_nueva).execute()
            if not res_hab.data:
                return
            h = res_hab.data[0]
            if h.get('id_cliente') == id_referente:
                return

            costo_total = float(h.get('costo_habitacion', 0.0) or 0.0) + float(h.get('costo_transporte', 0.0) or 0.0)
            saldo_ganado, pct = Utilidades.calcular_saldo_favor_externo(id_referente, costo_total)

            res_led = supabase.table("referidos_ledger").select("id").eq("id_referente", id_referente).eq("id_habitacion_nueva", id_habitacion_nueva).execute()
            if not res_led.data:
                res_ins = supabase.table("referidos_ledger").insert({
                    "id_referente": id_referente,
                    "id_habitacion_nueva": id_habitacion_nueva,
                    "monto_generado": saldo_ganado,
                    "saldo_otorgado": saldo_ganado,
                    "fecha": datetime.now().strftime("%Y-%m-%d"),
                    "valor_base": costo_total,
                    "porcentaje_aplicado": pct
                }).execute()

                ledger_id = res_ins.data[0]['id'] if res_ins.data else None
                Utilidades.registrar_movimiento_saldo_favor(
                    id_referente, saldo_ganado,
                    f"Comisión reserva individual ({pct}%)",
                    id_referido_ledger=ledger_id
                )

            res_pts = supabase.table("historial_puntos").select("id").eq("motivo", "Bono Referido").eq("id_habitacion", id_habitacion_nueva).execute()
            if not res_pts.data:
                Utilidades.registrar_movimiento_puntos(
                    id_referente, 10, "Bono Referido", id_habitacion=id_habitacion_nueva
                )
        except Exception as e:
            _log_error(f"procesar_referido_externo: {e}")

    # ==================================================================
    # CONTEO DE PASAJEROS PARA RECIBOS (INDIVIDUALES Y AGRUPADAS)
    # ==================================================================

    @staticmethod
    def calcular_texto_pasajeros(habs_lista):
        """
        Cuenta los pasajeros de una o varias habitaciones (cuentas normales y agrupadas)
        sumando 1 adulto por titular + los nombres registrados en acompanantes, juniors,
        menores e infantes.
        """
        if not habs_lista:
            return "No especificado"

        def _contar_nombres(campo_raw):
            if not campo_raw or not str(campo_raw).strip():
                return 0
            return len([p.strip() for p in str(campo_raw).split(",") if p.strip()])

        adultos = 0
        juniors = 0
        menores = 0
        infantes = 0

        for h in habs_lista:
            if not isinstance(h, dict):
                continue
            tit = str(h.get("titular") or "").strip()
            if tit:
                adultos += 1
            adultos += _contar_nombres(h.get("acompanantes"))
            juniors += _contar_nombres(h.get("juniors"))
            menores += _contar_nombres(h.get("menores"))
            infantes += _contar_nombres(h.get("infantes"))

        total = adultos + juniors + menores + infantes
        if total <= 0:
            return "No especificado"

        desglose = []
        if adultos > 0:
            desglose.append(f"{adultos} Adulto{'s' if adultos != 1 else ''}")
        if juniors > 0:
            desglose.append(f"{juniors} Junior{'s' if juniors != 1 else ''}")
        if menores > 0:
            desglose.append(f"{menores} Menor{'es' if menores != 1 else ''}")
        if infantes > 0:
            desglose.append(f"{infantes} Infante{'s' if infantes != 1 else ''}")

        if len(desglose) == 1:
            return desglose[0]
        return f"{total} ({', '.join(desglose)})"

    # ==================================================================
    # RECIBOS PDF Y RUTAS
    # ==================================================================

    @staticmethod
    def ruta_recurso_estatico(ruta_relativa):
        if getattr(sys, 'frozen', False):
            base_path = sys._MEIPASS
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_path, ruta_relativa)

    @staticmethod
    def ruta_datos_persistentes(nombre_archivo):
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_path, nombre_archivo)

    @staticmethod
    def actualizar_bd_dinamica():
        try:
            conexion = sqlite3.connect(Utilidades.ruta_datos_persistentes("agencia_viajes.db"))
            conexion.close()
        except Exception:
            pass

    @staticmethod
    def optimizar_bd():
        pass

    @staticmethod
    def exportar_respaldo(ruta_destino):
        return False, "Operación deshabilitada en entorno Nube."

    @staticmethod
    def fusionar_respaldo(ruta_respaldo):
        return False, "Acción denegada: La base opera exclusivamente en Supabase."

    @staticmethod
    def inyectar_json_a_supabase(ruta_json):
        import json
        try:
            with open(ruta_json, 'r', encoding='utf-8') as f:
                data = json.load(f)
            tablas_borrar = [
                "alarmas_personalizadas", "historial_saldo_favor", "referidos_ledger",
                "historial_puntos", "pagos", "habitaciones", "tarifas_extra", "grupos",
                "clientes", "asesores", "operadoras", "configuracion", "metas_asesores"
            ]
            for tabla in tablas_borrar:
                try:
                    supabase.table(tabla).delete().gt('id', 0).execute()
                except Exception:
                    pass

            tablas_orden = [
                "configuracion", "operadoras", "asesores", "metas_asesores", "clientes",
                "grupos", "tarifas_extra", "habitaciones", "pagos", "historial_puntos",
                "referidos_ledger", "historial_saldo_favor", "alarmas_personalizadas"
            ]
            total_registros = 0
            for tabla in tablas_orden:
                if tabla in data and isinstance(data[tabla], list):
                    registros = data[tabla]
                    if len(registros) > 0:
                        supabase.table(tabla).upsert(registros).execute()
                        total_registros += len(registros)
            return True, f"Restauración exitosa. {total_registros} registros inyectados."
        except Exception as e:
            return False, f"Error al inyectar JSON: {e}"

    @staticmethod
    def generar_folio_inteligente(tipo="Ingreso"):
        prefijo = "ING" if tipo == "Ingreso" else "EGR"
        fecha_str = datetime.now().strftime("%y%m%d")
        try:
            res = supabase.table("pagos").select("folio").ilike("folio", f"{prefijo}-{fecha_str}-%").execute()
            conteo = (len(res.data) + 1) if res.data else 1
        except Exception:
            conteo = 1
        return f"{prefijo}-{fecha_str}-{conteo:03d}"

    @staticmethod
    def numero_a_letras(numero):
        return f"CANTIDAD DE {float(numero):,.2f} PESOS"

    @staticmethod
    def generar_recibo_reasignacion_pdf(folio, fecha, titular_orig, titular_nuevo, monto_transferido, hotel_destino, asesor):
        reserva_str = f"Titular Anterior: {titular_orig} | {hotel_destino} | Pax: Traspaso de cuenta hacia {titular_nuevo}"
        return Utilidades.generar_recibo_pdf(
            folio, fecha, reserva_str, monto_transferido,
            "Reconocimiento de saldo", "Traspaso", "0.00", asesor
        )

    @staticmethod
    def generar_recibo_pdf(folio, fecha, reserva_str, suma_num, concepto, forma_pago, saldo_pdt, asesor, telefono_asesor=None):
        try:
            titular_real = "No especificado"
            hotel_real = "No especificado"
            fechas_real = "Fechas por confirmar"
            pax_real = "No especificado"
            id_hab = None
            id_grupo = None
            ids_habs_pago = []
            modo_consolidado = False

            # 1. Leer snapshot, monto consolidado del folio y habitaciones vinculadas en la base de datos
            try:
                res_pago = supabase.table("pagos").select("id_habitacion, id_grupo, cantidad, recibo_snapshot").eq("folio", folio).execute()
                if res_pago.data:
                    pago_row = res_pago.data[0]
                    id_hab = pago_row.get("id_habitacion")
                    id_grupo = pago_row.get("id_grupo")
                    ids_habs_pago = list({
                        r["id_habitacion"] for r in res_pago.data if r.get("id_habitacion")
                    })

                    total_folio_bd = sum(float(r.get("cantidad") or 0.0) for r in res_pago.data)
                    if total_folio_bd > float(suma_num or 0.0):
                        suma_num = total_folio_bd

                    snap_raw = next(
                        (r.get("recibo_snapshot") for r in res_pago.data if r.get("recibo_snapshot")),
                        None,
                    )
                    if snap_raw:
                        import json
                        snap = json.loads(snap_raw)
                        if snap.get("reserva_str"):
                            reserva_str = snap["reserva_str"]
                        if snap.get("monto_total") is not None:
                            monto_snap = float(snap["monto_total"] or 0.0)
                            if monto_snap > float(suma_num or 0.0):
                                suma_num = monto_snap
                        if snap.get("saldo_pdt") is not None:
                            saldo_pdt = snap["saldo_pdt"]
                        if snap.get("asesor"):
                            asesor = snap["asesor"]
                        if snap.get("id_hab_objetivo"):
                            id_hab = snap["id_hab_objetivo"]
                        modo_consolidado = bool(snap.get("modo_consolidado", False))
            except Exception as e_snap:
                print(f"Nota recibo snapshot: {e_snap}")

            # 2. Parsear el string de la reserva
            partes = [p.strip() for p in str(reserva_str).split('|')]
            if len(partes) > 0:
                titular_real = partes[0].replace("Titular:", "").replace("Cuenta Agrupada:", "").strip()
            if len(partes) > 1:
                hotel_real = partes[1].replace("Grupo:", "").strip()
            if len(partes) > 2:
                fechas_real = partes[2].replace("Viaje:", "").replace("Fechas:", "").strip()
            if len(partes) > 3:
                pax_real = partes[3].replace("Pax Totales:", "").replace("Pax:", "").strip()

            # 3. CORRECCIÓN FECHAS DE GRUPO: Si dice "Fechas por confirmar", recuperar fechas de la habitación o del grupo
            if "Fechas por confirmar" in fechas_real and id_hab:
                try:
                    res_h = supabase.table("habitaciones").select(
                        "fecha_entrada, fecha_salida, id_grupo, grupos(nombre_grupo, fecha_entrada, fecha_salida)"
                    ).eq("id", id_hab).execute()
                    if res_h.data:
                        hd = res_h.data[0]
                        grp = hd.get("grupos") or {}
                        f_in_raw = hd.get("fecha_entrada") or grp.get("fecha_entrada")
                        f_out_raw = hd.get("fecha_salida") or grp.get("fecha_salida")
                        if f_in_raw and f_out_raw:
                            f_in = Utilidades.db_to_str_date(f_in_raw)
                            f_out = Utilidades.db_to_str_date(f_out_raw)
                            fechas_real = f"Del {f_in} al {f_out}"
                        elif f_in_raw:
                            fechas_real = f"Salida: {Utilidades.db_to_str_date(f_in_raw)}"
                except Exception as e_fechas:
                    print(f"Aviso reparando fechas de grupo en recibo: {e_fechas}")

            # 3.1. CORRECCIÓN DE PASAJEROS (PAX): Contar pasajeros en cuentas individuales y agrupadas
            pax_invalido = (
                not pax_real
                or pax_real.lower() in ("no especificado", "s/d", "n/a", "0", "0 pax", "none")
            )
            if pax_invalido and (ids_habs_pago or id_hab or id_grupo):
                try:
                    cols_pax = "id, titular, acompanantes, juniors, menores, infantes"
                    habs_pax = []
                    es_agrupado = modo_consolidado or ("cuenta agrupada" in str(reserva_str).lower())

                    if len(ids_habs_pago) > 1:
                        res_pax = supabase.table("habitaciones").select(cols_pax).in_("id", ids_habs_pago).execute()
                        habs_pax = res_pax.data or []
                    elif es_agrupado and id_grupo:
                        res_pax = supabase.table("habitaciones").select(cols_pax).eq("id_grupo", id_grupo).execute()
                        habs_pax = res_pax.data or []
                    elif id_hab:
                        res_pax = supabase.table("habitaciones").select(cols_pax).eq("id", id_hab).execute()
                        habs_pax = res_pax.data or []

                    pax_calculado = Utilidades.calcular_texto_pasajeros(habs_pax)
                    if pax_calculado != "No especificado":
                        pax_real = pax_calculado
                except Exception as e_pax:
                    print(f"Aviso reparando conteo de pasajeros en recibo: {e_pax}")

            # 4. TELÉFONO DEL ASESOR DESDE BASE DE DATOS
            if not telefono_asesor:
                nom_limpio = str(asesor or "").strip().lower()
                try:
                    res_ase = supabase.table("asesores").select("nombre, telefono").execute()
                    if res_ase.data:
                        for a in res_ase.data:
                            if (a.get("nombre") or "").strip().lower() == nom_limpio:
                                tel = (a.get("telefono") or "").strip()
                                if tel and tel.lower() != "por asignar":
                                    telefono_asesor = tel
                                    break
                except Exception:
                    pass

                if not telefono_asesor:
                    telefono_asesor = "Por asignar"

            logo_path_raw = Utilidades.ruta_recurso_estatico(os.path.join("assets", "logo.png"))
            logo_path = "file:///" + logo_path_raw.replace("\\", "/")
            salida_dir = os.path.join(os.path.expanduser("~"), "Downloads")
            os.makedirs(salida_dir, exist_ok=True)

            try:
                saldo_float = float(str(saldo_pdt).replace('$', '').replace(',', '').split(' ')[0].strip())
                saldo_str = f"{saldo_float:,.2f}"
            except ValueError:
                saldo_str = str(saldo_pdt).replace('$', '').strip()

            qr_data = f"FOLIO: {folio} | CLIENTE: {titular_real} | MONTO: ${suma_num} | SALDO: ${saldo_str}"
            qr = qrcode.QRCode(version=1, box_size=10, border=2)
            qr.add_data(qr_data)
            qr.make(fit=True)
            qr_path = os.path.abspath(os.path.join(salida_dir, f"qr_temp_{folio}.png"))
            qr.make_image(fill_color="black", back_color="white").save(qr_path)

            contexto = {
                "logo_path": logo_path,
                "folio": folio,
                "fecha": fecha,
                "titular": titular_real,
                "hotel": hotel_real,
                "viaje": fechas_real,
                "pax": pax_real,
                "suma_num": f"{float(suma_num):,.2f}",
                "suma_texto": Utilidades.numero_a_letras(suma_num),
                "concepto": concepto,
                "forma_pago": forma_pago,
                "qr_path": "file:///" + qr_path.replace("\\", "/"),
                "saldo_pdt": saldo_str,
                "asesor": asesor,
                "telefono_asesor": telefono_asesor
            }

            template_path = Utilidades.ruta_recurso_estatico("plantilla_recibo.html")
            pdf_path = os.path.join(salida_dir, f"Recibo_{folio}.pdf")
            with open(template_path, 'r', encoding='utf-8') as f:
                template_content = f.read()

            html_out = jinja2.Template(template_content).render(contexto)

            html_out = html_out.replace("Tel: 33 1234 5678", f"Tel: {telefono_asesor}")
            html_out = html_out.replace("33 1234 5678", str(telefono_asesor))

            options = {
                'page-size': 'A5',
                'orientation': 'Landscape',
                'margin-top': '0.6cm',
                'margin-right': '0.8cm',
                'margin-bottom': '0.6cm',
                'margin-left': '0.8cm',
                'encoding': 'UTF-8',
                'enable-local-file-access': ''
            }

            ruta_local = Utilidades.ruta_recurso_estatico(os.path.join("wkhtmltopdf", "bin", "wkhtmltopdf.exe"))
            rutas = [ruta_local, r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe', r'C:\Program Files (x86)\wkhtmltopdf\bin\wkhtmltopdf.exe']
            path_wk = next((ruta for ruta in rutas if os.path.exists(ruta)), None)
            config = pdfkit.configuration(wkhtmltopdf=path_wk)

            try:
                pdfkit.from_string(html_out, pdf_path, configuration=config, options=options)
            except Exception:
                pdf_path = os.path.join(salida_dir, f"Recibo_{folio}_v{datetime.now().strftime('%H%M%S')}.pdf")
                pdfkit.from_string(html_out, pdf_path, configuration=config, options=options)

            if os.path.exists(qr_path):
                os.remove(qr_path)
            return pdf_path

        except Exception as e:
            print(f"Error generar_recibo_pdf: {e}")
            return None

    # ==================================================================
    # VALIDACIONES Y FECHAS
    # ==================================================================

    @staticmethod
    def verificar_o_crear_cliente(nombre, telefono, correo):
        try:
            res = supabase.table("clientes").select("id").ilike("nombre", nombre.strip()).execute()
            if res.data and len(res.data) > 0:
                return res.data[0]['id']

            nuevo_cli = {
                "nombre": nombre.strip(),
                "telefono": telefono.strip() if telefono else "",
                "correo": correo.strip() if correo else "",
                "puntos": 0, "saldo_favor": 0.0, "referidos_acumulado": 0.0,
                "nivel_referidor": "Inicial"
            }
            res_ins = supabase.table("clientes").insert(nuevo_cli).execute()
            return res_ins.data[0]['id']
        except Exception as e:
            _log_error(f"verificar_o_crear_cliente: {e}")
            return None

    @staticmethod
    def verificar_o_crear_operadora(nombre):
        try:
            res = supabase.table("operadoras").select("id").ilike("nombre", nombre.strip()).execute()
            if res.data and len(res.data) > 0:
                return res.data[0]['id']
            res_ins = supabase.table("operadoras").insert({"nombre": nombre.strip()}).execute()
            return res_ins.data[0]['id']
        except Exception as e:
            _log_error(f"verificar_o_crear_operadora: {e}")
            return None

    @staticmethod
    def calcular_fecha_limite_pago(fecha_entrada_str):
        if not fecha_entrada_str:
            return ""
        fecha_entrada_str = str(fecha_entrada_str).split("T")[0].strip()
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
            try:
                return (datetime.strptime(fecha_entrada_str, fmt) - timedelta(days=22)).strftime("%d/%m/%Y")
            except ValueError:
                continue
        return ""

    @staticmethod
    def str_to_date(date_str):
        if not date_str:
            return None
        date_str = str(date_str).split("T")[0].strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d-%m-%y"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def str_to_db_date(date_str):
        if not date_str:
            return ""
        date_str = str(date_str).split("T")[0].strip()
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
            try:
                return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return date_str

    @staticmethod
    def db_to_str_date(date_str):
        if not date_str:
            return ""
        date_str = str(date_str).split("T")[0].strip()
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(date_str, fmt).strftime("%d/%m/%Y")
            except ValueError:
                continue
        return date_str

    @staticmethod
    def validar_solo_numeros(texto):
        return texto.isdigit() or texto == ""

    @staticmethod
    def validar_decimales(texto):
        if texto == "": return True
        try:
            float(texto)
            return True
        except ValueError:
            return False

    @staticmethod
    def validar_campos_llenos(campos_lista):
        estan_llenos = True
        for campo in campos_lista:
            if not getattr(campo, "get", lambda: "")().strip():
                try: campo.configure(border_color="red")
                except Exception: pass
                estan_llenos = False
            else:
                try: campo.configure(border_color=["#979DA2", "#565B5E"])
                except Exception: pass
        return estan_llenos

    @staticmethod
    def calcular_comisiones_reserva(costo, tipo_margen, valor_margen):
        costo, valor_margen = float(costo or 0.0), float(valor_margen or 0.0)
        if costo <= 0:
            return 0.0
        return (valor_margen / costo) * 100.0 if "Tarifa" in tipo_margen else valor_margen

    @staticmethod
    def calcular_tarifa_neta(costo, tipo_margen, valor_margen):
        costo, valor_margen = float(costo or 0.0), float(valor_margen or 0.0)
        if costo <= 0:
            return 0.0
        return max(0.0, costo - valor_margen) if "Tarifa" in tipo_margen \
            else max(0.0, costo - (costo * (valor_margen / 100.0)))


def obtener_ruta_persistente(nombre_archivo):
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, nombre_archivo)


DB_PATH = obtener_ruta_persistente("agencia_viajes.db")