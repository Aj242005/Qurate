"""Serverless deployment checks. Uses disposable local databases only."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import hashlib
import os
import uuid

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pymongo import MongoClient

from agents.snapshots import SnapshotStore
from redisdb.redis_main import RedisBasic


@pytest.fixture
def state(monkeypatch):
    if os.getenv("QURATE_INTEGRATION") != "1":
        pytest.skip("Disposable Docker integration only")
    assert os.getenv("QURATE_TEST_MONGO_URI") == "mongodb://mongo:27017"
    client = MongoClient("mongodb://mongo:27017", serverSelectionTimeoutMS=3000)
    db = client["hosted_test_" + uuid.uuid4().hex]
    for key in ("REDIS_HOST", "REDIS_URL", "KV_URL", "PGHOST_UNPOOLED"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SESSION_STORE", "auto")
    monkeypatch.setenv("DODO_ENVIRONMENT", "disabled")
    try:
        yield db
    finally:
        client.drop_database(db.name)
        client.close()


def test_shared_one_shot_approval(state):
    first, second = RedisBasic(database=state), RedisBasic(database=state)
    assert first.storePendingOperation("key", {"action": "insert"})
    assert not second.storePendingOperation("key", {"action": "other"})
    assert second.getPendingOperation("key") == {"action": "insert"}
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: second.consumePendingOperation("key"), range(12)))
    assert results.count({"action": "insert"}) == 1
    assert first.getPendingOperation("key") is None


def test_expired_approval_before_ttl_cleanup(state):
    service = RedisBasic(database=state)
    service.storePendingOperation("key", {"action": "insert"})
    state.temporary_state.update_many({}, {"$set": {"expires": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    assert service.consumePendingOperation("key") is None
    assert service.storePendingOperation("key", {"action": "update"})


def test_refresh_state_does_not_store_bearer_token(state):
    service = RedisBasic(database=state)
    token = "temporary.refresh.value"
    assert service.addRefreshTokenToRedis(token, "test@example.org").status == 201
    assert service.checkRefreshTokenStatus(token, "test@example.org").anotherValid
    assert token not in str(state.temporary_state.find_one())
    assert not service.checkRefreshTokenStatus(token, "other@example.org").anotherValid


def test_destructive_code_attempt_limit(state):
    service = RedisBasic(database=state)
    service.storeOperationCode("a", "correct")
    for _ in range(5):
        assert not service.verifyOperationCode("a", "wrong")
    assert not service.verifyOperationCode("a", "correct")
    service.storeOperationCode("b", "correct")
    assert service.verifyOperationCode("b", "correct")
    assert not service.verifyOperationCode("b", "correct")


def test_expiring_state_is_beta_only(state, monkeypatch):
    monkeypatch.setenv("DODO_ENVIRONMENT", "live_mode")
    with pytest.raises(RuntimeError):
        RedisBasic(database=state)


def test_redis_requires_tls_in_production(state, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379")
    with pytest.raises(RuntimeError):
        RedisBasic(database=state)


def test_encrypted_dump_restore_and_cleanup(state, monkeypatch):
    import psycopg
    from psycopg import sql
    key = os.urandom(32)
    name = "u_hosted_" + uuid.uuid4().hex
    version = str(uuid.uuid4())
    for k, v in {
        "SNAPSHOT_ENCRYPTION_KEY": base64.urlsafe_b64encode(key).decode(),
        "SNAPSHOTS_ENABLED": "true", "SNAPSHOT_BACKEND": "gridfs",
        "POSTGRES_HOST": "postgres", "POSTGRES_USER": "qurate_test_admin",
        "POSTGRES_PASSWORD": "qurate-test-only-password", "PGSSLMODE": "disable",
        "POSTGRES_PORT": "5432",
    }.items():
        monkeypatch.setenv(k, v)
    assert os.getenv("QURATE_TEST_POSTGRES_HOST") == "postgres"
    store = SnapshotStore("test-only", database=state)
    with psycopg.connect(host="postgres", user="qurate_test_admin", password="qurate-test-only-password",
                         dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            blob = store.create(name, version)
            saved = store.atlas.fs.open_download_stream(blob["path"]).read()
            assert len(saved) == blob["bytes"] and saved.startswith(b"QSNAP1")
            assert hashlib.sha256(saved).hexdigest() == blob["sha256"]
            aad = f"qurate-snapshot-v1:{name}:{version}".encode()
            assert AESGCM(key).decrypt(saved[6:18], saved[18:], aad).startswith(b"PGDMP")
            store.delete(name, version)
            assert not state["workspace_snapshots.files"].count_documents({})
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
