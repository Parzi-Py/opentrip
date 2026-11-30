import customtkinter as ctk
from utilidades import Utilidades

class AlertasUX:
    @staticmethod
    def confirmar_cierre_modal(ventana_a_cerrar):
        conf = ctk.CTkToplevel(ventana_a_cerrar)
        conf.title("Confirmar Cierre")
        conf.geometry("350x150")
        conf.grab_set()
        
        ctk.CTkLabel(conf, text="¿Seguro que deseas cerrar sin guardar?\nSe perderán los datos ingresados.", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(20, 15))
        
        f_btn = ctk.CTkFrame(conf, fg_color="transparent")
        f_btn.pack()
        
        def ejecutar_cierre():
            conf.destroy()
            ventana_a_cerrar.destroy()
            
        ctk.CTkButton(f_btn, text="Sí, cerrar", fg_color="#c0392b", hover_color="#922b21", width=100, command=ejecutar_cierre).pack(side="left", padx=10)
        ctk.CTkButton(f_btn, text="Cancelar", fg_color="gray40", hover_color="gray30", width=100, command=conf.destroy).pack(side="left", padx=10)

    @staticmethod
    def confirmar_eliminar_acomp(parent_window, diccionario_acomp, lista_referencia):
        conf = ctk.CTkToplevel(parent_window)
        conf.title("Confirmar Acción")
        conf.geometry("300x150")
        conf.grab_set()
        
        ctk.CTkLabel(conf, text="¿Seguro que deseas eliminar\na esta persona?", font=ctk.CTkFont(weight="bold")).pack(pady=(20, 15))
        
        fb = ctk.CTkFrame(conf, fg_color="transparent")
        fb.pack()
        
        def borrar():
            diccionario_acomp["frame"].destroy()
            if diccionario_acomp in lista_referencia:
                lista_referencia.remove(diccionario_acomp)
            conf.destroy()
            
        ctk.CTkButton(fb, text="Eliminar", fg_color="#c0392b", hover_color="#922b21", width=80, command=borrar).pack(side="left", padx=5)
        ctk.CTkButton(fb, text="Cancelar", fg_color="gray40", hover_color="gray30", width=80, command=conf.destroy).pack(side="left", padx=5)

    @staticmethod
    def confirmar_accion_critica(parent_window, titulo, mensaje, comando_aceptar, es_peligroso=False):
        conf = ctk.CTkToplevel(parent_window)
        conf.title(titulo)
        conf.geometry("400x180")
        conf.grab_set()
        
        color_texto = "#e74c3c" if es_peligroso else "white"
        ctk.CTkLabel(conf, text=mensaje, font=ctk.CTkFont(size=14, weight="bold"), text_color=color_texto).pack(pady=(20, 15))
        
        fb = ctk.CTkFrame(conf, fg_color="transparent")
        fb.pack()
        
        def ejecutar():
            comando_aceptar()
            conf.destroy()
            
        color_btn = "#c0392b" if es_peligroso else "green"
        hover_btn = "#922b21" if es_peligroso else "darkgreen"
        texto_btn = "Sí, eliminar" if es_peligroso else "Confirmar"
        
        ctk.CTkButton(fb, text=texto_btn, fg_color=color_btn, hover_color=hover_btn, width=120, command=ejecutar).pack(side="left", padx=10)
        ctk.CTkButton(fb, text="Cancelar", fg_color="gray40", hover_color="gray30", width=120, command=conf.destroy).pack(side="left", padx=10)

    @staticmethod
    def modal_ajustar_puntos(parent_window, id_cliente, nombre_cliente, callback_actualizar):
        """Ventana emergente para sumar/restar puntos con un comentario obligatorio."""
        v_puntos = ctk.CTkToplevel(parent_window)
        v_puntos.title(f"Ajustar Puntos: {nombre_cliente}")
        v_puntos.geometry("400x320")
        v_puntos.grab_set()

        ctk.CTkLabel(v_puntos, text=f"Gestión de Puntos\nCliente: {nombre_cliente}", font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(20, 10))

        f_form = ctk.CTkFrame(v_puntos, fg_color="transparent")
        f_form.pack(padx=20, fill="x")

        ctk.CTkLabel(f_form, text="Cantidad (+ para sumar, - para restar):", anchor="w").pack(fill="x")
        ent_cantidad = ctk.CTkEntry(f_form, placeholder_text="Ej. 100 o -50")
        ent_cantidad.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(f_form, text="Comentario / Motivo obligatorio:", anchor="w").pack(fill="x")
        ent_motivo = ctk.CTkEntry(f_form, placeholder_text="Ej. Bono de bienvenida o penalización")
        ent_motivo.pack(fill="x", pady=(0, 15))

        lbl_error = ctk.CTkLabel(v_puntos, text="", text_color="#e74c3c", font=ctk.CTkFont(weight="bold"))
        lbl_error.pack()

        def guardar_puntos():
            cant_str = ent_cantidad.get().strip()
            motivo = ent_motivo.get().strip()

            if not cant_str or not motivo:
                lbl_error.configure(text="Completa la cantidad y el motivo.")
                return
            
            try:
                cantidad = int(cant_str)
            except ValueError:
                lbl_error.configure(text="La cantidad debe ser un número entero.")
                return

            # Ejecutar registro en la base de datos a través de Utilidades
            Utilidades.registrar_movimiento_puntos(id_cliente, cantidad, motivo)
            
            callback_actualizar() # Refrescar la interfaz principal
            v_puntos.destroy()

        ctk.CTkButton(v_puntos, text="Guardar Movimiento", fg_color="green", hover_color="darkgreen", command=guardar_puntos).pack(pady=10)