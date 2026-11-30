import sqlite3
import os
from datetime import datetime, timedelta

# Ruta de la base de datos
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "opentrip_local.db")

def crear_bd_completa():
    # Eliminar base de datos anterior
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print("  Base de datos anterior eliminada.")

    conexion = sqlite3.connect(DB_PATH)
    cursor = conexion.cursor()

    # ==================== 1. TABLA CONFIGURACIÓN ====================
    cursor.execute('''
    CREATE TABLE configuracion (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_agencia TEXT,
        direccion TEXT,
        rnt TEXT
    )
    ''')
    cursor.execute("INSERT INTO configuracion (nombre_agencia, direccion, rnt) VALUES ('Mi Agencia de Viajes', 'Dirección de tu agencia', 'RNT-000000')")

    # ==================== 2. TABLA ASESORES ====================
    cursor.execute('''
    CREATE TABLE asesores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT,
        telefono TEXT
    )
    ''')
    cursor.execute("INSERT INTO asesores (nombre, telefono) VALUES ('Asesor 1', '3312345678')")
    cursor.execute("INSERT INTO asesores (nombre, telefono) VALUES ('Asesor 2', '3387654321')")

    # ==================== 3. TABLA CLIENTES (MODIFICADA) ====================
    cursor.execute('''
    CREATE TABLE clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        telefono TEXT,
        correo TEXT,
        puntos INTEGER DEFAULT 0,
        fecha_registro TEXT,
        saldo_favor REAL DEFAULT 0.0,
        referidos_acumulado REAL DEFAULT 0.0,
        nivel_referidor TEXT DEFAULT 'Inicial',
        asesor_asignado TEXT
    )
    ''')
    print("  Tabla 'clientes' creada con campos de referidos, saldo a favor y asesor_asignado.")

    # ==================== 4. TABLA HISTORIAL PUNTOS ====================
    cursor.execute('''
    CREATE TABLE historial_puntos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_cliente INTEGER,
        cantidad INTEGER,
        motivo TEXT,
        fecha TEXT,
        FOREIGN KEY(id_cliente) REFERENCES clientes(id)
    )
    ''')

    # ==================== 5. TABLA OPERADORAS ====================
    cursor.execute('''
    CREATE TABLE operadoras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE
    )
    ''')

    # ==================== 6. TABLA PAGOS ====================
    cursor.execute('''
    CREATE TABLE pagos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        folio TEXT,
        tipo TEXT,
        modalidad TEXT,
        id_habitacion INTEGER,
        id_grupo INTEGER,
        id_operadora INTEGER,
        id_cliente_pagador INTEGER,
        concepto TEXT,
        cantidad REAL,
        fecha TEXT,
        forma_pago TEXT,
        recibo TEXT,
        usuario_registro TEXT,
        FOREIGN KEY(id_cliente_pagador) REFERENCES clientes(id)
    )
    ''')
    print("  Tabla 'pagos' creada con id_cliente_pagador y usuario_registro.")

    # ==================== 7. TABLA GRUPOS ====================
    cursor.execute('''
    CREATE TABLE grupos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_grupo TEXT,
        hotel TEXT,
        fecha_entrada TEXT,
        fecha_salida TEXT,
        total_habitaciones INTEGER,
        cortesias_venta INTEGER,
        cortesias_coordinador INTEGER,
        tarifa_adulto REAL,
        tarifa_junior REAL,
        tarifa_menor REAL,
        tarifa_infante REAL,
        edad_infante INTEGER,
        edad_menor INTEGER,
        edad_junior INTEGER,
        tarifa_proveedor REAL,
        fecha_pago_proveedor TEXT,
        estado TEXT,
        operadora TEXT,
        folio TEXT,
        notas TEXT
    )
    ''')
    print("  Tabla 'grupos' creada con columnas operadora, folio, notas.")

    # ==================== 8. TABLA TARIFAS EXTRA ====================
    cursor.execute('''
    CREATE TABLE tarifas_extra (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_grupo INTEGER,
        nombre_tarifa TEXT,
        tarifa_adulto REAL,
        tarifa_junior REAL,
        tarifa_menor REAL,
        tarifa_infante REAL,
        FOREIGN KEY(id_grupo) REFERENCES grupos(id)
    )
    ''')

    # ==================== 9. TABLA HABITACIONES (MODIFICADA) ====================
    cursor.execute('''
    CREATE TABLE habitaciones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_grupo INTEGER,
        id_cliente INTEGER,
        tipo_habitacion TEXT,
        tipo_tarifa TEXT,
        titular TEXT,
        acompanantes TEXT,
        juniors TEXT,
        menores TEXT,
        infantes TEXT,
        fecha_reserva TEXT,
        fecha_ultimo_abono TEXT,
        fecha_liquidacion TEXT,
        fecha_limite_pago TEXT,
        monto_abonado REAL,
        estado_pago TEXT,
        saldo_pendiente REAL,
        asesor TEXT,
        destino TEXT,
        hotel TEXT,
        fecha_entrada TEXT,
        fecha_salida TEXT,
        costo_habitacion REAL,
        comision_agencia REAL,
        tipo_transporte TEXT,
        costo_transporte REAL,
        comision_transporte REAL,
        operadora TEXT,
        folio TEXT,
        notas TEXT,
        id_referente INTEGER,
        descuento_referidos REAL DEFAULT 0.0,
        FOREIGN KEY(id_grupo) REFERENCES grupos(id),
        FOREIGN KEY(id_cliente) REFERENCES clientes(id),
        FOREIGN KEY(id_referente) REFERENCES clientes(id)
    )
    ''')
    print("  Tabla 'habitaciones' creada con id_referente.")

    # ==================== 10. TABLA REFERIDOS LEDGER ====================
    cursor.execute('''
    CREATE TABLE referidos_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_cliente_referente INTEGER,
        id_habitacion_nueva INTEGER,
        monto_generado REAL,
        saldo_otorgado REAL,
        fecha TEXT,
        FOREIGN KEY(id_cliente_referente) REFERENCES clientes(id),
        FOREIGN KEY(id_habitacion_nueva) REFERENCES habitaciones(id)
    )
    ''')
    print("  Tabla 'referidos_ledger' (Libro Contable de Referidos) creada.")

    # ==================== 11. TABLA ALARMAS PERSONALIZADAS ====================
    cursor.execute('''
    CREATE TABLE alarmas_personalizadas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        tipo TEXT NOT NULL DEFAULT 'Pago',
        fecha_objetivo TEXT NOT NULL,
        hora_turno TEXT DEFAULT 'Todo el día',
        dias_anticipacion INTEGER NOT NULL DEFAULT 1,
        monto REAL DEFAULT 0.00,
        referencia TEXT,
        telefono TEXT,
        asesor TEXT NOT NULL,
        notas TEXT,
        completada INTEGER NOT NULL DEFAULT 0,
        creado_por TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("  Tabla 'alarmas_personalizadas' creada.")

    conexion.commit()
    conexion.close()
    print("  Base de datos creada con todas las tablas y columnas, lista para Empire Vision.")

# ==================== INSERTAR DATOS DE PRUEBA ====================
def insertar_datos_prueba():
    conexion = sqlite3.connect(DB_PATH)
    cursor = conexion.cursor()
    hoy = datetime.now().date()
    fecha_entrada_grupo = hoy + timedelta(days=30)
    fecha_salida_grupo = fecha_entrada_grupo + timedelta(days=5)
    fecha_pago_proveedor = hoy + timedelta(days=3)
    fecha_limite_pago = fecha_entrada_grupo - timedelta(days=22)

    print("\n" + "="*60)
    print("INSERTANDO DATOS DE PRUEBA")
    print("="*60)

    # 1. Insertar grupo
    cursor.execute('''
    INSERT INTO grupos 
     (nombre_grupo, hotel, fecha_entrada, fecha_salida, total_habitaciones, 
      cortesias_venta, cortesias_coordinador, tarifa_adulto, tarifa_junior, 
      tarifa_menor, tarifa_infante, edad_infante, edad_menor, edad_junior, 
      tarifa_proveedor, fecha_pago_proveedor, estado, operadora, folio, notas)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        "GRUPO PRUEBA CORRECTO",
        "Hotel Cancun Palace",
        fecha_entrada_grupo.strftime("%Y-%m-%d"),
        fecha_salida_grupo.strftime("%Y-%m-%d"),
        10,
        1,
        0,
        1500.00,
        1000.00,
        800.00,
        500.00,
        2,
        12,
        17,
        12000.00,
        fecha_pago_proveedor.strftime("%Y-%m-%d"),
        "Activo",
        "Operadora Prueba",
        "FOLIO-001",
        "Notas de prueba"
    ))
    id_grupo = cursor.lastrowid
    print(f"  Grupo creado con ID: {id_grupo}")

    # 2. Insertar cliente
    cursor.execute('''
    INSERT INTO clientes (nombre, telefono, correo, puntos, fecha_registro, saldo_favor, referidos_acumulado, nivel_referidor)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        "Cliente Prueba Correcto",
        "3312345678",
        "cliente@prueba.com",
        0,
        hoy.strftime("%Y-%m-%d"),
        0.0,
        0.0,
        "Inicial"
    ))
    id_cliente = cursor.lastrowid
    print(f"  Cliente creado con ID: {id_cliente}")

    # 3. Insertar habitación
    cursor.execute('''
    INSERT INTO habitaciones 
     (id_grupo, id_cliente, tipo_habitacion, tipo_tarifa, titular, 
      acompanantes, juniors, menores, infantes, 
      fecha_reserva, fecha_ultimo_abono, fecha_liquidacion, fecha_limite_pago,
     monto_abonado, estado_pago, saldo_pendiente, asesor,
     destino, hotel, fecha_entrada, fecha_salida, costo_habitacion,
     comision_agencia, tipo_transporte, costo_transporte, comision_transporte,
     operadora, folio, notas, id_referente)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        id_grupo,
        id_cliente,
        "Doble",
        "Tarifa Normal",
        "Cliente Prueba Correcto",
        "",
        "",
        "",
        "",
        hoy.strftime("%Y-%m-%d"),
        "Sin abonos",
        fecha_limite_pago.strftime("%Y-%m-%d"),
        fecha_limite_pago.strftime("%Y-%m-%d"),
        0.0,
        "Pendiente",
        1500.00,
        "Asesor 1",
        "Cancun",
        "Hotel Cancun Palace",
        fecha_entrada_grupo.strftime("%Y-%m-%d"),
        fecha_salida_grupo.strftime("%Y-%m-%d"),
        1500.00,
        0.0,
        "Vuelo",
        0.0,
        0.0,
        "Operadora Prueba",
        "FOLIO-001",
        "Notas de prueba",
        None
    ))
    id_habitacion = cursor.lastrowid
    print(f"  Habitación creada con ID: {id_habitacion}")

    # 4. Insertar un pago de prueba (para Finanzas)
    cursor.execute('''
    INSERT INTO pagos (folio, tipo, modalidad, id_habitacion, id_grupo, id_operadora, id_cliente_pagador, concepto, cantidad, fecha, forma_pago)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        "ING-260814-001",
        "Ingreso",
        "Individual",
        id_habitacion,
        id_grupo,
        None,
        id_cliente,
        "Pago de prueba",
        500.00,
        hoy.strftime("%Y-%m-%d"),
        "Efectivo"
    ))
    print("  Pago de prueba insertado")

    # 5. Insertar una alarma personalizada de prueba
    cursor.execute('''
    INSERT INTO alarmas_personalizadas
     (titulo, tipo, fecha_objetivo, hora_turno, dias_anticipacion, monto, referencia, telefono, asesor, notas, completada, creado_por)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        "Confirmar bloqueo aéreo",
        "Pago",
        (hoy + timedelta(days=1)).strftime("%Y-%m-%d"),
        "Mañana (AM)",
        1,
        2500.00,
        "Cliente Prueba Correcto - FOLIO-001",
        "3312345678",
        "Asesor 1",
        "Alarma de prueba inicial",
        0,
        "Sistema (admin)"
    ))
    print("  Alarma personalizada de prueba insertada")

    conexion.commit()
    conexion.close()

    print("\n" + "="*60)
    print("  DATOS DE PRUEBA INSERTADOS CORRECTAMENTE")
    print("="*60)
    print(f"  Alerta de pago a proveedor: Vence en 3 días (GRUPO ID {id_grupo})")
    print(f"  Alerta de liquidación: Vence en {(fecha_limite_pago - hoy).days} días (HABITACIÓN ID {id_habitacion})")
    print("="*60)

# ==================== EJECUCIÓN PRINCIPAL ====================
if __name__ == "__main__":
    crear_bd_completa()
    insertar_datos_prueba()