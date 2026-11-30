-- =============================================================================
-- OpenTrip ERP — Esquema Completo para PostgreSQL / Supabase
-- Ejecuta este script en el SQL Editor de Supabase o mediante conexión directa
-- para crear todas las tablas y funciones RPC necesarias.
-- =============================================================================

CREATE TABLE IF NOT EXISTS configuracion (
    id BIGSERIAL PRIMARY KEY,
    nombre_agencia TEXT,
    direccion TEXT,
    rnt TEXT,
    telefono TEXT,
    correo TEXT
);

CREATE TABLE IF NOT EXISTS asesores (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    telefono TEXT,
    activo BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS usuarios (
    id BIGSERIAL PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    nombre_asesor TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('admin', 'asesor')),
    rol_hmac TEXT NOT NULL DEFAULT '',
    activo INTEGER DEFAULT 1,
    intentos_fallidos INTEGER DEFAULT 0,
    bloqueado_hasta TEXT,
    session_token_hash TEXT,
    session_expiration TEXT,
    fecha_creacion TEXT
);

CREATE TABLE IF NOT EXISTS clientes (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    telefono TEXT,
    correo TEXT,
    puntos INTEGER DEFAULT 0,
    puntos_historicos INTEGER DEFAULT 0,
    nivel_calculado TEXT DEFAULT 'Bronce',
    fecha_registro TEXT,
    saldo_favor NUMERIC(12,2) DEFAULT 0.00,
    referidos_acumulado NUMERIC(12,2) DEFAULT 0.00,
    nivel_referidor TEXT DEFAULT 'Inicial',
    asesor_asignado TEXT
);

CREATE TABLE IF NOT EXISTS historial_puntos (
    id BIGSERIAL PRIMARY KEY,
    id_cliente BIGINT REFERENCES clientes(id) ON DELETE CASCADE,
    id_habitacion BIGINT,
    cantidad INTEGER,
    motivo TEXT,
    fecha TEXT,
    fecha_registro TEXT
);

CREATE TABLE IF NOT EXISTS historial_saldo_favor (
    id BIGSERIAL PRIMARY KEY,
    id_cliente BIGINT REFERENCES clientes(id) ON DELETE CASCADE,
    id_referido_ledger BIGINT,
    cantidad NUMERIC(12,2),
    tipo TEXT,
    concepto TEXT,
    fecha TEXT
);

CREATE TABLE IF NOT EXISTS operadoras (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS grupos (
    id BIGSERIAL PRIMARY KEY,
    nombre_grupo TEXT,
    hotel TEXT,
    fecha_entrada DATE,
    fecha_salida DATE,
    total_habitaciones INTEGER DEFAULT 0,
    cortesias_venta INTEGER DEFAULT 0,
    cortesias_coordinador INTEGER DEFAULT 0,
    tarifa_adulto NUMERIC(12,2) DEFAULT 0.00,
    tarifa_junior NUMERIC(12,2) DEFAULT 0.00,
    tarifa_menor NUMERIC(12,2) DEFAULT 0.00,
    tarifa_infante NUMERIC(12,2) DEFAULT 0.00,
    edad_infante INTEGER DEFAULT 2,
    edad_menor INTEGER DEFAULT 11,
    edad_junior INTEGER DEFAULT 17,
    tarifa_proveedor NUMERIC(12,2) DEFAULT 0.00,
    fecha_pago_proveedor DATE,
    estado TEXT DEFAULT 'Activo',
    operadora TEXT,
    folio TEXT,
    notas TEXT
);

CREATE TABLE IF NOT EXISTS tarifas_extra (
    id BIGSERIAL PRIMARY KEY,
    id_grupo BIGINT REFERENCES grupos(id) ON DELETE CASCADE,
    nombre_tarifa TEXT,
    tarifa_adulto NUMERIC(12,2) DEFAULT 0.00,
    tarifa_junior NUMERIC(12,2) DEFAULT 0.00,
    tarifa_menor NUMERIC(12,2) DEFAULT 0.00,
    tarifa_infante NUMERIC(12,2) DEFAULT 0.00
);

CREATE TABLE IF NOT EXISTS habitaciones (
    id BIGSERIAL PRIMARY KEY,
    id_grupo BIGINT REFERENCES grupos(id) ON DELETE SET NULL,
    id_cliente BIGINT REFERENCES clientes(id) ON DELETE CASCADE,
    id_cliente_responsable BIGINT,
    id_referente BIGINT,
    tipo_habitacion TEXT,
    tipo_tarifa TEXT,
    concepto_venta TEXT,
    titular TEXT,
    acompanantes TEXT,
    juniors TEXT,
    menores TEXT,
    infantes TEXT,
    fecha_reserva DATE,
    fecha_ultimo_abono DATE,
    fecha_liquidacion DATE,
    fecha_limite_pago DATE,
    frecuencia_pago TEXT,
    monto_abonado NUMERIC(12,2) DEFAULT 0.00,
    estado_pago TEXT DEFAULT 'Pendiente',
    saldo_pendiente NUMERIC(12,2) DEFAULT 0.00,
    asesor TEXT,
    destino TEXT,
    hotel TEXT,
    fecha_entrada DATE,
    fecha_salida DATE,
    costo_habitacion NUMERIC(12,2) DEFAULT 0.00,
    comision_agencia NUMERIC(12,2) DEFAULT 0.00,
    tipo_transporte TEXT,
    costo_transporte NUMERIC(12,2) DEFAULT 0.00,
    comision_transporte NUMERIC(12,2) DEFAULT 0.00,
    operadora TEXT,
    folio TEXT,
    notas TEXT,
    descuento_referidos NUMERIC(12,2) DEFAULT 0.00,
    viaje_cerrado BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS pagos (
    id BIGSERIAL PRIMARY KEY,
    folio TEXT NOT NULL,
    tipo TEXT NOT NULL,
    modalidad TEXT,
    id_habitacion BIGINT REFERENCES habitaciones(id) ON DELETE CASCADE,
    id_grupo BIGINT REFERENCES grupos(id) ON DELETE SET NULL,
    id_operadora BIGINT REFERENCES operadoras(id) ON DELETE SET NULL,
    id_cliente_pagador BIGINT REFERENCES clientes(id) ON DELETE SET NULL,
    concepto TEXT,
    cantidad NUMERIC(12,2) DEFAULT 0.00,
    fecha DATE,
    forma_pago TEXT,
    recibo TEXT,
    recibo_snapshot TEXT,
    usuario_registro TEXT
);

CREATE TABLE IF NOT EXISTS referidos_ledger (
    id BIGSERIAL PRIMARY KEY,
    id_cliente_referente BIGINT,
    id_referente BIGINT,
    id_habitacion_nueva BIGINT,
    monto_generado NUMERIC(12,2) DEFAULT 0.00,
    saldo_otorgado NUMERIC(12,2) DEFAULT 0.00,
    valor_base NUMERIC(12,2) DEFAULT 0.00,
    porcentaje_aplicado NUMERIC(6,2) DEFAULT 0.00,
    fecha DATE
);

CREATE TABLE IF NOT EXISTS metas_asesores (
    id BIGSERIAL PRIMARY KEY,
    id_asesor BIGINT,
    nombre_asesor TEXT,
    periodo_tipo TEXT,
    fecha_inicio DATE,
    fecha_fin DATE,
    meta_individual NUMERIC(12,2) DEFAULT 0.00,
    meta_grupal NUMERIC(12,2) DEFAULT 0.00,
    meta_general NUMERIC(12,2) DEFAULT 0.00
);

CREATE TABLE IF NOT EXISTS alarmas_personalizadas (
    id BIGSERIAL PRIMARY KEY,
    titulo TEXT,
    tipo TEXT,
    fecha_objetivo DATE,
    hora_turno TEXT,
    dias_anticipacion INTEGER DEFAULT 0,
    monto NUMERIC(12,2) DEFAULT 0.00,
    asesor TEXT,
    completada BOOLEAN DEFAULT FALSE
);

-- =============================================================================
-- FUNCIONES RPC DE AUTENTICACIÓN Y FINANZAS
-- =============================================================================

CREATE OR REPLACE FUNCTION verificar_login_rpc(
    p_username TEXT,
    p_accion TEXT DEFAULT 'consultar',
    p_max_intentos INTEGER DEFAULT 5,
    p_segundos_bloqueo INTEGER DEFAULT 30
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_user usuarios%ROWTYPE;
    v_intentos INTEGER;
    v_bloq TEXT;
    v_restante INTEGER;
BEGIN
    SELECT * INTO v_user FROM usuarios WHERE lower(username) = lower(trim(p_username));
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status', 'not_found');
    END IF;

    IF p_accion = 'consultar' THEN
        IF COALESCE(v_user.activo, 0) <> 1 THEN
            RETURN jsonb_build_object('status', 'inactive');
        END IF;
        IF v_user.bloqueado_hasta IS NOT NULL THEN
            v_restante := EXTRACT(EPOCH FROM (to_timestamp(v_user.bloqueado_hasta, 'YYYY-MM-DD HH24:MI:SS') - now()))::INTEGER;
            IF v_restante > 0 THEN
                RETURN jsonb_build_object('status', 'locked', 'segundos_restantes', v_restante);
            END IF;
        END IF;
        RETURN jsonb_build_object(
            'status', 'ok',
            'id', v_user.id,
            'username', v_user.username,
            'password_hash', v_user.password_hash,
            'salt', v_user.salt,
            'nombre_asesor', v_user.nombre_asesor,
            'rol', v_user.rol,
            'activo', v_user.activo,
            'intentos_fallidos', COALESCE(v_user.intentos_fallidos, 0),
            'bloqueado_hasta', v_user.bloqueado_hasta
        );
    ELSIF p_accion = 'fallo' THEN
        v_intentos := COALESCE(v_user.intentos_fallidos, 0) + 1;
        IF v_intentos >= p_max_intentos THEN
            v_bloq := to_char(now() + make_interval(secs => p_segundos_bloqueo), 'YYYY-MM-DD HH24:MI:SS');
        ELSE
            v_bloq := NULL;
        END IF;
        UPDATE usuarios SET intentos_fallidos = v_intentos, bloqueado_hasta = v_bloq WHERE id = v_user.id;
        RETURN jsonb_build_object('status', CASE WHEN v_bloq IS NOT NULL THEN 'locked' ELSE 'ok' END, 'intentos', v_intentos, 'bloqueado_hasta', v_bloq);
    ELSIF p_accion = 'exito' THEN
        UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id = v_user.id;
        RETURN jsonb_build_object('status', 'ok');
    END IF;
    RETURN jsonb_build_object('status', 'unknown_action');
END;
$$;

CREATE OR REPLACE FUNCTION gestionar_token_sesion_rpc(
    p_username TEXT,
    p_operacion TEXT,
    p_token_hash TEXT DEFAULT NULL,
    p_expiracion TEXT DEFAULT NULL
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_user usuarios%ROWTYPE;
BEGIN
    IF p_operacion = 'guardar' THEN
        UPDATE usuarios SET session_token_hash = p_token_hash, session_expiration = p_expiracion WHERE lower(username) = lower(trim(p_username));
        RETURN jsonb_build_object('ok', TRUE);
    ELSIF p_operacion = 'validar' THEN
        SELECT * INTO v_user FROM usuarios WHERE lower(username) = lower(trim(p_username));
        IF NOT FOUND OR COALESCE(v_user.activo, 0) <> 1 THEN
            RETURN jsonb_build_object('ok', FALSE);
        END IF;
        RETURN jsonb_build_object(
            'ok', (v_user.session_token_hash = p_token_hash),
            'session_token_hash', v_user.session_token_hash,
            'session_expiration', v_user.session_expiration
        );
    ELSIF p_operacion = 'revocar' THEN
        UPDATE usuarios SET session_token_hash = NULL, session_expiration = NULL WHERE lower(username) = lower(trim(p_username));
        RETURN jsonb_build_object('ok', TRUE);
    END IF;
    RETURN jsonb_build_object('ok', FALSE);
END;
$$;

CREATE OR REPLACE FUNCTION listar_usuarios_rpc()
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    RETURN COALESCE((SELECT jsonb_agg(jsonb_build_object('id', id, 'username', username, 'nombre_asesor', nombre_asesor, 'rol', rol, 'activo', activo) ORDER BY id) FROM usuarios), '[]'::jsonb);
END;
$$;

CREATE OR REPLACE FUNCTION registrar_usuario_inicial_rpc(
    p_username TEXT, p_password_hash TEXT, p_salt TEXT, p_nombre_asesor TEXT, p_rol TEXT, p_fecha_creacion TEXT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    INSERT INTO usuarios (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
    VALUES (lower(trim(p_username)), p_password_hash, p_salt, p_nombre_asesor, lower(trim(p_rol)), '', 1, p_fecha_creacion)
    ON CONFLICT (username) DO NOTHING;
    RETURN jsonb_build_object('ok', TRUE);
END;
$$;

CREATE OR REPLACE FUNCTION crear_usuario_admin_rpc(
    p_admin_username TEXT, p_username TEXT, p_password_hash TEXT, p_salt TEXT, p_nombre_asesor TEXT, p_rol TEXT, p_fecha_creacion TEXT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    INSERT INTO usuarios (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
    VALUES (lower(trim(p_username)), p_password_hash, p_salt, p_nombre_asesor, lower(trim(p_rol)), '', 1, p_fecha_creacion);
    RETURN jsonb_build_object('ok', TRUE);
EXCEPTION WHEN unique_violation THEN
    RETURN jsonb_build_object('ok', FALSE, 'error', 'El usuario ya existe.');
END;
$$;

CREATE OR REPLACE FUNCTION cambiar_password_admin_rpc(
    p_admin_username TEXT, p_target_username TEXT, p_nuevo_hash TEXT, p_nueva_salt TEXT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    UPDATE usuarios SET password_hash = p_nuevo_hash, salt = p_nueva_salt, session_token_hash = NULL, session_expiration = NULL, intentos_fallidos = 0, bloqueado_hasta = NULL
    WHERE lower(username) = lower(trim(p_target_username));
    RETURN jsonb_build_object('ok', FOUND);
END;
$$;

CREATE OR REPLACE FUNCTION cambiar_rol_usuario_rpc(
    p_admin_username TEXT, p_target_username TEXT, p_nuevo_rol TEXT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    UPDATE usuarios SET rol = lower(trim(p_nuevo_rol)) WHERE lower(username) = lower(trim(p_target_username));
    RETURN jsonb_build_object('ok', FOUND);
END;
$$;

CREATE OR REPLACE FUNCTION eliminar_usuario_admin_rpc(
    p_admin_username TEXT, p_target_username TEXT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    DELETE FROM usuarios WHERE lower(username) = lower(trim(p_target_username));
    RETURN jsonb_build_object('ok', FOUND);
END;
$$;

CREATE OR REPLACE FUNCTION rpc_registrar_ingreso(
    p_folio TEXT,
    p_monto NUMERIC,
    p_forma_pago TEXT,
    p_fecha DATE,
    p_concepto TEXT,
    p_es_extraordinario BOOLEAN DEFAULT FALSE,
    p_id_hab_principal BIGINT DEFAULT NULL,
    p_id_grupo BIGINT DEFAULT NULL,
    p_ids_habitaciones BIGINT[] DEFAULT NULL,
    p_id_cliente_payer BIGINT DEFAULT NULL,
    p_asesor TEXT DEFAULT NULL,
    p_recibo_snapshot TEXT DEFAULT NULL
) RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_restante NUMERIC(12,2) := p_monto;
    v_habs BIGINT[];
    v_hid BIGINT;
    v_saldo NUMERIC(12,2);
    v_aplicar NUMERIC(12,2);
    v_idx INTEGER;
    v_abonado NUMERIC(12,2);
    v_costo NUMERIC(12,2);
    v_nuevo_saldo NUMERIC(12,2);
    v_estado TEXT;
BEGIN
    IF p_es_extraordinario OR (p_ids_habitaciones IS NULL AND p_id_hab_principal IS NULL) THEN
        INSERT INTO pagos (folio, tipo, modalidad, id_habitacion, id_grupo, id_cliente_pagador, concepto, cantidad, fecha, forma_pago, recibo_snapshot)
        VALUES (p_folio, 'Ingreso', 'Extraordinario', NULL, p_id_grupo, p_id_cliente_payer, p_concepto, p_monto, p_fecha, p_forma_pago, p_recibo_snapshot);
        RETURN;
    END IF;

    v_habs := COALESCE(p_ids_habitaciones, ARRAY[p_id_hab_principal]);
    FOR v_idx IN 1..array_length(v_habs, 1) LOOP
        EXIT WHEN v_restante <= 0;
        v_hid := v_habs[v_idx];
        SELECT saldo_pendiente INTO v_saldo FROM habitaciones WHERE id = v_hid;
        IF NOT FOUND THEN CONTINUE; END IF;
        IF v_idx = array_length(v_habs, 1) THEN
            v_aplicar := v_restante;
        ELSE
            IF COALESCE(v_saldo, 0) <= 0 THEN CONTINUE; END IF;
            v_aplicar := LEAST(v_restante, v_saldo);
        END IF;
        IF v_aplicar > 0 THEN
            INSERT INTO pagos (folio, tipo, modalidad, id_habitacion, id_grupo, id_cliente_pagador, concepto, cantidad, fecha, forma_pago, recibo_snapshot)
            VALUES (p_folio, 'Ingreso', CASE WHEN p_id_grupo IS NOT NULL THEN 'Grupal' ELSE 'Individual' END, v_hid, p_id_grupo, p_id_cliente_payer, p_concepto, v_aplicar, p_fecha, p_forma_pago, p_recibo_snapshot);

            SELECT COALESCE(SUM(cantidad), 0) INTO v_abonado FROM pagos WHERE id_habitacion = v_hid AND tipo = 'Ingreso';
            SELECT COALESCE(costo_habitacion, 0) + COALESCE(costo_transporte, 0) - COALESCE(descuento_referidos, 0) INTO v_costo FROM habitaciones WHERE id = v_hid;
            v_nuevo_saldo := GREATEST(0, v_costo - v_abonado);
            v_estado := CASE WHEN v_nuevo_saldo <= 0.01 THEN 'Liquidado' ELSE '$' || to_char(v_nuevo_saldo, 'FM999,999,990.00') || ' Pdt.' END;
            UPDATE habitaciones SET monto_abonado = v_abonado, saldo_pendiente = v_nuevo_saldo, estado_pago = v_estado, fecha_ultimo_abono = p_fecha WHERE id = v_hid;
            v_restante := v_restante - v_aplicar;
        END IF;
    END LOOP;
END;
$$;

CREATE OR REPLACE FUNCTION eliminar_pago_transaccional_rpc(p_folio TEXT)
RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_hid BIGINT;
    v_abonado NUMERIC(12,2);
    v_costo NUMERIC(12,2);
    v_saldo NUMERIC(12,2);
    v_estado TEXT;
BEGIN
    FOR v_hid IN SELECT DISTINCT id_habitacion FROM pagos WHERE folio = p_folio AND id_habitacion IS NOT NULL LOOP
        DELETE FROM pagos WHERE folio = p_folio AND id_habitacion = v_hid;
        SELECT COALESCE(SUM(cantidad), 0) INTO v_abonado FROM pagos WHERE id_habitacion = v_hid AND tipo = 'Ingreso';
        SELECT COALESCE(costo_habitacion, 0) + COALESCE(costo_transporte, 0) - COALESCE(descuento_referidos, 0) INTO v_costo FROM habitaciones WHERE id = v_hid;
        v_saldo := GREATEST(0, v_costo - v_abonado);
        v_estado := CASE WHEN v_saldo <= 0.01 THEN 'Liquidado' ELSE '$' || to_char(v_saldo, 'FM999,999,990.00') || ' Pdt.' END;
        UPDATE habitaciones SET monto_abonado = v_abonado, saldo_pendiente = v_saldo, estado_pago = v_estado WHERE id = v_hid;
    END LOOP;
    DELETE FROM pagos WHERE folio = p_folio;
END;
$$;

CREATE OR REPLACE FUNCTION eliminar_entidad_operativa_rpc(p_tipo TEXT, p_id BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_grupos BIGINT[] := ARRAY[]::BIGINT[];
BEGIN
    IF lower(p_tipo) = 'habitacion' THEN
        SELECT array_agg(DISTINCT id_grupo) INTO v_grupos FROM habitaciones WHERE id = p_id AND id_grupo IS NOT NULL;
        DELETE FROM pagos WHERE id_habitacion = p_id;
        DELETE FROM referidos_ledger WHERE id_habitacion_nueva = p_id;
        DELETE FROM historial_puntos WHERE id_habitacion = p_id;
        DELETE FROM habitaciones WHERE id = p_id;
    ELSIF lower(p_tipo) = 'cliente' THEN
        SELECT array_agg(DISTINCT id_grupo) INTO v_grupos FROM habitaciones WHERE id_cliente = p_id AND id_grupo IS NOT NULL;
        DELETE FROM pagos WHERE id_habitacion IN (SELECT id FROM habitaciones WHERE id_cliente = p_id) OR id_cliente_pagador = p_id;
        DELETE FROM referidos_ledger WHERE id_habitacion_nueva IN (SELECT id FROM habitaciones WHERE id_cliente = p_id) OR id_cliente_referente = p_id OR id_referente = p_id;
        DELETE FROM historial_puntos WHERE id_cliente = p_id;
        DELETE FROM historial_saldo_favor WHERE id_cliente = p_id;
        DELETE FROM habitaciones WHERE id_cliente = p_id;
        DELETE FROM clientes WHERE id = p_id;
    END IF;
    RETURN jsonb_build_object('grupos_afectados', COALESCE(to_jsonb(v_grupos), '[]'::jsonb));
END;
$$;
