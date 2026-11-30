# local_db_adapter.py
import os
import re
import json
import sqlite3
import threading
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP


class LocalResponse:
    """Objeto de respuesta compatible con postgrest.APIResponse."""
    def __init__(self, data=None, count=None):
        self.data = data
        self.count = count


def asegurar_esquema_local(db_path: str):
    """Crea todas las tablas necesarias en SQLite si no existen."""
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.executescript("""
            PRAGMA foreign_keys = OFF;

            CREATE TABLE IF NOT EXISTS configuracion (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_agencia TEXT,
                direccion TEXT,
                rnt TEXT,
                telefono TEXT,
                correo TEXT
            );

            CREATE TABLE IF NOT EXISTS asesores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                telefono TEXT,
                activo INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                nombre_asesor TEXT NOT NULL,
                rol TEXT NOT NULL CHECK(rol IN ('admin', 'asesor')),
                rol_hmac TEXT NOT NULL DEFAULT '',
                activo INTEGER DEFAULT 1,
                intentos_fallidos INTEGER DEFAULT 0,
                bloqueado_hasta TEXT,
                session_token_hash TEXT,
                session_expiration TEXT,
                fecha_creacion TEXT
            );

            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                telefono TEXT,
                correo TEXT,
                puntos INTEGER DEFAULT 0,
                puntos_historicos INTEGER DEFAULT 0,
                nivel_calculado TEXT DEFAULT 'Bronce',
                fecha_registro TEXT,
                saldo_favor REAL DEFAULT 0.0,
                referidos_acumulado REAL DEFAULT 0.0,
                nivel_referidor TEXT DEFAULT 'Inicial',
                asesor_asignado TEXT
            );

            CREATE TABLE IF NOT EXISTS historial_puntos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_cliente INTEGER,
                id_habitacion INTEGER,
                cantidad INTEGER,
                motivo TEXT,
                fecha TEXT,
                fecha_registro TEXT
            );

            CREATE TABLE IF NOT EXISTS historial_saldo_favor (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_cliente INTEGER,
                id_referido_ledger INTEGER,
                cantidad REAL,
                tipo TEXT,
                concepto TEXT,
                fecha TEXT
            );

            CREATE TABLE IF NOT EXISTS operadoras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS grupos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_grupo TEXT,
                hotel TEXT,
                fecha_entrada TEXT,
                fecha_salida TEXT,
                total_habitaciones INTEGER DEFAULT 0,
                cortesias_venta INTEGER DEFAULT 0,
                cortesias_coordinador INTEGER DEFAULT 0,
                tarifa_adulto REAL DEFAULT 0.0,
                tarifa_junior REAL DEFAULT 0.0,
                tarifa_menor REAL DEFAULT 0.0,
                tarifa_infante REAL DEFAULT 0.0,
                edad_infante INTEGER DEFAULT 2,
                edad_menor INTEGER DEFAULT 11,
                edad_junior INTEGER DEFAULT 17,
                tarifa_proveedor REAL DEFAULT 0.0,
                fecha_pago_proveedor TEXT,
                estado TEXT DEFAULT 'Activo',
                operadora TEXT,
                folio TEXT,
                notas TEXT
            );

            CREATE TABLE IF NOT EXISTS tarifas_extra (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_grupo INTEGER,
                nombre_tarifa TEXT,
                tarifa_adulto REAL DEFAULT 0.0,
                tarifa_junior REAL DEFAULT 0.0,
                tarifa_menor REAL DEFAULT 0.0,
                tarifa_infante REAL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS habitaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_grupo INTEGER,
                id_cliente INTEGER,
                id_cliente_responsable INTEGER,
                id_referente INTEGER,
                tipo_habitacion TEXT,
                tipo_tarifa TEXT,
                concepto_venta TEXT,
                titular TEXT,
                acompanantes TEXT,
                juniors TEXT,
                menores TEXT,
                infantes TEXT,
                fecha_reserva TEXT,
                fecha_ultimo_abono TEXT,
                fecha_liquidacion TEXT,
                fecha_limite_pago TEXT,
                frecuencia_pago TEXT,
                monto_abonado REAL DEFAULT 0.0,
                estado_pago TEXT DEFAULT 'Pendiente',
                saldo_pendiente REAL DEFAULT 0.0,
                asesor TEXT,
                destino TEXT,
                hotel TEXT,
                fecha_entrada TEXT,
                fecha_salida TEXT,
                costo_habitacion REAL DEFAULT 0.0,
                comision_agencia REAL DEFAULT 0.0,
                tipo_transporte TEXT,
                costo_transporte REAL DEFAULT 0.0,
                comision_transporte REAL DEFAULT 0.0,
                operadora TEXT,
                folio TEXT,
                notas TEXT,
                descuento_referidos REAL DEFAULT 0.0,
                viaje_cerrado INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS pagos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folio TEXT,
                tipo TEXT,
                modalidad TEXT,
                id_habitacion INTEGER,
                id_grupo INTEGER,
                id_operadora INTEGER,
                id_cliente_pagador INTEGER,
                concepto TEXT,
                cantidad REAL DEFAULT 0.0,
                fecha TEXT,
                forma_pago TEXT,
                recibo TEXT,
                recibo_snapshot TEXT,
                usuario_registro TEXT
            );

            CREATE TABLE IF NOT EXISTS referidos_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_cliente_referente INTEGER,
                id_referente INTEGER,
                id_habitacion_nueva INTEGER,
                monto_generado REAL DEFAULT 0.0,
                saldo_otorgado REAL DEFAULT 0.0,
                valor_base REAL DEFAULT 0.0,
                porcentaje_aplicado REAL DEFAULT 0.0,
                fecha TEXT
            );

            CREATE TABLE IF NOT EXISTS metas_asesores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_asesor INTEGER,
                nombre_asesor TEXT,
                periodo_tipo TEXT,
                fecha_inicio TEXT,
                fecha_fin TEXT,
                meta_individual REAL DEFAULT 0.0,
                meta_grupal REAL DEFAULT 0.0,
                meta_general REAL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS alarmas_personalizadas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT,
                tipo TEXT,
                fecha_objetivo TEXT,
                hora_turno TEXT,
                dias_anticipacion INTEGER DEFAULT 0,
                monto REAL DEFAULT 0.0,
                asesor TEXT,
                completada INTEGER DEFAULT 0
            );
        """)
        conn.commit()


def _normalizar_valor(val):
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False)
    return val


def _a_decimal(valor) -> Decimal:
    try:
        return Decimal(str(valor or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0.00")


class _LocalNegatedBuilder:
    def __init__(self, parent: "_LocalQueryBuilder"):
        self._parent = parent

    def __getattr__(self, name: str):
        def _method(*args, **kwargs):
            self._parent._filters.append(("not_" + name, args, kwargs))
            return self._parent
        return _method


class _LocalQueryBuilder:
    def __init__(self, client: "LocalSQLiteClient", table_name: str):
        self._client = client
        self._table = table_name
        self._op = "select"
        self._select_cols = "*"
        self._count_mode = None
        self._payload = None
        self._on_conflict = None
        self._filters = []
        self._orders = []
        self._limit = None
        self._range = None
        self._single = False

    def select(self, cols: str = "*", count: str = None):
        self._op = "select"
        self._select_cols = cols or "*"
        self._count_mode = count
        return self

    def insert(self, data):
        self._op = "insert"
        self._payload = data
        return self

    def update(self, data: dict):
        self._op = "update"
        self._payload = data
        return self

    def upsert(self, data, on_conflict: str = None):
        self._op = "upsert"
        self._payload = data
        self._on_conflict = on_conflict
        return self

    def delete(self):
        self._op = "delete"
        return self

    @property
    def not_(self):
        return _LocalNegatedBuilder(self)

    def eq(self, col, val):
        self._filters.append(("eq", (col, val), {}))
        return self

    def neq(self, col, val):
        self._filters.append(("neq", (col, val), {}))
        return self

    def gt(self, col, val):
        self._filters.append(("gt", (col, val), {}))
        return self

    def gte(self, col, val):
        self._filters.append(("gte", (col, val), {}))
        return self

    def lt(self, col, val):
        self._filters.append(("lt", (col, val), {}))
        return self

    def lte(self, col, val):
        self._filters.append(("lte", (col, val), {}))
        return self

    def like(self, col, val):
        self._filters.append(("like", (col, val), {}))
        return self

    def ilike(self, col, val):
        self._filters.append(("ilike", (col, val), {}))
        return self

    def in_(self, col, vals):
        self._filters.append(("in_", (col, list(vals or [])), {}))
        return self

    def is_(self, col, val):
        self._filters.append(("is_", (col, val), {}))
        return self

    def or_(self, expr: str):
        self._filters.append(("or_", (expr,), {}))
        return self

    def order(self, col: str, desc: bool = False):
        self._orders.append((col, bool(desc)))
        return self

    def limit(self, n: int):
        self._limit = int(n)
        return self

    def range(self, start: int, end: int):
        self._range = (int(start), int(end))
        return self

    def single(self):
        self._single = True
        return self

    def maybe_single(self):
        self._single = True
        return self

    def _compilar_filtro_individual(self, op: str, col: str, val, params: list) -> str:
        # Manejar columnas con prefijo de tabla embebida, ej. "habitaciones.asesor"
        col_sql = f'"{col}"' if "." not in col else col
        negado = False
        if op.startswith("not_"):
            negado = True
            op = op[4:]

        if op == "is_":
            if val is None or str(val).lower() == "null":
                clause = f"{col_sql} IS NULL"
            elif str(val).lower() == "true":
                clause = f"{col_sql} = 1"
            elif str(val).lower() == "false":
                clause = f"{col_sql} = 0"
            else:
                clause = f"{col_sql} = ?"
                params.append(_normalizar_valor(val))
        elif op == "eq":
            if val is None:
                clause = f"{col_sql} IS NULL"
            else:
                clause = f"{col_sql} = ?"
                params.append(_normalizar_valor(val))
        elif op == "neq":
            if val is None:
                clause = f"{col_sql} IS NOT NULL"
            else:
                clause = f"{col_sql} != ?"
                params.append(_normalizar_valor(val))
        elif op == "gt":
            clause = f"{col_sql} > ?"
            params.append(_normalizar_valor(val))
        elif op == "gte":
            clause = f"{col_sql} >= ?"
            params.append(_normalizar_valor(val))
        elif op == "lt":
            clause = f"{col_sql} < ?"
            params.append(_normalizar_valor(val))
        elif op == "lte":
            clause = f"{col_sql} <= ?"
            params.append(_normalizar_valor(val))
        elif op in ("like", "ilike"):
            clause = f"LOWER({col_sql}) LIKE LOWER(?)"
            params.append(str(val))
        elif op == "in_":
            if not val:
                clause = "1=0"
            else:
                ph = ",".join(["?"] * len(val))
                clause = f"{col_sql} IN ({ph})"
                params.extend(_normalizar_valor(v) for v in val)
        else:
            clause = "1=1"

        return f"NOT ({clause})" if negado else clause

    def _compilar_where(self) -> tuple[str, list]:
        clauses = []
        params = []
        for op, args, _ in self._filters:
            if op == "or_":
                expr = args[0]
                subclauses = []
                for part in expr.split(","):
                    part = part.strip()
                    segs = part.split(".", 2)
                    if len(segs) == 3:
                        c, o, v = segs
                        subclauses.append(self._compilar_filtro_individual(o, c, v, params))
                if subclauses:
                    clauses.append("(" + " OR ".join(subclauses) + ")")
            else:
                col, val = args
                clauses.append(self._compilar_filtro_individual(op, col, val, params))
        if not clauses:
            return "", params
        return " WHERE " + " AND ".join(clauses), params

    @staticmethod
    def _split_top_level(expr: str) -> list[str]:
        parts = []
        buf = []
        depth = 0
        for ch in expr:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif ch == "," and depth == 0:
                item = "".join(buf).strip()
                if item:
                    parts.append(item)
                buf = []
            else:
                buf.append(ch)
        tail = "".join(buf).strip()
        if tail:
            parts.append(tail)
        return parts

    @classmethod
    def _parsear_nodo_select(cls, expr: str):
        """
        Parsea recursivamente expresiones PostgREST como:
        'id, habitaciones!inner(titular, grupos(nombre_grupo)), pagador:clientes!id_cliente_pagador(nombre)'
        Retorna (cols_planas, joins) donde cada join es dict:
        {alias, table, fk_hint, is_inner, cols, subjoins}
        """
        cols_planas = []
        joins = []
        for token in cls._split_top_level(expr):
            if "(" in token and token.endswith(")"):
                idx = token.index("(")
                head = token[:idx].strip()
                inner = token[idx + 1:-1].strip()

                alias = None
                if ":" in head:
                    alias_part, head = head.split(":", 1)
                    alias = alias_part.strip()

                is_inner = "!inner" in head
                head_clean = head.replace("!inner", "").strip()
                fk_hint = None
                if "!" in head_clean:
                    table_name, fk_hint = head_clean.split("!", 1)
                    table_name = table_name.strip()
                    fk_hint = fk_hint.strip()
                else:
                    table_name = head_clean

                sub_cols, sub_joins = cls._parsear_nodo_select(inner)
                joins.append({
                    "alias": alias or table_name,
                    "table": table_name,
                    "fk_hint": fk_hint,
                    "is_inner": is_inner,
                    "cols": sub_cols,
                    "subjoins": sub_joins,
                })
            else:
                cols_planas.append(token)
        if not cols_planas and not joins:
            cols_planas = ["*"]
        return cols_planas, joins

    def _parsear_select_embebido(self):
        return self._parsear_nodo_select(self._select_cols.strip())

    def execute(self) -> LocalResponse:
        with self._client._lock:
            conn = self._client._conectar()
            try:
                cur = conn.cursor()
                if self._op == "select":
                    return self._exec_select(conn, cur)
                elif self._op == "insert":
                    return self._exec_insert(conn, cur)
                elif self._op == "update":
                    return self._exec_update(conn, cur)
                elif self._op == "upsert":
                    return self._exec_upsert(conn, cur)
                elif self._op == "delete":
                    return self._exec_delete(conn, cur)
                return LocalResponse([])
            finally:
                conn.close()

    def _exec_select(self, conn, cur) -> LocalResponse:
        cols_lista, joins = self._parsear_select_embebido()
        if not joins:
            cols_sql = "*" if cols_lista == ["*"] else ", ".join(f'"{c}"' for c in cols_lista)
            where_sql, params = self._compilar_where()
            order_sql = ""
            if self._orders:
                order_sql = " ORDER BY " + ", ".join(
                    f'"{c}" {"DESC" if d else "ASC"}' for c, d in self._orders
                )
            limit_sql = ""
            if self._range is not None:
                start, end = self._range
                limit_sql = f" LIMIT {max(0, end - start + 1)} OFFSET {max(0, start)}"
            elif self._limit is not None:
                limit_sql = f" LIMIT {self._limit}"

            total_count = None
            if self._count_mode == "exact":
                cur.execute(f'SELECT COUNT(*) FROM "{self._table}"{where_sql}', params)
                total_count = cur.fetchone()[0]

            sql = f'SELECT {cols_sql} FROM "{self._table}"{where_sql}{order_sql}{limit_sql}'
            cur.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            if self._single:
                return LocalResponse(rows[0] if rows else None, count=total_count)
            return LocalResponse(rows, count=total_count)

        # Manejo de joins embebidos (incluye anidados y con alias)
        join_clauses = []
        rel_select_parts = []
        base_alias = self._table
        alias_counter = [0]

        def _resolver_join_sql(parent_table: str, parent_sql_alias: str, j: dict):
            alias_counter[0] += 1
            sql_alias = f"__j{alias_counter[0]}_{j['table']}"
            j["_sql_alias"] = sql_alias
            jtype = "INNER JOIN" if j["is_inner"] else "LEFT JOIN"
            t = j["table"]
            fk = j["fk_hint"]

            if fk:
                if fk.endswith("_fkey"):
                    # Ej. habitaciones_id_cliente_fkey -> extraer id_cliente
                    pref = f"{parent_table}_"
                    col_fk = fk[len(pref):-5] if fk.startswith(pref) else fk[:-5]
                else:
                    col_fk = fk
                on_cond = f'{parent_sql_alias}."{col_fk}" = {sql_alias}.id'
            elif parent_table == "pagos" and t == "habitaciones":
                on_cond = f'{parent_sql_alias}.id_habitacion = {sql_alias}.id'
            elif parent_table == "pagos" and t == "operadoras":
                on_cond = f'{parent_sql_alias}.id_operadora = {sql_alias}.id'
            elif parent_table == "pagos" and t == "grupos":
                on_cond = f'{parent_sql_alias}.id_grupo = {sql_alias}.id'
            elif parent_table == "pagos" and t == "clientes":
                on_cond = f'{parent_sql_alias}.id_cliente_pagador = {sql_alias}.id'
            elif parent_table == "habitaciones" and t == "grupos":
                on_cond = f'{parent_sql_alias}.id_grupo = {sql_alias}.id'
            elif parent_table == "habitaciones" and t == "clientes":
                on_cond = f'{parent_sql_alias}.id_cliente = {sql_alias}.id'
            else:
                on_cond = f'{parent_sql_alias}.id_{t[:-1] if t.endswith("s") else t} = {sql_alias}.id'

            # Permitir filtros tipo .eq("habitaciones.asesor", ...) usando el nombre real si es join directo
            if parent_sql_alias == base_alias and j["alias"] == t:
                join_clauses.append(f'{jtype} "{t}" AS "{t}" ON {on_cond.replace(sql_alias, t)}')
                j["_sql_alias"] = t
                sql_alias = t
            else:
                join_clauses.append(f'{jtype} "{t}" AS "{sql_alias}" ON {on_cond}')

            if "*" in j["cols"]:
                cur.execute(f'PRAGMA table_info("{t}")')
                j["cols"] = [r[1] for r in cur.fetchall()]
            for rc in j["cols"]:
                rel_select_parts.append(f'"{sql_alias}"."{rc}" AS "{sql_alias}__{rc}"')

            for sj in j["subjoins"]:
                _resolver_join_sql(t, sql_alias, sj)

        for j in joins:
            _resolver_join_sql(self._table, base_alias, j)

        base_cols_sql = f'"{base_alias}".*' if (not cols_lista or cols_lista == ["*"]) else ", ".join(f'"{base_alias}"."{c}"' for c in cols_lista)
        where_sql, params = self._compilar_where()
        sql_from = f'FROM "{self._table}" ' + " ".join(join_clauses) + where_sql

        total_count = None
        if self._count_mode == "exact":
            cur.execute(f"SELECT COUNT(*) {sql_from}", params)
            total_count = cur.fetchone()[0]

        order_sql = ""
        if self._orders:
            order_sql = " ORDER BY " + ", ".join(
                f'"{base_alias}"."{c}" {"DESC" if d else "ASC"}' for c, d in self._orders
            )
        limit_sql = ""
        if self._range is not None:
            start, end = self._range
            limit_sql = f" LIMIT {max(0, end - start + 1)} OFFSET {max(0, start)}"
        elif self._limit is not None:
            limit_sql = f" LIMIT {self._limit}"

        all_select = base_cols_sql + (", " + ", ".join(rel_select_parts) if rel_select_parts else "")
        cur.execute(f"SELECT {all_select} {sql_from}{order_sql}{limit_sql}", params)

        def _extraer_join(d: dict, j: dict):
            sql_alias = j["_sql_alias"]
            nested = {}
            has_non_null = False
            for rc in j["cols"]:
                if rc == "*":
                    continue
                val = d.pop(f"{sql_alias}__{rc}", None)
                nested[rc] = val
                if val is not None:
                    has_non_null = True
            for sj in j["subjoins"]:
                sub_val = _extraer_join(d, sj)
                nested[sj["alias"]] = sub_val
                if sub_val is not None:
                    has_non_null = True
            return nested if has_non_null else None

        rows = []
        for r in cur.fetchall():
            d = dict(r)
            for j in joins:
                d[j["alias"]] = _extraer_join(d, j)
            rows.append(d)

        return LocalResponse(rows[0] if (self._single and rows) else (None if self._single else rows), count=total_count)

    def _exec_insert(self, conn, cur) -> LocalResponse:
        items = self._payload if isinstance(self._payload, list) else [self._payload]
        inserted = []
        for item in items:
            if not item:
                continue
            cols = list(item.keys())
            vals = [_normalizar_valor(item[c]) for c in cols]
            cols_sql = ", ".join(f'"{c}"' for c in cols)
            ph = ", ".join(["?"] * len(cols))
            cur.execute(f'INSERT INTO "{self._table}" ({cols_sql}) VALUES ({ph})', vals)
            last_id = cur.lastrowid
            cur.execute(f'SELECT * FROM "{self._table}" WHERE id = ?', (last_id,))
            row = cur.fetchone()
            if row:
                inserted.append(dict(row))
        conn.commit()
        return LocalResponse(inserted)

    def _exec_update(self, conn, cur) -> LocalResponse:
        if not self._payload:
            return LocalResponse([])
        cols = list(self._payload.keys())
        vals = [_normalizar_valor(self._payload[c]) for c in cols]
        set_sql = ", ".join(f'"{c}" = ?' for c in cols)
        where_sql, wparams = self._compilar_where()
        cur.execute(f'UPDATE "{self._table}" SET {set_sql}{where_sql}', vals + wparams)
        conn.commit()
        cur.execute(f'SELECT * FROM "{self._table}"{where_sql}', wparams)
        return LocalResponse([dict(r) for r in cur.fetchall()])

    def _exec_upsert(self, conn, cur) -> LocalResponse:
        items = self._payload if isinstance(self._payload, list) else [self._payload]
        results = []
        conflict_col = self._on_conflict or "id"
        for item in items:
            if not item:
                continue
            cols = list(item.keys())
            vals = [_normalizar_valor(item[c]) for c in cols]
            cols_sql = ", ".join(f'"{c}"' for c in cols)
            ph = ", ".join(["?"] * len(cols))
            upd_sql = ", ".join(f'"{c}" = excluded."{c}"' for c in cols if c != conflict_col)
            sql = f'INSERT INTO "{self._table}" ({cols_sql}) VALUES ({ph})'
            if upd_sql:
                sql += f' ON CONFLICT("{conflict_col}") DO UPDATE SET {upd_sql}'
            cur.execute(sql, vals)
            if conflict_col in item:
                cur.execute(f'SELECT * FROM "{self._table}" WHERE "{conflict_col}" = ?', (_normalizar_valor(item[conflict_col]),))
            else:
                cur.execute(f'SELECT * FROM "{self._table}" WHERE id = ?', (cur.lastrowid,))
            row = cur.fetchone()
            if row:
                results.append(dict(row))
        conn.commit()
        return LocalResponse(results)

    def _exec_delete(self, conn, cur) -> LocalResponse:
        where_sql, wparams = self._compilar_where()
        cur.execute(f'SELECT * FROM "{self._table}"{where_sql}', wparams)
        deleted = [dict(r) for r in cur.fetchall()]
        cur.execute(f'DELETE FROM "{self._table}"{where_sql}', wparams)
        conn.commit()
        return LocalResponse(deleted)


class _LocalRpcBuilder:
    def __init__(self, client: "LocalSQLiteClient", fn_name: str, params: dict):
        self._client = client
        self._fn_name = fn_name
        self._params = params or {}

    def execute(self) -> LocalResponse:
        return self._client._ejecutar_rpc(self._fn_name, self._params)


class LocalSQLiteClient:
    """Cliente local SQLite con interfaz 100% compatible con SupabaseThreadSafeClient."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.RLock()
        asegurar_esquema_local(self.db_path)

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def table(self, nombre_tabla: str) -> _LocalQueryBuilder:
        return _LocalQueryBuilder(self, nombre_tabla)

    def from_(self, nombre_tabla: str) -> _LocalQueryBuilder:
        return _LocalQueryBuilder(self, nombre_tabla)

    def rpc(self, fn: str, params: dict = None) -> _LocalRpcBuilder:
        return _LocalRpcBuilder(self, fn, params or {})

    # =========================================================================
    # IMPLEMENTACIÓN LOCAL DE RPCs (AUTH + FINANZAS)
    # =========================================================================
    def _ejecutar_rpc(self, fn: str, params: dict) -> LocalResponse:
        with self._lock:
            conn = self._conectar()
            try:
                cur = conn.cursor()
                handler = getattr(self, f"_rpc_{fn}", None)
                if handler is None:
                    raise RuntimeError(f"RPC local no implementada: {fn}")
                result = handler(conn, cur, params)
                conn.commit()
                return LocalResponse(result)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _rpc_verificar_login_rpc(self, conn, cur, p: dict):
        uname = str(p.get("p_username") or "").strip().lower()
        accion = p.get("p_accion", "consultar")
        max_int = int(p.get("p_max_intentos", 5))
        seg_bloq = int(p.get("p_segundos_bloqueo", 300))

        cur.execute("SELECT * FROM usuarios WHERE lower(username) = ?", (uname,))
        row = cur.fetchone()
        if not row:
            return {"status": "no_encontrado"}
        u = dict(row)

        if accion == "consultar":
            if int(u.get("activo", 0)) != 1:
                return {"status": "inactivo"}
            bloq = u.get("bloqueado_hasta")
            if bloq:
                try:
                    dt_bloq = datetime.strptime(bloq, "%Y-%m-%d %H:%M:%S")
                    restante = int((dt_bloq - datetime.now()).total_seconds())
                    if restante > 0:
                        return {"status": "bloqueado", "segundos_restantes": restante}
                except Exception:
                    pass
            return {
                "status": "ok",
                "id": u["id"],
                "username": u["username"],
                "password_hash": u["password_hash"],
                "salt": u["salt"],
                "nombre_asesor": u["nombre_asesor"],
                "rol": u["rol"],
                "activo": u["activo"],
                "intentos_fallidos": u.get("intentos_fallidos", 0),
                "bloqueado_hasta": u.get("bloqueado_hasta"),
            }

        if accion == "fallo":
            intentos = int(u.get("intentos_fallidos") or 0) + 1
            bloq_str = None
            if intentos >= max_int:
                bloq_str = (datetime.now() + timedelta(seconds=seg_bloq)).strftime("%Y-%m-%d %H:%M:%S")
            cur.execute(
                "UPDATE usuarios SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE id = ?",
                (intentos, bloq_str, u["id"])
            )
            return {
                "status": "bloqueado" if bloq_str else "ok",
                "intentos": intentos,
                "intentos_restantes": max(0, max_int - intentos),
                "segundos_restantes": seg_bloq if bloq_str else 0,
                "bloqueado_hasta": bloq_str,
            }

        if accion == "exito":
            cur.execute(
                "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id = ?",
                (u["id"],)
            )
            return {"status": "ok"}

        return {"status": "unknown_action"}

    def _rpc_gestionar_token_sesion_rpc(self, conn, cur, p: dict):
        uname = str(p.get("p_username") or "").strip().lower()
        op = p.get("p_operacion", "validar")
        token_hash = p.get("p_token_hash")
        expiracion = p.get("p_expiracion")

        if op == "guardar":
            cur.execute(
                "UPDATE usuarios SET session_token_hash = ?, session_expiration = ? WHERE lower(username) = ?",
                (token_hash, expiracion, uname)
            )
            return {"ok": True}
        elif op == "validar":
            cur.execute(
                "SELECT session_token_hash, session_expiration, activo FROM usuarios WHERE lower(username) = ?",
                (uname,)
            )
            row = cur.fetchone()
            if not row or int(row["activo"] or 0) != 1:
                return {"ok": False}
            return {
                "ok": row["session_token_hash"] == token_hash,
                "session_token_hash": row["session_token_hash"],
                "session_expiration": row["session_expiration"],
            }
        elif op == "revocar":
            cur.execute(
                "UPDATE usuarios SET session_token_hash = NULL, session_expiration = NULL WHERE lower(username) = ?",
                (uname,)
            )
            return {"ok": True}
        return {"ok": False}

    def _rpc_listar_usuarios_rpc(self, conn, cur, p: dict):
        cur.execute("SELECT id, username, nombre_asesor, rol, activo FROM usuarios ORDER BY id ASC")
        return [dict(r) for r in cur.fetchall()]

    def _rpc_cambiar_password_admin_rpc(self, conn, cur, p: dict):
        target = str(p.get("p_target_username") or "").strip().lower()
        pwd_hash = p.get("p_nuevo_hash") or p.get("p_password_hash")
        salt = p.get("p_nueva_salt") or p.get("p_salt")
        if not pwd_hash or not salt:
            return {"ok": False, "error": "Hash o salt faltante."}
        cur.execute(
            """UPDATE usuarios
               SET password_hash = ?, salt = ?, session_token_hash = NULL,
                   session_expiration = NULL, intentos_fallidos = 0, bloqueado_hasta = NULL
               WHERE lower(username) = ?""",
            (pwd_hash, salt, target)
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": f"Usuario '@{target}' no encontrado."}
        return {"ok": True}

    def _rpc_cambiar_rol_usuario_rpc(self, conn, cur, p: dict):
        target = str(p.get("p_target_username") or "").strip().lower()
        nuevo_rol = str(p.get("p_nuevo_rol") or "").strip().lower()
        if nuevo_rol not in ("admin", "asesor"):
            return {"ok": False, "error": "Rol inválido."}
        cur.execute("UPDATE usuarios SET rol = ? WHERE lower(username) = ?", (nuevo_rol, target))
        if cur.rowcount == 0:
            return {"ok": False, "error": f"Usuario '@{target}' no encontrado."}
        return {"ok": True}

    def _rpc_crear_usuario_admin_rpc(self, conn, cur, p: dict):
        uname = str(p.get("p_username") or "").strip().lower()
        pwd_hash = p.get("p_password_hash")
        salt = p.get("p_salt")
        nombre_asesor = p.get("p_nombre_asesor")
        rol = str(p.get("p_rol") or "asesor").strip().lower()
        fecha = p.get("p_fecha_creacion") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            cur.execute(
                """INSERT INTO usuarios
                   (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
                   VALUES (?, ?, ?, ?, ?, '', 1, ?)""",
                (uname, pwd_hash, salt, nombre_asesor, rol, fecha)
            )
            return {"ok": True}
        except sqlite3.IntegrityError:
            return {"ok": False, "error": f"El usuario '@{uname}' ya existe."}

    def _rpc_eliminar_usuario_admin_rpc(self, conn, cur, p: dict):
        target = str(p.get("p_target_username") or "").strip().lower()
        cur.execute("DELETE FROM usuarios WHERE lower(username) = ?", (target,))
        if cur.rowcount == 0:
            return {"ok": False, "error": f"Usuario '@{target}' no encontrado."}
        return {"ok": True}

    def _rpc_registrar_usuario_inicial_rpc(self, conn, cur, p: dict):
        uname = str(p.get("p_username") or "").strip().lower()
        pwd_hash = p.get("p_password_hash")
        salt = p.get("p_salt")
        nombre_asesor = p.get("p_nombre_asesor")
        rol = str(p.get("p_rol") or "admin").strip().lower()
        fecha = p.get("p_fecha_creacion") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            cur.execute(
                """INSERT INTO usuarios
                   (username, password_hash, salt, nombre_asesor, rol, rol_hmac, activo, fecha_creacion)
                   VALUES (?, ?, ?, ?, ?, '', 1, ?)""",
                (uname, pwd_hash, salt, nombre_asesor, rol, fecha)
            )
            return {"ok": True}
        except sqlite3.IntegrityError:
            return {"ok": False, "error": f"El usuario '@{uname}' ya existe."}

    def _recalcular_habitacion(self, cur, id_hab: int):
        cur.execute(
            """SELECT costo_habitacion, costo_transporte, descuento_referidos
               FROM habitaciones WHERE id = ?""",
            (id_hab,)
        )
        hab = cur.fetchone()
        if not hab:
            return
        cur.execute(
            "SELECT COALESCE(SUM(cantidad), 0) FROM pagos WHERE id_habitacion = ? AND tipo = 'Ingreso'",
            (id_hab,)
        )
        total_abonado = _a_decimal(cur.fetchone()[0])
        costo_total = _a_decimal(hab["costo_habitacion"]) + _a_decimal(hab["costo_transporte"]) - _a_decimal(hab["descuento_referidos"])
        saldo = max(Decimal("0.00"), costo_total - total_abonado)
        estado = "Liquidado" if saldo <= Decimal("0.01") else f"${float(saldo):,.2f} Pdt."
        cur.execute(
            """UPDATE habitaciones
               SET monto_abonado = ?, saldo_pendiente = ?, estado_pago = ?
               WHERE id = ?""",
            (float(total_abonado), float(saldo), estado, id_hab)
        )

    def _rpc_rpc_registrar_ingreso(self, conn, cur, p: dict):
        folio = p.get("p_folio")
        monto_restante = _a_decimal(p.get("p_monto"))
        forma_pago = p.get("p_forma_pago")
        fecha = p.get("p_fecha")
        concepto = p.get("p_concepto")
        es_extra = bool(p.get("p_es_extraordinario", False))
        id_grupo = p.get("p_id_grupo")
        ids_habs = p.get("p_ids_habitaciones") or []
        if not ids_habs and p.get("p_id_hab_principal"):
            ids_habs = [int(p["p_id_hab_principal"])]
        id_payer = p.get("p_id_cliente_payer")
        snapshot = p.get("p_recibo_snapshot")

        if es_extra or not ids_habs:
            cur.execute(
                """INSERT INTO pagos
                   (folio, tipo, modalidad, id_habitacion, id_grupo, id_cliente_pagador,
                    concepto, cantidad, fecha, forma_pago, recibo_snapshot)
                   VALUES (?, 'Ingreso', 'Extraordinario', NULL, ?, ?, ?, ?, ?, ?, ?)""",
                (folio, id_grupo, id_payer, concepto, float(monto_restante), fecha, forma_pago, snapshot)
            )
            return {"ok": True}

        modalidad = "Grupal" if id_grupo else "Individual"
        for idx, id_hab in enumerate(ids_habs):
            if monto_restante <= Decimal("0.00"):
                break
            cur.execute("SELECT saldo_pendiente FROM habitaciones WHERE id = ?", (int(id_hab),))
            row_h = cur.fetchone()
            if not row_h:
                continue
            saldo_hab = _a_decimal(row_h["saldo_pendiente"])
            if idx == len(ids_habs) - 1:
                aplicar = monto_restante
            else:
                if saldo_hab <= Decimal("0.00"):
                    continue
                aplicar = min(monto_restante, saldo_hab)

            if aplicar > Decimal("0.00"):
                cur.execute(
                    """INSERT INTO pagos
                       (folio, tipo, modalidad, id_habitacion, id_grupo, id_cliente_pagador,
                        concepto, cantidad, fecha, forma_pago, recibo_snapshot)
                       VALUES (?, 'Ingreso', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (folio, modalidad, int(id_hab), id_grupo, id_payer, concepto, float(aplicar), fecha, forma_pago, snapshot)
                )
                cur.execute(
                    "UPDATE habitaciones SET fecha_ultimo_abono = ? WHERE id = ?",
                    (fecha, int(id_hab))
                )
                self._recalcular_habitacion(cur, int(id_hab))
                monto_restante -= aplicar

        return {"ok": True}

    def _rpc_eliminar_pago_transaccional_rpc(self, conn, cur, p: dict):
        folio = str(p.get("p_folio") or "")
        cur.execute("SELECT DISTINCT id_habitacion FROM pagos WHERE folio = ?", (folio,))
        habs = [r["id_habitacion"] for r in cur.fetchall() if r["id_habitacion"] is not None]
        cur.execute("DELETE FROM pagos WHERE folio = ?", (folio,))
        for hid in habs:
            self._recalcular_habitacion(cur, int(hid))
        return {"ok": True}

    def _rpc_eliminar_entidad_operativa_rpc(self, conn, cur, p: dict):
        tipo = str(p.get("p_tipo") or "").lower()
        entidad_id = int(p.get("p_id"))
        grupos_afectados = set()

        if tipo == "habitacion":
            cur.execute("SELECT id_grupo FROM habitaciones WHERE id = ?", (entidad_id,))
            row = cur.fetchone()
            if row and row["id_grupo"]:
                grupos_afectados.add(row["id_grupo"])
            cur.execute("DELETE FROM pagos WHERE id_habitacion = ?", (entidad_id,))
            cur.execute("DELETE FROM referidos_ledger WHERE id_habitacion_nueva = ?", (entidad_id,))
            cur.execute("DELETE FROM historial_puntos WHERE id_habitacion = ?", (entidad_id,))
            cur.execute("DELETE FROM habitaciones WHERE id = ?", (entidad_id,))
        elif tipo == "cliente":
            cur.execute("SELECT id, id_grupo FROM habitaciones WHERE id_cliente = ?", (entidad_id,))
            for r in cur.fetchall():
                if r["id_grupo"]:
                    grupos_afectados.add(r["id_grupo"])
                cur.execute("DELETE FROM pagos WHERE id_habitacion = ?", (r["id"],))
                cur.execute("DELETE FROM referidos_ledger WHERE id_habitacion_nueva = ?", (r["id"],))
                cur.execute("DELETE FROM habitaciones WHERE id = ?", (r["id"],))
            cur.execute("DELETE FROM pagos WHERE id_cliente_pagador = ?", (entidad_id,))
            cur.execute("DELETE FROM historial_puntos WHERE id_cliente = ?", (entidad_id,))
            cur.execute("DELETE FROM historial_saldo_favor WHERE id_cliente = ?", (entidad_id,))
            cur.execute("DELETE FROM referidos_ledger WHERE id_cliente_referente = ? OR id_referente = ?", (entidad_id, entidad_id))
            cur.execute("DELETE FROM clientes WHERE id = ?", (entidad_id,))

        return {"grupos_afectados": list(grupos_afectados)}
