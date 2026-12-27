"""Disposable-service integration path. Run explicitly with QURATE_INTEGRATION=1."""

import os
import secrets
import uuid
import re
from pathlib import Path

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from psycopg import sql as pgsql


@pytest.mark.skipif(os.getenv("QURATE_INTEGRATION") != "1", reason="explicit sandbox integration run only")
def test_full_sandbox_flow(monkeypatch):
    config = dotenv_values(".env")
    if not config.get("OPENROUTER_API_KEY") or not config.get("OPENROUTER_MODEL"):
        pytest.skip("OpenRouter credentials are not configured")

    os.environ.update({
        "DODO_ENVIRONMENT": "test_mode",
        "DODO_PAYMENTS_API_KEY": "test-only",
        "DODO_WEBHOOK_KEY": "test-only",
        "DODO_PRO_PRODUCT_ID": "pdt_test_only",
        "ENVIRONMENT": "testing",
        "PUBLIC_APP_URL": "http://localhost:5173",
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
    third_email = f"admin-{uuid.uuid4().hex[:12]}@example.com"
    third_user_id = None
    third_dbname = main._safe_db_name(third_email)
    third_role_name, _ = main._database_role(third_dbname)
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
        # The same user has one budget across personal/team workspaces and all AI entry points.
        before = client.get("/billing/me", headers=teammate_team_headers).json()
        assert before["plan"] == "free" and before["used"] == 0
        with monkeypatch.context() as mock:
            from src.billing import LIMITS
            mock.setitem(LIMITS, "free", 1)
            reserved = main.billing.reserve(second_user_id)
            try:
                assert client.get("/billing/me", headers=teammate_headers).json()["used"] == 1
                prompt = {"prompt": "Show my tables"}
                assert client.post("/prompt2query", json=prompt, headers=teammate_headers).status_code == 429
                blocked = client.post("/prompt2query/stream", json=prompt, headers=teammate_team_headers)
                assert "event: error" in blocked.text and "Monthly AI request limit" in blocked.text
                assert "event: result" not in blocked.text
                summary_request = {"type": "table", "starter": "Example", "data": {"columns": ["a"], "rows": [[1]]}}
                assert client.post("/summarize-result", json=summary_request, headers=teammate_headers).status_code == 429
                assert client.get("/billing/me", headers=headers).json()["used"] == 0
            finally:
                main.billing.release(reserved)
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
        team_sql = "CREATE TABLE shared_notes (id BIGSERIAL PRIMARY KEY, note TEXT, private_note TEXT)"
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
        assert teammate_audit.status_code == 403, teammate_audit.text
        assert client.get(f"/workspaces/{workspace_id}/access-options", headers=teammate_headers).status_code == 403
        assigned = client.put(
            f"/workspaces/{workspace_id}/members/{second_user_id}/access", headers=headers,
            json={"tables": {"shared_notes": ["note"]}},
        )
        assert assigned.status_code == 200 and assigned.json()["status"] == 200, assigned.text
        catalog = client.get("/tables", headers=teammate_team_headers).json()["data"]
        assert [(t["name"], t["kind"]) for t in catalog] == [("shared_notes", "view")]
        assert [c["name"] for c in catalog[0]["columns"]] == ["note"]
        assert client.get("/tables", headers=team_headers).json()["data"][0]["columns"][0]["primary"]
        for preview, expected in [
            ({"table": "shared_notes", "sort": "note", "search": "test"}, 200),
            ({"table": "shared_notes", "sort": "private_note"}, 400),
            ({"table": "public.shared_notes"}, 404), ({"table": "row_audit"}, 404),
            ({"table": "shared_notes", "offset": -1}, 422),
        ]:
            assert client.post("/tables/preview", headers=teammate_team_headers, json=preview).status_code == expected
        first = {**teammate_team_headers, "X-Chat-Id": "a"*32}
        other = {**teammate_team_headers, "X-Chat-Id": "b"*32}
        assert client.get("/chats", headers={**first, "X-Chat-Id": "a#b"}).status_code == 400
        with monkeypatch.context() as mock:
            mock.setattr(main.billing, "enabled", False)
            for target, text in [(first, "hello"), (other, "show my tables")]:
                assert client.post("/prompt2query", headers=target, json={"prompt": text}).json()["status"] == 200
        assert client.put("/chat-history", headers=other, json={"title": "Notes"}).status_code == 200
        assert len(client.get("/chats", headers=first).json()["data"]) == 2
        assert client.get("/chat-history", headers=first).json()["anotherValid"][0]["content"] == "hello"
        for unrelated in [team_headers, teammate_headers]:
            assert client.get("/chat-history", headers={**unrelated, "X-Chat-Id":"a"*32}).json()["anotherValid"] == []
        assert client.delete("/chat-history", headers=first).status_code == 200
        assert [t["title"] for t in client.get("/chats", headers=other).json()["data"]] == ["Notes"]
        member_db = main.member_access.open_member_database(
            team_dbname, second_user_id, main.postgres_role_secret,
            main.postgres_host, main.postgres_port,
        )
        try:
            member_db.cursor.execute("SELECT note FROM shared_notes")
            assert member_db.cursor.fetchall() == []
            with pytest.raises(Exception):
                member_db.cursor.execute("SELECT private_note FROM shared_notes")
            with pytest.raises(Exception):
                member_db.cursor.execute("SELECT note FROM public.shared_notes")
        finally:
            member_db.close()
        member_query = client.post(
            "/prompt2query", headers=teammate_team_headers,
            json={"prompt": "List every note in shared_notes as a table."},
        )
        assert member_query.status_code == 200 and member_query.json()["data"]["type"] == "table", member_query.text
        assert member_query.json()["data"]["response"]["columns"] == ["note"], member_query.text
        assert client.get("/billing/me", headers=teammate_headers).json()["used"] == 1
        scoped_schema = main.member_access.member_identity(
            team_dbname, second_user_id, main.postgres_role_secret,
        )[1]
        scoped_sql, scoped_action, scoped_table, scoped_detail = main.llm_agent._validate_sql(
            "INSERT INTO shared_notes (note) VALUES ('member update')",
            {"shared_notes": {"note"}}, scoped_schema,
        )
        scoped_token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(scoped_token, {
            "user_id": second_user_id, "database": team_dbname, "sql": scoped_sql,
            "action": scoped_action, "table": scoped_table, "column": scoped_detail,
        })
        scoped_confirm = client.post(
            "/confirm-operation", headers=teammate_team_headers, json={"token": scoped_token},
        )
        assert scoped_confirm.status_code == 200 and scoped_confirm.json()["status"] == 200, scoped_confirm.text
        team_db = main._open_user_database(team_dbname)
        try:
            team_db.cursor.execute("SELECT note, private_note FROM shared_notes")
            assert team_db.cursor.fetchone() == ("member update", None)
        finally:
            team_db.close()
        for statement, expected_action in (
            ("UPDATE shared_notes SET note = 'revised' WHERE note = 'member update'", "update_rows"),
            ("DELETE FROM shared_notes WHERE note = 'revised'", "delete_rows"),
        ):
            checked_sql, checked_action, checked_table, checked_detail = main.llm_agent._validate_sql(
                statement, {"shared_notes": {"note"}}, scoped_schema,
            )
            assert checked_action == expected_action
            token = secrets.token_urlsafe(32)
            assert main.redis_client.storePendingOperation(token, {
                "user_id": second_user_id, "database": team_dbname, "sql": checked_sql,
                "action": checked_action, "table": checked_table, "column": checked_detail,
            })
            changed = client.post("/confirm-operation", headers=teammate_team_headers, json={"token": token})
            assert changed.status_code == 200 and changed.json()["status"] == 200, changed.text
        team_db = main._open_user_database(team_dbname)
        try:
            team_db.cursor.execute("SELECT count(*) FROM shared_notes")
            assert team_db.cursor.fetchone()[0] == 0
        finally:
            team_db.close()
        drop_sql, drop_action, drop_table, drop_detail = main.llm_agent._validate_sql(
            "DROP TABLE shared_notes", {"shared_notes": {"note"}}, scoped_schema,
        )
        drop_token = secrets.token_urlsafe(32)
        assert main.redis_client.storePendingOperation(drop_token, {
            "user_id": second_user_id, "database": team_dbname, "sql": drop_sql,
            "action": drop_action, "table": drop_table, "column": drop_detail,
        })
        blocked_drop = client.post(
            "/confirm-operation", headers=teammate_team_headers, json={"token": drop_token},
        )
        assert blocked_drop.status_code == 200 and blocked_drop.json()["status"] == 403, blocked_drop.text
        revoked = client.put(
            f"/workspaces/{workspace_id}/members/{second_user_id}/access", headers=headers,
            json={"tables": {}},
        )
        assert revoked.status_code == 200 and revoked.json()["status"] == 200, revoked.text
        cleared_history = client.get("/chat-history", headers=teammate_team_headers)
        assert cleared_history.status_code == 200 and not cleared_history.json().get("anotherValid"), cleared_history.text
        member_db = main.member_access.open_member_database(
            team_dbname, second_user_id, main.postgres_role_secret,
            main.postgres_host, main.postgres_port,
        )
        try:
            with pytest.raises(Exception):
                member_db.cursor.execute("SELECT note FROM shared_notes")
        finally:
            member_db.close()
        admin_signup = client.post("/sign-up", json={
            "name": "Team Admin", "email": third_email,
            "password": "Temporary-Admin-Password-42!",
        })
        assert admin_signup.status_code == 200 and admin_signup.json()["status"] == 201, admin_signup.text
        admin_login = client.post("/login", json={
            "email": third_email, "password": "Temporary-Admin-Password-42!",
        })
        assert admin_login.status_code == 200, admin_login.text
        third_headers = {"accesstoken": admin_login.headers["accesstoken"]}
        third_user_id = str(main.access_token.verifyToken(third_headers["accesstoken"]).anotherValid["user_id"])
        admin_invite = client.post(
            f"/workspaces/{workspace_id}/invitations", headers=headers,
            json={"email": third_email, "role": "admin"},
        )
        assert admin_invite.status_code == 200 and admin_invite.json()["status"] == 201, admin_invite.text
        assert client.post(
            "/invitations/accept", headers=third_headers,
            json={"token": admin_invite.json()["data"]["token"]},
        ).status_code == 200
        admin_grant = client.put(
            f"/workspaces/{workspace_id}/members/{third_user_id}/access", headers=headers,
            json={"tables": {"shared_notes": ["note"]}},
        )
        assert admin_grant.status_code == 200 and admin_grant.json()["status"] == 200, admin_grant.text
        options = client.get(f"/workspaces/{workspace_id}/access-options", headers=third_headers)
        assert options.status_code == 200 and options.json()["data"] == {"shared_notes": ["note"]}, options.text
        owner_private_grant = client.put(
            f"/workspaces/{workspace_id}/members/{second_user_id}/access", headers=headers,
            json={"tables": {"shared_notes": ["private_note"]}},
        )
        assert owner_private_grant.status_code == 200 and owner_private_grant.json()["status"] == 200, owner_private_grant.text
        admin_workspace = next(
            item for item in client.get("/workspaces", headers=third_headers).json()["data"]
            if item["workspace_id"] == workspace_id
        )
        admin_visible_member = next(item for item in admin_workspace["members"] if item["user_id"] == second_user_id)
        assert admin_visible_member["access"] == {}, admin_visible_member
        cannot_grant_hidden = client.put(
            f"/workspaces/{workspace_id}/members/{second_user_id}/access", headers=third_headers,
            json={"tables": {"shared_notes": ["private_note"]}},
        )
        assert cannot_grant_hidden.status_code == 403, cannot_grant_hidden.text
        admin_grants_member = client.put(
            f"/workspaces/{workspace_id}/members/{second_user_id}/access", headers=third_headers,
            json={"tables": {"shared_notes": ["note"]}},
        )
        assert admin_grants_member.status_code == 200 and admin_grants_member.json()["status"] == 200, admin_grants_member.text
        assert admin_grants_member.json()["data"]["access"] == {"shared_notes": ["note"]}
        owner_members = client.get(f"/workspaces/{workspace_id}/members", headers=headers).json()["data"]
        owner_visible_member = next(item for item in owner_members if item["user_id"] == second_user_id)
        assert owner_visible_member["access"] == {"shared_notes": ["note", "private_note"]}
        cannot_invite_admin = client.post(
            f"/workspaces/{workspace_id}/invitations", headers=third_headers,
            json={"email": "another@example.com", "role": "admin"},
        )
        assert cannot_invite_admin.status_code == 403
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

        for statement, expected_action, known_tables in (
            (
                "ALTER TABLE public.serial_test ADD COLUMN status TEXT DEFAULT 'pending'",
                "add_column", {"serial_test": {"id", "title", "created_at", "due_date"}},
            ),
            (
                "INSERT INTO public.serial_test (title, created_at, due_date) "
                "VALUES ('demo', CURRENT_TIMESTAMP, CURRENT_DATE)",
                "insert_rows", {"serial_test": {"id", "title", "created_at", "due_date", "status"}},
            ),
            (
                "CREATE VIEW public.serial_titles AS SELECT id, title, status FROM public.serial_test",
                "create_view", {"serial_test": {"id", "title", "status"}},
            ),
            (
                "DROP VIEW public.serial_titles", "drop_view", {"serial_titles": {"id", "title", "status"}},
            ),
            (
                "TRUNCATE TABLE public.serial_test", "truncate_table",
                {"serial_test": {"id", "title", "status"}},
            ),
        ):
            reviewed_sql, action, table, detail = main.llm_agent._validate_sql(statement, known_tables)
            assert action == expected_action
            token = secrets.token_urlsafe(32)
            assert main.redis_client.storePendingOperation(token, {
                "user_id": user_id, "database": dbname, "sql": reviewed_sql,
                "action": action, "table": table, "column": detail,
            })
            applied = client.post("/confirm-operation", headers=headers, json={"token": token})
            assert applied.status_code == 200 and applied.json()["status"] == 200, applied.text

        natural_insert = client.post("/prompt2query", headers=headers, json={
            "prompt": "Add a row to serial_test for my machine learning assignment. "
            "Set the title to 'Machine learning assignment', the due date to "
            "December 5, 2026, and created_at to the current database timestamp."
        })
        assert natural_insert.status_code == 200 and natural_insert.json()["data"]["type"] == "confirmation", natural_insert.text
        natural_insert_token = natural_insert.json()["data"]["response"]["token"]
        inserted = client.post("/confirm-operation", headers=headers, json={"token": natural_insert_token})
        assert inserted.status_code == 200 and inserted.json()["status"] == 200, inserted.text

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

        with monkeypatch.context() as mock:
            mock.setattr(main.llm_agent, "_generate_plan", lambda *_args, **_kwargs: {
                "sql": "SELECT quarter, SUM(revenue) AS total_revenue FROM sales GROUP BY quarter",
                "presentation": "graph", "response_starter": "Revenue by quarter.",
            })
            dashboard_prompt = client.post("/prompt2query", headers=headers, json={
                "prompt": "Create a dashboard of revenue by quarter",
            })
        assert dashboard_prompt.json()["data"]["type"] == "graph", dashboard_prompt.text
        dashboard_id = dashboard_prompt.json()["data"]["dashboard"]["dashboard_id"]
        dashboards = client.get("/dashboards", headers=headers)
        assert any(item["dashboard_id"] == dashboard_id for item in dashboards.json()["data"])
        dashboard = client.get(f"/dashboards/{dashboard_id}", headers=headers)
        assert dashboard.json()["status"] == 200 and dashboard.json()["data"]["type"] == "graph", dashboard.text

        delete_token = secrets.token_urlsafe(32)
        main.redis_client.storePendingOperation(delete_token, {
            "user_id": user_id, "database": dbname, "sql": "DELETE FROM natural_test",
            "action": "delete_all_rows", "table": "natural_test", "column": None,
            "requires_code": True,
        })
        no_code = client.post("/confirm-operation", headers=headers, json={"token": delete_token})
        assert no_code.json()["status"] == 428
        sent = {}

        class SentResponse:
            def raise_for_status(self):
                return None

        def fake_send(_url, **kwargs):
            sent.update(kwargs["json"])
            return SentResponse()

        with monkeypatch.context() as mock:
            mock.setattr(main, "resend_api_key", "test-resend-key")
            mock.setattr(main, "resend_from_email", "Qurate <approval@example.com>")
            mock.setattr(main.requests, "post", fake_send)
            request_code = client.post("/operation-code", headers=headers, json={"token": delete_token})
        assert request_code.json()["status"] == 200, request_code.text
        code = re.search(r"\b\d{6}\b", sent["text"]).group()
        wrong = client.post("/confirm-operation", headers=headers, json={"token": delete_token, "code": "999999" if code != "999999" else "888888"})
        assert wrong.json()["status"] == 403
        deleted = client.post("/confirm-operation", headers=headers, json={"token": delete_token, "code": code})
        assert deleted.json()["status"] == 200, deleted.text

        with client.stream("POST", "/prompt2query/stream", headers=headers, json={
            "prompt": "How much revenue was recorded in Q1? Answer as a table."
        }) as streamed:
            events = streamed.read().decode("utf-8")
        assert "event: progress" in events and "event: result" in events
        assert '"stage": "schema_ready"' in events
        assert '"stage": "plan"' in events

        audit = client.get("/database-audit", headers=headers)
        assert audit.status_code == 200, audit.text
        assert any(row["operation"] == "INSERT" for row in audit.json()["data"]["row_changes"])
        sample = client.post("/tables/preview", headers=headers, json={
            "table": "sales", "search": "west", "sort": "revenue", "descending": True
        })
        assert sample.status_code == 200
        assert [row[-1] for row in sample.json()["data"]["rows"]] == ["999", "150", "100"]
        tracker = {**headers, "X-Chat-Id": "f"*32}
        review = client.post("/prompt2query", headers=tracker, json={"prompt": "help me track my todos"})
        token = review.json()["data"]["response"]["token"]
        assert client.post("/confirm-operation", headers=headers, json={"token":token}).json()["status"] == 403
        assert client.post("/confirm-operation", headers=tracker, json={"token":token}).json()["status"] == 200
        history = client.get("/chat-history", headers=tracker).json()["anotherValid"]
        assert history[-1]["response"]["type"] == "text" and token not in str(history)
        assert client.get("/chat-history?limit=1", headers=tracker).json()["more"]
        counted = client.post("/prompt2query", headers=tracker, json={"prompt": "count rows", "table":"todos"})
        assert counted.json()["data"]["response"]["rows"] == [[0]]
        context = main.mongo_db.chat_context(user_id+"#"+"f"*32)
        assert len(context) == 2 and context[-1]["content"] == "[Table todos] count rows"
        assert client.delete("/chat-history", headers=tracker).json()["status"] == 200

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

        # Match the production table, including its lack of a unique ID constraint.
        admin_db = main._open_admin_database(dbname)
        try:
            admin_db.cursor.execute("CREATE TABLE public.students_marks (student_id INT, student_name TEXT, "
                                    "subject VARCHAR(100), marks INT, marked_at TIMESTAMP)")
            admin_db.transferPublicTableOwner("students_marks", role_name)
            admin_db.ensureAuditTriggers()
        finally:
            admin_db.close()
        main.redis_client.invalidateSchemaContext(dbname)
        sample_prompt = (Path(__file__).parent / "fixtures" / "student_marks.txt").read_text(encoding="utf-8")
        approvals = []
        for _ in range(2):
            review = client.post("/prompt2query", headers=tracker, json={"prompt": sample_prompt}).json()
            assert review["data"]["type"] == "confirmation" and "_unique_columns" not in review["data"]
            approvals.append(review["data"]["response"]["token"])
        def student_rows():
            return client.post("/tables/preview", headers=tracker, json={
                "table": "students_marks", "sort": "student_id"}).json()["data"]
        assert not student_rows()["rows"]
        assert client.post("/confirm-operation", headers=tracker, json={"token": approvals[0]}).json()["status"] == 200
        assert client.post("/confirm-operation", headers=tracker, json={"token": approvals[1]}).json()["status"] == 409
        rows = student_rows()
        assert len(rows["rows"]) == 50 and not rows["more"]
        assert rows["rows"][0][0] == "1" and rows["rows"][-1][0] == "50"
        assert client.delete("/chat-history", headers=tracker).json()["status"] == 200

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
        if third_user_id:
            main.mongo_db.collection.delete_one({"user_id": third_user_id})
            main.mongo_db.chat_collection.delete_many({"user_id": third_user_id})
        if team_dbname:
            team_cleanup = main._open_admin_database("postgres")
            try:
                team_cleanup.cursor.execute(pgsql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(pgsql.Identifier(team_dbname)))
                if team_role_name:
                    team_cleanup.cursor.execute(pgsql.SQL("DROP ROLE IF EXISTS {}").format(pgsql.Identifier(team_role_name)))
            finally:
                team_cleanup.close()
        third_cleanup = main._open_admin_database("postgres")
        try:
            third_cleanup.cursor.execute(pgsql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(pgsql.Identifier(third_dbname)))
            third_cleanup.cursor.execute(pgsql.SQL("DROP ROLE IF EXISTS {}").format(pgsql.Identifier(third_role_name)))
        finally:
            third_cleanup.close()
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
