"""Read-only explorer, using the same scoped PostgreSQL connections as chat."""
from fastapi import HTTPException
from psycopg import sql


def catalog(cursor, schema: str) -> list[dict]:
    cursor.execute("""
        SELECT t.relname, t.relkind, a.attname, format_type(a.atttypid, a.atttypmod),
               EXISTS (SELECT FROM pg_constraint pk WHERE pk.conrelid=t.oid
                       AND pk.contype='p' AND a.attnum=ANY(pk.conkey)),
               fk.target, fk.field
        FROM pg_class t
        JOIN pg_namespace n ON n.oid=t.relnamespace
        JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum>0 AND NOT a.attisdropped
        LEFT JOIN LATERAL (
            SELECT r.relname AS target, ra.attname AS field
            FROM pg_constraint c
            JOIN pg_class r ON r.oid=c.confrelid AND r.relnamespace=t.relnamespace
            JOIN pg_attribute ra ON ra.attrelid=r.oid AND ra.attnum=c.confkey[array_position(c.conkey,a.attnum)]
            WHERE c.conrelid=t.oid AND c.contype='f' AND a.attnum=ANY(c.conkey)
        ) fk ON true
        WHERE n.nspname=%s AND t.relkind IN ('r','p','v') AND NOT t.relispartition
          AND has_column_privilege(t.oid,a.attnum,'SELECT')
        ORDER BY t.relname, a.attnum
    """, (schema,))
    tables = {}
    for name, kind, field, data_type, primary, target, ref in cursor.fetchall():
        table = tables.setdefault(name, {"name": name, "kind": "view" if kind == "v" else "table",
                                         "columns": {}, "links": []})
        table["columns"][field] = {"name": field, "type": data_type, "primary": primary}
        if target:
            table["links"].append({"from": field, "table": target, "to": ref})
    for table in tables.values():
        table["links"] = [link for link in table["links"] if link["table"] in tables
                          and link["to"] in tables[link["table"]]["columns"]]
    return [dict(table, columns=list(table["columns"].values())) for table in tables.values()]


def browse(db, schema: str, table: str | None, offset=0, sort=None, descending=False, search=""):
    with db.connection.transaction():
        cursor = db.cursor
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SET LOCAL statement_timeout = '6s'")
        tables = catalog(cursor, schema)
        if table is None:
            return tables
        selected = next((item for item in tables if item["name"] == table), None)
        if not selected:
            raise HTTPException(404, "Table unavailable. Refresh the map.")
        columns = [c["name"] for c in selected["columns"]]
        if sort is not None and sort not in columns:
            raise HTTPException(400, "Unknown sort column.")
        # Keep the preview bounded even for wide imports and large text values.
        limit = max(1, min(50, 4000 // len(columns)))
        fields = [sql.Identifier(name) for name in columns]
        projection = sql.SQL(", ").join(sql.SQL("left({}::text, 513)").format(c) for c in fields)
        order = [sql.Identifier(c["name"]) for c in selected["columns"] if c["primary"] and c["name"] != sort]
        if not order and not sort:
            order = [sql.SQL("ctid") if selected["kind"] == "table" else sql.SQL("1")]
        if sort:
            order.insert(0, sql.SQL("{} {}").format(sql.Identifier(sort), sql.SQL("DESC" if descending else "ASC")))
            if len(order) == 1 and selected["kind"] == "table":
                order.append(sql.SQL("ctid"))
        params = []
        where = sql.SQL("")
        if search:
            conditions = [sql.SQL("strpos(lower({}::text), lower(%s)) > 0").format(field) for field in fields]
            where = sql.SQL(" WHERE ") + sql.SQL(" OR ").join(conditions)
            params = [search] * len(fields)
        cursor.execute(sql.SQL("SELECT {} FROM {}{} ORDER BY {} LIMIT %s OFFSET %s").format(
            projection, sql.Identifier(schema, table), where, sql.SQL(", ").join(order)),
            [*params, limit + 1, offset])
        rows = cursor.fetchall()
        return {"columns": columns, "rows": rows[:limit], "more": len(rows) > limit, "limit": limit}
