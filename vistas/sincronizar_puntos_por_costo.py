import time
from base_datos import supabase
from utilidades import Utilidades

def recalcular_puntos_por_habitaciones():
    print("Iniciando escaneo de habitaciones para recalcular puntos (Costo + Referidos)...")
    
    try:
        res_cli = supabase.table("clientes").select("id, nombre").execute()
        clientes = res_cli.data if res_cli.data else []
        
        # Extraemos también el id_referente
        res_hab = supabase.table("habitaciones").select("id_cliente, id_cliente_responsable, id_referente, costo_habitacion, titular").execute()
        habitaciones = res_hab.data if res_hab.data else []
        
        puntos_acumulados = {}
        
        for hab in habitaciones:
            # 1. Puntos por Costo (Al responsable)
            id_beneficiario = hab.get("id_cliente_responsable")
            if not id_beneficiario:
                id_beneficiario = hab.get("id_cliente")
                
            if id_beneficiario:
                costo = float(hab.get("costo_habitacion", 0.0) or 0.0)
                puntos = int(costo // 1000)
                puntos_acumulados[id_beneficiario] = puntos_acumulados.get(id_beneficiario, 0) + puntos
                
            # 2. Puntos por Referido (Al promotor)
            id_ref = hab.get("id_referente")
            if id_ref:
                puntos_acumulados[id_ref] = puntos_acumulados.get(id_ref, 0) + 10
                
        print(f"Se procesaron {len(habitaciones)} habitaciones.\n")
        
        for cli in clientes:
            id_cli = cli["id"]
            nombre = cli["nombre"]
            
            puntos_totales = puntos_acumulados.get(id_cli, 0)
            nivel_calculado = Utilidades.calcular_nivel_lealtad(puntos_totales)
            
            try:
                supabase.table("clientes").update({
                    "puntos": puntos_totales,
                    "puntos_historicos": puntos_totales,
                    "nivel_calculado": nivel_calculado
                }).eq("id", id_cli).execute()
                
                print(f"✅ {nombre[:20]:<20} | Puntos: {puntos_totales:<4} | Nivel: {nivel_calculado}")
            except Exception as e:
                print(f"❌ Error actualizando a {nombre}: {e}")
                
            time.sleep(0.05)
            
        print("\n¡Recálculo completado (Costo de ventas + Bonos de Referido aplicados)!")

    except Exception as e:
        print(f"Error crítico conectando con la base de datos: {e}")

if __name__ == "__main__":
    recalcular_puntos_por_habitaciones()