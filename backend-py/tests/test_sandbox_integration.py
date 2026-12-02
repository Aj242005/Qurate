"""Disposable-service integration path. Run explicitly with QURATE_INTEGRATION=1."""

import os
import secrets
import uuid

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from psycopg import sql as pgsql


@pytest.mark.skipif(os.getenv("QURATE_INTEGRATION") != "1", reason="explicit sandbox integration run only")
def test_full_sandbox_flow():
    config = dotenv_values(".env")
    if not config.get("OPENROUTER_API_KEY") or not config.get("OPENROUTER_MODEL"):
        pytest.skip("OpenRouter credentials are not configured")

    os.environ.update({
        "MONGO_URI": os.getenv("QURATE_TEST_MONGO_URI", "mongodb://127.0.0.1:57017"),
        "POSTGRES_HOST": os.getenv("QURATE_TEST_POSTGRES_HOST", "127.0.0.1"),
        "POSTGRES_PORT": os.getenv("QURATE_TEST_POSTGRES_PORT", "55432"),
        "POSTGRES_USER": "qurate_test_admin",
        "POSTGRES_PASSWORD": "qurate-test-only-password",
        "POSTGRES_APP_ROLE_SECRET": "test-only-role-secret",
        "REDIS_HOST": os.getenv("QURATE_TEST_REDIS_HOST", "127.0.0.1"),
        "REDIS_PORT": os.getenv("QURATE_TEST_REDIS_PORT", "56379"),
        "SNAPSHOT_WORKER_URL": os.getenv(
            "QURATE_TEST_SNAPSHOT_WORKER_URL", "http://127.0.0.1:58676"
        ),
        "ACCESS_TOKEN_SECRET_KEY": "test-only-access-secret",
        "REFRESH_TOKEN_SECRET_KEY": "test-only-refresh-secret",
        "PROCEDURE_ADMIN_TOKEN": "test-only-procedure-admin-token",
    })

    from src import main

    email = f"sandbox-{uuid.uuid4().hex[:12]}@example.com"
    phone = 7000000000 + int(uuid.uuid4().hex[:8], 16) % 2000000000
    dbname = main._safe_db_name(email)
    role_name, _ = main._database_role(dbname)
    client = TestClient(main.server)
    user_id = None
    second_email = f"teammate-{uuid.uuid4().hex[:12]}@example.com"
    second_user_id = None
    team_dbname = None
    team_role_name = None
    workspace_id = None
    try:
        signup = client.post("/sign-up", json={
            "name": "Synthetic Eval", "email": email, "purpose": "testing",
            "gender": "do not specify", "password": "Temporary-Test-Password-42!",
            "phone_number": phone,
        })
        assert signup.status_code == 200 and signup.json()["status"] == 201, signup.text

        login = client.post("/login", json={"email": email, "password": "Temporary-Test-Password-42!"})
        assert login.status_code == 200, login.text
        access = login.headers["accesstoken"]
        user_id = str(main.access_token.verifyToken(access).anotherValid["user_id"])
        headers = {"accesstoken": access}
        refreshed = client.post("/refresh", headers={"refreshtoken": login.headers["refreshtoken"]})
        assert refreshed.status_code == 200, refreshed.text
        headers = {"accesstoken": refreshed.headers["accesstoken"]}

        teammate_signup = client.post("/sign-up", json={
            "name": "Teammate", "email": second_email,
            "password": "Temporary-Team-Password-42!",
        })
        assert teammate_signup.status_code == 200 and teammate_signup.json()["status"] == 201, teammate_signup.text
        teammate_login = client.post("/login", json={
            "email": second_email, "password": "Temporary-Team-Password-42!",
        })
        assert teammate_login.status_code == 200, teammate_login.text
        teammate_headers = {"accesstoken": teammate_login.headers["accesstoken"]}
        second_user_id = str(main.access_token.verifyToken(teammate_headers["accesstoken"]).anotherValid["user_id"])

        created_workspace = client.post(
            "/workspaces", headers=headers, json={"name": "Revenue team"}
        )
        assert created_workspace.status_code == 200 and created_workspace.json()["status"] == 201, created_workspace.text
        workspace_id = created_workspace.json()["data"]["workspace_id"]
        assert any(
            item["workspace_id"] == workspace_id
            for item in client.get("/workspaces", headers=headers).json()["data"]
        )
        team_dbname = main._safe_db_name(f"workspace_{workspace_id}")
        team_role_name, _ = main._database_role(team_dbname)
        team_headers = {**headers, "x-workspace-id": workspace_id}
        teammate_team_headers = {**teammate_headers, "x-workspace-id": workspace_id}
        assert client.get("/chat-history", headers=teammate_team_headers).status_code == 403

        invite = client.post(
            f"/workspaces/{workspace_id}/invitations", headers=headers,
            json={"email": second_email, "role": "member"},
        )
        assert invite.status_code == 200 and invite.json()["status"] == 201, invite.text
        assert invite.json()["data"]["emailed"] is False
        invitation_token = invite.json()["data"]["token"]
        wrong_email = client.post(
            "/invitations/accept", headers=headers, json={"token": invitation_token}
        )
        assert wrong_email.status_code == 403
        accepted = client.post(
            "/invitations/accept", headers=teammate_headers,
            json={"token": invitation_token},
        )
        assert accepted.status_code == 200, accepted.text
        assert client.get("/chat-history", headers=teammate_team_headers).status_code == 200
        member_invite = client.post(
            f"/workspaces/{workspace_id}/invitations", headers=teammate_headers,
            json={"email": "third@example.com", "role": "member"},
        )
        assert member_invite.status_code == 403

        team_db = main._open_user_database(team_dbname)
        try:
            team_db.cursor.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema='public' AND table_name='sales'"
            )
            assert team_db.cursor.fetchone()[0] == 0
        finally:
            team_db.close()
        team_sql = "CREATE TABLE shared_notes (id INTEGER PRIMARY KEY, note TEXT)"
        _, team_action, team_table, team_detail = main.llm_agent._validate_sql(team_sql, {})
        team_token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(team_token, {
            "user_id": user_id, "database": team_dbname, "sql": team_sql,
            "action": team_action, "table": team_table, "column": team_detail,
        })
        team_confirmed = client.post(
            "/confirm-operation", headers=team_headers, json={"token": team_token}
        )
        assert team_confirmed.status_code == 200 and team_confirmed.json()["status"] == 200, team_confirmed.text
        teammate_audit = client.get("/database-audit", headers=teammate_team_headers)
        assert teammate_audit.status_code == 200, teammate_audit.text
        assert any("shared_notes" in row["target_name"] for row in teammate_audit.json()["data"]["operations"]), teammate_audit.json()["data"]["operations"]
        cannot_remove_owner = client.delete(
            f"/workspaces/{workspace_id}/members/{user_id}", headers=teammate_headers
        )
        assert cannot_remove_owner.status_code == 403
        removed_member = client.delete(
            f"/workspaces/{workspace_id}/members/{second_user_id}", headers=headers
        )
        assert removed_member.status_code == 200
        assert client.get("/chat-history", headers=teammate_team_headers).status_code == 403

        admin_db = main._open_admin_database(dbname)
        try:
            with admin_db.connection.transaction():
                admin_db.cursor.execute(
                    "CREATE TABLE public.sales (sale_id integer PRIMARY KEY, quarter text, region text, revenue numeric)"
                )
                admin_db.transferPublicTableOwner("sales", role_name)
                admin_db.ensureAuditTriggers()
        finally:
            admin_db.close()
        user_db = main._open_user_db(email)
        try:
            user_db.setAuditActor(user_id, local=False)
            user_db.cursor.executemany(
                "INSERT INTO public.sales (sale_id, quarter, region, revenue) VALUES (%s, %s, %s, %s)",
                [(1, "Q1", "West", 100), (2, "Q1", "East", 80), (3, "Q2", "West", 150), (4, "Q4", "North", 60)],
            )
        finally:
            user_db.close()
        team_db = main._open_user_database(team_dbname)
        try:
            team_db.cursor.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema='public' AND table_name='sales'"
            )
            assert team_db.cursor.fetchone()[0] == 0
        finally:
            team_db.close()

        query = client.post("/prompt2query", headers=headers, json={
            "prompt": "Show total sales revenue by quarter as a table."
        })
        assert query.status_code == 200, query.text
        assert query.json()["data"]["type"] in ("table", "graph"), query.text

        insert_sql = "INSERT INTO sales (sale_id, quarter, region, revenue) VALUES (5, 'Q4', 'West', 999)"
        _, action, table, detail = main.llm_agent._validate_sql(
            insert_sql, {"sales": {"sale_id", "quarter", "region", "revenue"}}
        )
        token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(token, {
            "user_id": user_id, "database": dbname, "sql": insert_sql,
            "action": action, "table": table, "column": detail,
        })
        confirmed = client.post("/confirm-operation", headers=headers, json={"token": token})
        assert confirmed.status_code == 200, confirmed.text
        assert "Added 1 rows" in confirmed.json()["data"]["response"]

        create_sql = "CREATE TABLE plan_test (id INTEGER PRIMARY KEY, title TEXT)"
        _, action, table, detail = main.llm_agent._validate_sql(create_sql, {"sales": {"sale_id"}})
        token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(token, {
            "user_id": user_id, "database": dbname, "sql": create_sql,
            "action": action, "table": table, "column": detail,
        })
        created = client.post("/confirm-operation", headers=headers, json={"token": token})
        assert created.status_code == 200 and created.json()["status"] == 200, created.text

        serial_sql = (
            "CREATE TABLE public.serial_test (id BIGSERIAL PRIMARY KEY, title TEXT, "
            "created_at TIMESTAMP, due_date TIMESTAMP)"
        )
        reviewed_sql, action, table, detail = main.llm_agent._validate_sql(serial_sql, {})
        token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(token, {
            "user_id": user_id, "database": dbname, "sql": reviewed_sql,
            "action": action, "table": table, "column": detail,
        })
        serial_created = client.post("/confirm-operation", headers=headers, json={"token": token})
        assert serial_created.status_code == 200 and serial_created.json()["status"] == 200, serial_created.text
        assert "Created table 'serial_test'" in serial_created.json()["data"]["response"]

        natural_create = client.post("/prompt2query", headers=headers, json={
            "prompt": "Create a table called natural_test with id as an integer primary key and note as text."
        })
        assert natural_create.status_code == 200, natural_create.text
        assert natural_create.json()["data"]["type"] == "confirmation", natural_create.text
        natural_token = natural_create.json()["data"]["response"]["token"]
        natural_confirm = client.post(
            "/confirm-operation", headers=headers, json={"token": natural_token}
        )
        assert natural_confirm.status_code == 200 and natural_confirm.json()["status"] == 200, natural_confirm.text

        with client.stream("POST", "/prompt2query/stream", headers=headers, json={
            "prompt": "How much revenue was recorded in Q1? Answer as a table."
        }) as streamed:
            events = streamed.read().decode("utf-8")
        assert "event: progress" in events and "event: result" in events

        audit = client.get("/database-audit", headers=headers)
        assert audit.status_code == 200, audit.text
        assert any(row["operation"] == "INSERT" for row in audit.json()["data"]["row_changes"])

        draft = client.post("/procedure-proposals", headers=headers, json={
            "name": "quarterly_revenue",
            "description": "Total revenue grouped by quarter",
            "request": "Show total revenue by quarter as a read-only query",
        })
        assert draft.status_code == 200 and draft.json()["status"] == 201, draft.text
        proposal_id = draft.json()["data"]["proposal_id"]
        admin_headers = {"X-Procedure-Admin-Token": "test-only-procedure-admin-token"}
        pending = client.get("/admin/procedure-proposals", headers=admin_headers)
        assert any(item["proposal_id"] == proposal_id for item in pending.json()["data"])
        approved = client.post(
            f"/admin/procedure-proposals/{proposal_id}/approve", headers=admin_headers
        )
        assert approved.status_code == 200, approved.text
        run = client.post(f"/procedures/{proposal_id}/run", headers=headers)
        assert run.status_code == 200, run.text
        assert run.json()["data"]["type"] == "table"

        imported = client.post(
            "/upload-excel", headers=headers,
            files={"file": ("integration_tasks.csv", b"task,completed\nsmoke test,false\n", "text/csv")},
        )
        assert imported.status_code == 200 and imported.json()["status"] == 201, imported.text

        summary = client.post("/summarize-result", headers=headers, json={
            "type": "table", "starter": "Quarterly revenue",
            "data": {"columns": ["quarter", "revenue"], "rows": [["Q1", 180], ["Q2", 150]]},
        })
        assert summary.status_code == 200, summary.text

        audit = client.get("/database-audit", headers=headers)
        versions = audit.json()["data"]["versions"]
        version_operations = {item["operation"] for item in versions}
        assert {"insert_rows", "create_table", "import_table"} <= version_operations
        assert all(
            len(item["snapshot_sha256"].strip()) == 64 and item["snapshot_bytes"] > 0
            for item in versions
        )
        assert any(item["parent_version_id"] for item in versions)
        main.mongo_db.collection.delete_one({"email": email})
        stale_refresh = client.post(
            "/refresh", headers={"refreshtoken": refreshed.headers["refreshtoken"]}
        )
        assert stale_refresh.status_code == 401
        print("Sandbox integration passed: auth, model query, SSE, confirmed writes, encrypted versions, import, audit, saved query, summary")
    finally:
        if workspace_id:
            main.mongo_db.workspace_collection.delete_one({"workspace_id": workspace_id})
            main.mongo_db.invitation_collection.delete_many({"workspace_id": workspace_id})
        if second_user_id:
            main.mongo_db.collection.delete_one({"user_id": second_user_id})
            main.mongo_db.chat_collection.delete_one({"user_id": second_user_id})
            main.mongo_db.chat_collection.delete_one({"user_id": f"{second_user_id}:{workspace_id}"})
            main.mongo_db.conversation_vector_collection.delete_many({"user_id": second_user_id})
            main.mongo_db.conversation_vector_collection.delete_many({"user_id": f"{second_user_id}:{workspace_id}"})
        if team_dbname:
            team_cleanup = main._open_admin_database("postgres")
            try:
                team_cleanup.cursor.execute(pgsql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(pgsql.Identifier(team_dbname)))
                if team_role_name:
                    team_cleanup.cursor.execute(pgsql.SQL("DROP ROLE IF EXISTS {}").format(pgsql.Identifier(team_role_name)))
            finally:
                team_cleanup.close()
        main.mongo_db.collection.delete_one({"email": email})
        if user_id:
            for collection in (
                main.mongo_db.chat_collection,
                main.mongo_db.conversation_vector_collection,
                main.mongo_db.procedure_proposal_collection,
                main.mongo_db.approved_procedure_collection,
            ):
                collection.delete_many({"user_id": user_id})
        main.mongo_db.schema_vector_collection.delete_many({"database": dbname})
        main.redis_client.redisClient.delete(
            f"refresh:{email}", f"schema:{dbname}", f"db-role-ready:{dbname}"
        )
        cleanup = main._open_admin_database("postgres")
        try:
            cleanup.cursor.execute(pgsql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(pgsql.Identifier(dbname)))
            cleanup.cursor.execute(pgsql.SQL("DROP ROLE IF EXISTS {}").format(pgsql.Identifier(role_name)))
        finally:
            cleanup.close()
