import tkinter as tk
from PIL import Image, ImageTk
import time
import threading
import sys
import os

def resource_path(relative_path):
    """Obtiene la ruta absoluta al recurso de forma infalible (tanto para desarrollo como compilado)"""
    try:
        if getattr(sys, 'frozen', False):
            # Si está empaquetado con PyInstaller
            base_path = sys._MEIPASS
        else:
            # Apunta exactamente a la carpeta donde vive este archivo .py
            base_path = os.path.dirname(os.path.abspath(__file__))
        
        ruta_completa = os.path.join(base_path, relative_path)
        if os.path.exists(ruta_completa):
            return ruta_completa
            
        # Fallback a la ruta externa si está al lado del ejecutable
        if getattr(sys, 'frozen', False):
            base_externa = os.path.dirname(sys.executable)
            ruta_externa = os.path.join(base_externa, relative_path)
            if os.path.exists(ruta_externa):
                return ruta_externa
                
        return ruta_completa
    except Exception:
        return os.path.abspath(relative_path)

def preparar_entorno_sistema():
    """Verifica y crea automáticamente las carpetas críticas para la app."""
    try:
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(__file__)
            
        carpetas_necesarias = [
            os.path.join(base_path, "assets"),
            os.path.join(base_path, "Recibos"),
            os.path.join(base_path, "vistas"),
            os.path.join(base_path, "modales")
        ]
        
        for carpeta in carpetas_necesarias:
            if not os.path.exists(carpeta):
                os.makedirs(carpeta, exist_ok=True)
                print(f"Carpeta creada automáticamente: {carpeta}")
                
    except Exception as e:
        print(f"Error en la autoverificación del sistema: {e}")

class SplashApp(tk.Tk):
    def __init__(self):
        super().__init__()
        
        preparar_entorno_sistema()
        self.overrideredirect(True)
        
        window_width = 900
        window_height = 530
        
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width // 2) - (window_width // 2)
        y = (screen_height // 2) - (window_height // 2)
        self.geometry(f"{window_width}x{window_height}+{x}+{y}")
        self.configure(bg="#080E0B")
        
        # Carga segura de la imagen principal
        try:
            img_path_png = resource_path(os.path.join("assets", "hero.png"))
            img_path_jpg = resource_path(os.path.join("assets", "hero.jpg"))
            
            img_path = img_path_png if os.path.exists(img_path_png) else img_path_jpg
            
            if os.path.exists(img_path):
                pil_img = Image.open(img_path)
                # Mantener proporción 16:9 centrada en el área superior sobre fondo #080E0B
                pil_img.thumbnail((880, 480), Image.Resampling.LANCZOS)
                self.bg_image = ImageTk.PhotoImage(pil_img)
                
                lbl_img = tk.Label(self, image=self.bg_image, bg="#080E0B", bd=0)
                lbl_img.pack(side="top", fill="both", expand=True)
            else:
                print(f"Aviso: No se encontró la imagen principal en: {img_path}")
        except Exception as e:
            print(f"Error cargando imagen: {e}")

        self.canvas_barra = tk.Canvas(self, width=860, height=10, bg="#13241C", highlightthickness=0)
        self.canvas_barra.pack(side="bottom", pady=20)
        self.progreso_rect = self.canvas_barra.create_rectangle(0, 0, 0, 10, fill="#FACC15", width=0)

        threading.Thread(target=self.animar_carga, daemon=True).start()

    def animar_carga(self):
        for i in range(1, 101):
            ancho_actual = (i / 100) * 860
            self.canvas_barra.coords(self.progreso_rect, 0, 0, ancho_actual, 10)
            time.sleep(0.02)
            
        self.after(300, self.lanzar_main)

    def lanzar_main(self):
        self.destroy()
        try:
            # Asegúrate de que el archivo principal de tu app se importe correctamente aquí.
            # Si tu app principal está en otro archivo (por ejemplo, 'main_app.py'), cámbialo abajo:
            import main
            app_principal = main.Aplicacion()
            app_principal.mainloop()
        except Exception as e:
            print(f"Error al lanzar el sistema principal: {e}")

if __name__ == "__main__":
    app = SplashApp()
    app.mainloop()