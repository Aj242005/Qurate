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
        assert created.status_code == 200, created.text

        natural_create = client.post("/prompt2query", headers=headers, json={
            "prompt": "Create a table called natural_test with id as an integer primary key and note as text."
        })
        assert natural_create.status_code == 200, natural_create.text
        assert natural_create.json()["data"]["type"] == "confirmation", natural_create.text
        natural_token = natural_create.json()["data"]["response"]["token"]
        natural_confirm = client.post(
            "/confirm-operation", headers=headers, json={"token": natural_token}
        )
        assert natural_confirm.status_code == 200, natural_confirm.text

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
        print("Sandbox integration passed: auth, model query, SSE, confirmed writes, encrypted versions, import, audit, saved query, summary")
    finally:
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
