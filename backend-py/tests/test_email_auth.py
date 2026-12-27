"""Run the actual FastAPI routes against disposable MongoDB, without sending mail."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import importlib.util
import os
import re
from types import SimpleNamespace
import uuid

from bcrypt import hashpw, gensalt
from fastapi.testclient import TestClient
import pytest
import requests

from src import email_auth


EMAIL = "member@example.org"
PASSWORD = "old password 123"
NEW = "new password 456"
PREFIX = "/auth/email/"
pytestmark = pytest.mark.skipif(os.getenv("QURATE_INTEGRATION") != "1", reason="Docker integration only")


@pytest.fixture
def app(monkeypatch):
    assert os.getenv("QURATE_TEST_MONGO_URI") == "mongodb://mongo:27017"
    dbname = "test_mail_" + uuid.uuid4().hex
    for k, v in {
        "MONGO_URI": "mongodb://mongo:27017", "MONGO_DB_NAME": dbname, "ENVIRONMENT": "testing",
        "OPENROUTER_API_KEY": "test-only", "OPENROUTER_MODEL": "test-only",
        "ACCESS_TOKEN_SECRET_KEY": "test-only-access", "REFRESH_TOKEN_SECRET_KEY": "test-only-refresh",
        "DODO_ENVIRONMENT": "disabled", "SESSION_STORE": "auto", "SNAPSHOT_BACKEND": "worker",
        "REDIS_HOST": "", "REDIS_URL": "", "KV_URL": "", "RESEND_API_KEY": "test-only",
        "RESEND_FROM_EMAIL": "Qurate <auth@example.org>",
    }.items():
        monkeypatch.setenv(k, v)
    spec = importlib.util.spec_from_file_location("email_test_server", "src/main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    sent = []

    def fake(url, **kwargs):
        assert url == "https://api.resend.com/emails"
        assert kwargs["headers"]["Authorization"] == "Bearer test-only"
        assert kwargs["json"]["to"] == [EMAIL]
        assert kwargs["allow_redirects"] is False
        sent.append(kwargs["json"])
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(email_auth.requests, "post", fake)
    client = TestClient(main.app)
    service = main.email_auth
    service.users.insert_one({"user_id": "alice", "email": EMAIL, "name": "Alice",
                              "password": hashpw(PASSWORD.encode(), gensalt(rounds=4)).decode()})
    try:
        yield SimpleNamespace(client=client, service=service, sent=sent)
    finally:
        client.close()
        assert main.mongo_db.database.name == dbname
        main.mongo_db.mongoclient.drop_database(dbname)
        main.mongo_db.mongoclient.close()


def issue(app, purpose="login", email=EMAIL):
    return app.client.post(PREFIX + "request", json={"purpose": purpose, "email": email})


def code_for(app, purpose="login"):
    r = issue(app, purpose, EMAIL.upper())
    assert r.status_code == 202 and r.json()["expires_in"] == 600
    code = re.search(r"^\d{6}$", app.sent[-1]["text"], re.MULTILINE)[0]
    assert code not in r.json()["message"]
    return {"code": code, "challenge_id": r.json()["challenge_id"], "email": EMAIL}


def verify(app, payload):
    return app.client.post(PREFIX + "verify", json=payload)


def reset(app, payload, password=NEW):
    return app.client.post(PREFIX + "reset", json={**payload, "new_password": password})


def login(app, password=PASSWORD):
    return app.client.post("/login", json={"email": EMAIL, "password": password}).json()


def test_normal_and_unknown_indistinguishable(app):
    known = issue(app)
    unknown = issue(app, email="unknown@example.org")
    assert known.status_code == unknown.status_code == 202
    assert len(app.sent) == 1
    for field in ("message", "expires_in", "resend_after"):
        assert known.json()[field] == unknown.json()[field]
    assert issue(app).status_code == issue(app, email="unknown@example.org").status_code == 429


def test_otp_login_atomically_consumed(app):
    body = code_for(app)
    with ThreadPoolExecutor(5) as pool:
        outputs = list(pool.map(lambda _: verify(app, body), range(5)))
    assert sorted(r.status_code for r in outputs) == [200, 400, 400, 400, 400]
    success = next(r for r in outputs if r.status_code == 200)
    user = success.json()["anotherValid"]
    assert user["user"]["email"] == EMAIL and "password" not in user["user"]
    assert success.headers["cache-control"] == "no-store"
    assert app.client.get("/billing/me", headers={"accesstoken": user["accessToken"]}).status_code == 200
    assert app.client.post("/refresh", headers={"refreshtoken": user["refreshToken"]}).status_code == 200


def test_reset_revokes_sessions_and_other_otp(app):
    first = login(app)["anotherValid"]
    second = verify(app, code_for(app)).json()["anotherValid"]
    assert first["accessToken"] != second["accessToken"]
    outstanding = code_for(app)
    body = code_for(app, "reset")
    r = reset(app, body)
    assert r.status_code == 200 and "accessToken" not in r.text
    assert reset(app, body).status_code == 400 and verify(app, outstanding).status_code == 400
    assert "changed" in app.sent[-1]["subject"] and NEW not in app.sent[-1]["text"]
    for old in (first, second):
        assert app.client.get("/billing/me", headers={"accesstoken": old["accessToken"]}).status_code == 401
        assert app.client.post("/refresh", headers={"refreshtoken": old["refreshToken"]}).status_code == 401
    assert login(app)["status"] == 401
    current = login(app, NEW)["anotherValid"]
    assert app.client.get("/billing/me", headers={"accesstoken": current["accessToken"]}).status_code == 200
    assert app.client.post("/refresh", headers={"refreshtoken": current["refreshToken"]}).status_code == 200


def test_code_is_purpose_and_address_bound(app):
    first, second = code_for(app), code_for(app, "reset")
    assert reset(app, first).status_code == verify(app, second).status_code == 400
    assert verify(app, {**first, "email": "bob@example.org"}).status_code == 400
    assert verify(app, first).status_code == 200


def test_expiration_and_resend(app, monkeypatch):
    current = email_auth.now()
    first = code_for(app)
    assert issue(app).status_code == 429
    monkeypatch.setattr(email_auth, "now", lambda: current + timedelta(seconds=65))
    second = code_for(app)
    assert verify(app, first).status_code == 400
    monkeypatch.setattr(email_auth, "now", lambda: current + timedelta(minutes=12))
    assert verify(app, second).status_code == 400


def test_limited_attempts_and_no_plaintext(app):
    body = code_for(app)
    entry = app.service.state.find_one({"challenge": body["challenge_id"]})
    assert "code" not in entry and entry["digest"] != body["code"] and EMAIL not in str(entry)
    wrong = str((int(body["code"]) + 1) % 1000000).zfill(6)
    for _ in range(5):
        assert verify(app, {**body, "code": wrong}).status_code == 400
    assert verify(app, body).status_code == 400


@pytest.mark.parametrize("value", ["short", "🐍" * 19, "a" * 73])
def test_bad_password_does_not_burn_valid_code_or_echo_secrets(app, value):
    body = code_for(app, "reset")
    rejected = reset(app, body, value)
    assert rejected.status_code == 422 and body["code"] not in rejected.text and value not in rejected.text
    assert reset(app, body).status_code == 200


@pytest.mark.parametrize("code", ["", "1e0001", "１２３４５６", "12345", "1234567", 123456])
def test_malformed_codes(app, code):
    assert verify(app, {**code_for(app), "code": code}).status_code == 422


def test_no_secret_or_delivery_unavailable(app, monkeypatch):
    app.service.sender = "onboarding@resend.dev"
    assert app.client.get(PREFIX + "status").json()["delivery"] == "testing"
    app.service.api_key = ""
    assert issue(app).status_code == 503 and not app.sent
    app.service.api_key = "test-only"

    def timeout(*a, **kwargs):
        raise requests.Timeout

    monkeypatch.setattr(email_auth.requests, "post", timeout)
    assert issue(app).status_code == 202
    assert app.service.state.count_documents({"digest": {"$exists": True}}) == 0
    assert issue(app).status_code == 429


def test_send_rate_limit_includes_non_accounts(app):
    for n in range(20):
        assert issue(app, email=f"user{n}@example.org").status_code == 202
    assert issue(app).status_code == 429 and not app.sent
