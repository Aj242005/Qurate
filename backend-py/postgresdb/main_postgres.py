import psycopg
from models import falseRes, trueRes
import typing
import re
from psycopg import sql as pgsql


def _safe_db_name(raw: str) -> str:
    """Convert an email/string to a safe lowercase postgres identifier."""
    name = re.sub(r"[^a-z0-9]", "_", raw.lower())
    return ("u_" + name)[:63]


class Postgres:
    def __init__(self, password="postgres", dbname="postgres", host="localhost", user="postgres", port=5432):
        self.basic_config = {
            "host": host,
            "user": user,
            "password": password,
            "dbname": dbname,
            "autocommit": True,
            "port": port
        }
        self.connection = psycopg.connect(**self.basic_config)
        self.cursor = self.connection.cursor()

    def ensureAuditTrail(self):
        self.cursor.execute("CREATE SCHEMA IF NOT EXISTS qurate_internal")
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS qurate_internal.row_audit (
                id bigserial PRIMARY KEY,
                created_at timestamptz NOT NULL DEFAULT now(),
                actor_user_id text,
                table_name text NOT NULL,
                operation text NOT NULL,
                old_row jsonb,
                new_row jsonb
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS qurate_internal.operation_audit (
                id bigserial PRIMARY KEY,
                created_at timestamptz NOT NULL DEFAULT now(),
                actor_user_id text NOT NULL,
                operation text NOT NULL,
                target_name text NOT NULL,
                statement_sha256 text NOT NULL
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS qurate_internal.database_versions (
                version_id uuid PRIMARY KEY,
                parent_version_id uuid REFERENCES qurate_internal.database_versions(version_id),
                created_at timestamptz NOT NULL DEFAULT now(),
                actor_user_id text NOT NULL,
                operation text NOT NULL,
                target_name text NOT NULL,
                statement_sha256 char(64) NOT NULL,
                snapshot_path text NOT NULL,
                snapshot_sha256 char(64) NOT NULL,
                snapshot_bytes bigint NOT NULL CHECK (snapshot_bytes > 0)
            )
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS row_audit_created_at_idx "
            "ON qurate_internal.row_audit (created_at)"
        )
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS operation_audit_created_at_idx "
            "ON qurate_internal.operation_audit (created_at)"
        )
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS database_versions_created_at_idx "
            "ON qurate_internal.database_versions (created_at DESC)"
        )
        self.cursor.execute(
            "DELETE FROM qurate_internal.row_audit WHERE created_at < now() - interval '90 days'"
        )
        self.cursor.execute(
            "DELETE FROM qurate_internal.operation_audit WHERE created_at < now() - interval '90 days'"
        )
        self.cursor.execute("""
            CREATE OR REPLACE FUNCTION qurate_internal.capture_row_change()
            RETURNS trigger
            LANGUAGE plpgsql
            SECURITY DEFINER
            SET search_path = pg_catalog, qurate_internal
            AS $qurate$
            DECLARE old_data jsonb; new_data jsonb;
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    new_data := to_jsonb(NEW);
                ELSIF TG_OP = 'UPDATE' THEN
                    old_data := to_jsonb(OLD); new_data := to_jsonb(NEW);
                ELSE
                    old_data := to_jsonb(OLD);
                END IF;
                INSERT INTO qurate_internal.row_audit
                    (actor_user_id, table_name, operation, old_row, new_row)
                VALUES (nullif(current_setting('qurate.user_id', true), ''), TG_TABLE_NAME, TG_OP, old_data, new_data);
                IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
                RETURN NEW;
            END;
            $qurate$
        """)
        self.cursor.execute("REVOKE ALL ON FUNCTION qurate_internal.capture_row_change() FROM PUBLIC")
        self.ensureAuditTriggers()

    def ensureAuditTriggers(self):
        self.cursor.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """)
        for (table_name,) in self.cursor.fetchall():
            self.cursor.execute(
                "SELECT 1 FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = %s AND g.tgname = %s AND NOT g.tgisinternal",
                (table_name, "qurate_audit_row_change"),
            )
            if not self.cursor.fetchone():
                self.cursor.execute(
                    pgsql.SQL("CREATE TRIGGER {} AFTER INSERT OR UPDATE OR DELETE ON public.{} "
                              "FOR EACH ROW EXECUTE FUNCTION qurate_internal.capture_row_change()").format(
                        pgsql.Identifier("qurate_audit_row_change"), pgsql.Identifier(table_name)
                    )
                )

    def setAuditActor(self, user_id: str, local: bool = True):
        self.cursor.execute("SELECT set_config('qurate.user_id', %s, %s)", (user_id, local))

    def recordOperationAudit(self, user_id: str, operation: str, target: str, statement_hash: str):
        self.cursor.execute(
            "INSERT INTO qurate_internal.operation_audit (actor_user_id, operation, target_name, statement_sha256) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, operation, target, statement_hash),
        )

    def grantDatabaseVersionAccess(self, role_name: str) -> None:
        role = pgsql.Identifier(role_name)
        self.cursor.execute(pgsql.SQL("GRANT USAGE ON SCHEMA qurate_internal TO {}").format(role))
        self.cursor.execute(pgsql.SQL(
            "GRANT SELECT, INSERT ON qurate_internal.database_versions TO {}"
        ).format(role))
        self.cursor.execute("REVOKE UPDATE, DELETE, TRUNCATE ON qurate_internal.database_versions FROM PUBLIC")

    def ensureDatabaseVersionLedger(self, role_name: str) -> None:
        self.cursor.execute("CREATE SCHEMA IF NOT EXISTS qurate_internal")
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS qurate_internal.database_versions (
                version_id uuid PRIMARY KEY,
                parent_version_id uuid REFERENCES qurate_internal.database_versions(version_id),
                created_at timestamptz NOT NULL DEFAULT now(),
                actor_user_id text NOT NULL,
                operation text NOT NULL,
                target_name text NOT NULL,
                statement_sha256 char(64) NOT NULL,
                snapshot_path text NOT NULL,
                snapshot_sha256 char(64) NOT NULL,
                snapshot_bytes bigint NOT NULL CHECK (snapshot_bytes > 0)
            )
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS database_versions_created_at_idx "
            "ON qurate_internal.database_versions (created_at DESC)"
        )
        self.grantDatabaseVersionAccess(role_name)

    def recordDatabaseVersion(
        self, version_id: str, parent_version_id: str | None, user_id: str,
        operation: str, target: str, statement_hash: str, snapshot: dict,
    ) -> None:
        self.cursor.execute(
            "INSERT INTO qurate_internal.database_versions "
            "(version_id, parent_version_id, actor_user_id, operation, target_name, "
            "statement_sha256, snapshot_path, snapshot_sha256, snapshot_bytes) "
            "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s)",
            (
                version_id, parent_version_id, user_id, operation, target, statement_hash,
                snapshot["path"], snapshot["sha256"], snapshot["bytes"],
            ),
        )

    def transferPublicTableOwner(self, table_name: str, role_name: str) -> None:
        self.transferPublicRelationOwner(table_name, "r", role_name)

    def transferPublicRelationOwner(self, relation_name: str, relation_kind: str, role_name: str) -> None:
        statements = {
            "r": "ALTER TABLE {} OWNER TO {}",
            "p": "ALTER TABLE {} OWNER TO {}",
            "S": "ALTER SEQUENCE {} OWNER TO {}",
            "v": "ALTER VIEW {} OWNER TO {}",
            "m": "ALTER MATERIALIZED VIEW {} OWNER TO {}",
        }
        statement = statements.get(relation_kind)
        if not statement:
            raise ValueError("Unsupported public relation type")
        with self.connection.transaction():
            self.cursor.execute(
                pgsql.SQL("GRANT CREATE ON SCHEMA public TO {}").format(pgsql.Identifier(role_name))
            )
            self.cursor.execute(
                pgsql.SQL(statement).format(
                    pgsql.Identifier("public", relation_name), pgsql.Identifier(role_name)
                )
            )
            self.cursor.execute(
                pgsql.SQL("REVOKE CREATE ON SCHEMA public FROM {}").format(pgsql.Identifier(role_name))
            )

    def executeQuery(self, query: str) -> trueRes.SuccessRes | falseRes.ErrRes:
        try:
            self.cursor.execute(typing.cast(typing.LiteralString, query))
            response = self.cursor.fetchall()
            return trueRes.SuccessRes(
                status=200,
                message="Successfully executed the query",
                anotherValid=response
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=520,
                message=f"Error Executing the query : {query}",
                anotherValid=e
            )

    def createUserDatabase(self, email: str) -> trueRes.SuccessRes | falseRes.ErrRes:
        """
        Creates a new Postgres database named after the user's email (sanitised).
        Must be called on a connection to the default 'postgres' DB with autocommit=True.
        Idempotent — skips creation if the DB already exists.
        """
        db_name = _safe_db_name(email)
        try:
            # Check existence first
            self.cursor.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
            )
            exists = self.cursor.fetchone()
            if not exists:
                self.cursor.execute(
                    typing.cast(typing.LiteralString, f'CREATE DATABASE "{db_name}"')
                )
            return trueRes.SuccessRes(
                status=201,
                message=f"Sandbox database '{db_name}' is ready",
                anotherValid={"db_name": db_name}
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=521,
                message=f"Failed to create sandbox database for {email}",
                anotherValid=str(e)
            )

    def ensureWorkspaceRole(self, role_name: str, role_password: str) -> None:
        self.cursor.execute(
            "SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls "
            "OR rolinherit OR EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid) "
            "FROM pg_roles r WHERE rolname=%s", (role_name,)
        )
        existing = self.cursor.fetchone()
        if existing and existing[0]:
            raise PermissionError("Unexpected privileges on workspace login")
        # A managed CREATEROLE admin cannot set SUPERUSER flags on an existing
        # login. Check them above and fail closed on unexpected role membership.
        command = ("ALTER ROLE {} LOGIN PASSWORD {}" if existing else
                   "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE "
                   "NOINHERIT NOREPLICATION NOBYPASSRLS")
        self.cursor.execute(pgsql.SQL(command).format(pgsql.Identifier(role_name), pgsql.Literal(role_password)))
        # The admin must be able to transfer ownership and SET ROLE for approved
        # view writes. This grant is one-way, from the workspace to the admin.
        self.cursor.execute("SELECT rolsuper FROM pg_roles WHERE rolname=current_user")
        if not self.cursor.fetchone()[0]:
            self.cursor.execute(pgsql.SQL("GRANT {} TO CURRENT_USER WITH INHERIT TRUE, SET TRUE").format(
                pgsql.Identifier(role_name)
            ))

    def provisionUserDatabase(self, db_name: str, role_name: str, role_password: str) -> None:
        """Provision a database-scoped login and migrate existing public objects to it."""
        user_db = None
        self.cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", (db_name,))
        try:
            self.ensureWorkspaceRole(role_name, role_password)

            self.cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            if not self.cursor.fetchone():
                self.cursor.execute(
                    pgsql.SQL("CREATE DATABASE {} OWNER {}").format(
                        pgsql.Identifier(db_name), pgsql.Identifier(self.basic_config["user"])
                    )
                )
            else:
                self.cursor.execute(
                    pgsql.SQL("ALTER DATABASE {} OWNER TO {}").format(
                        pgsql.Identifier(db_name), pgsql.Identifier(self.basic_config["user"])
                    )
                )
            self.cursor.execute(
                pgsql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {} TO {}").format(
                    pgsql.Identifier(db_name), pgsql.Identifier(role_name)
                )
            )

            user_db = Postgres(
                password=self.basic_config["password"], dbname=db_name,
                host=self.basic_config["host"], user=self.basic_config["user"],
                port=self.basic_config["port"],
            )
            user_db.ensureAuditTrail()
            user_db.ensureDatabaseVersionLedger(role_name)
            user_db.cursor.execute(
                pgsql.SQL("ALTER SCHEMA public OWNER TO {}").format(
                    pgsql.Identifier(self.basic_config["user"])
                )
            )
            user_db.cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            user_db.cursor.execute(
                pgsql.SQL("REVOKE CREATE ON SCHEMA public FROM {}").format(pgsql.Identifier(role_name))
            )
            user_db.cursor.execute(
                pgsql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(pgsql.Identifier(role_name))
            )
            user_db.cursor.execute(
                "SELECT c.relname, c.relkind FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'S', 'v', 'm')"
            )
            for object_name, object_kind in user_db.cursor.fetchall():
                user_db.transferPublicRelationOwner(object_name, object_kind, role_name)

            role = pgsql.Identifier(role_name)
            user_db.cursor.execute(pgsql.SQL("REVOKE ALL ON SCHEMA qurate_internal FROM PUBLIC"))
            user_db.cursor.execute(pgsql.SQL("GRANT USAGE ON SCHEMA qurate_internal TO {}").format(role))
            user_db.cursor.execute(pgsql.SQL(
                "GRANT SELECT ON qurate_internal.row_audit, qurate_internal.operation_audit TO {}"
            ).format(role))
            user_db.cursor.execute(pgsql.SQL(
                "GRANT INSERT ON qurate_internal.operation_audit TO {}"
            ).format(role))
            user_db.cursor.execute(pgsql.SQL(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA qurate_internal TO {}"
            ).format(role))
            user_db.cursor.execute(pgsql.SQL(
                "GRANT EXECUTE ON FUNCTION qurate_internal.capture_row_change() TO {}"
            ).format(role))
        finally:
            if user_db:
                user_db.close()
            self.cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", (db_name,))

    def close(self):
        self.cursor.close()
        self.connection.close()
