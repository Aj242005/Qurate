"""Database-enforced table and column access for team members."""

import hashlib
import hmac

from psycopg import sql as pgsql

from postgresdb.main_postgres import Postgres


def member_identity(dbname: str, user_id: str, secret: str) -> tuple[str, str, str]:
    suffix = hashlib.sha256(f"{dbname}:{user_id}".encode()).hexdigest()[:32]
    role_name = f"qv_{suffix}"
    schema_name = f"access_{suffix}"
    password = hmac.new(secret.encode(), role_name.encode(), hashlib.sha256).hexdigest()
    return role_name, schema_name, password


def sync_member_views(
    dbname: str, user_id: str, access: dict[str, list[str]], secret: str,
    host: str, port: int, admin_user: str, admin_password: str,
) -> None:
    role_name, schema_name, password = member_identity(dbname, user_id, secret)
    cluster = Postgres(password=admin_password, dbname="postgres", host=host, port=port, user=admin_user)
    try:
        cluster.cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", (role_name,))
        cluster.cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
        if cluster.cursor.fetchone():
            cluster.cursor.execute(pgsql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                pgsql.Identifier(role_name), pgsql.Literal(password),
            ))
        else:
            cluster.cursor.execute(pgsql.SQL(
                "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOINHERIT NOREPLICATION NOBYPASSRLS"
            ).format(pgsql.Identifier(role_name), pgsql.Literal(password)))
    finally:
        cluster.cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", (role_name,))
        cluster.close()

    database = Postgres(password=admin_password, dbname=dbname, host=host, port=port, user=admin_user)
    try:
        database.cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", (schema_name,))
        with database.connection.transaction():
            database.cursor.execute(pgsql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                pgsql.Identifier(dbname),
            ))
            database.cursor.execute("REVOKE USAGE ON SCHEMA public FROM PUBLIC")
            database.cursor.execute(pgsql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                pgsql.Identifier(dbname), pgsql.Identifier(role_name),
            ))
            database.cursor.execute(pgsql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                pgsql.Identifier(schema_name),
            ))
            database.cursor.execute(pgsql.SQL("CREATE SCHEMA {}").format(pgsql.Identifier(schema_name)))
            database.cursor.execute(pgsql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                pgsql.Identifier(schema_name), pgsql.Identifier(role_name),
            ))
            for table, columns in access.items():
                if not columns:
                    continue
                database.cursor.execute(
                    "SELECT c.column_name FROM information_schema.columns c "
                    "JOIN information_schema.tables t ON t.table_schema = c.table_schema "
                    "AND t.table_name = c.table_name "
                    "WHERE c.table_schema = 'public' AND c.table_name = %s AND t.table_type = 'BASE TABLE'",
                    (table,),
                )
                actual = {row[0] for row in database.cursor.fetchall()}
                if not actual or not set(columns).issubset(actual):
                    raise ValueError("An assigned table or column no longer exists")
                projection = pgsql.SQL(", ").join(pgsql.Identifier(column) for column in columns)
                database.cursor.execute(pgsql.SQL("CREATE VIEW {}.{} AS SELECT {} FROM public.{}").format(
                    pgsql.Identifier(schema_name), pgsql.Identifier(table), projection, pgsql.Identifier(table),
                ))
                database.cursor.execute(pgsql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON {}.{} TO {}").format(
                    pgsql.Identifier(schema_name), pgsql.Identifier(table), pgsql.Identifier(role_name),
                ))
    finally:
        database.cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", (schema_name,))
        database.close()


def open_member_database(
    dbname: str, user_id: str, secret: str, host: str, port: int,
) -> Postgres:
    role_name, schema_name, password = member_identity(dbname, user_id, secret)
    database = Postgres(password=password, dbname=dbname, host=host, port=port, user=role_name)
    database.cursor.execute(pgsql.SQL("SET search_path TO {}, pg_catalog").format(pgsql.Identifier(schema_name)))
    database.schema_cache_key = f"{dbname}:{user_id}"
    return database
